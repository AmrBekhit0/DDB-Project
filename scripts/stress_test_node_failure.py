"""
Stress Test A: Node failure during running application.

What it does:
- Creates test accounts and starts issuing transfers continuously.
- After a warmup period, stops one CockroachDB node (docker stop roach2 by default).
- Continues issuing transfers to demonstrate the app/cluster continues to operate.
- Restarts the node and verifies recovery.
- Records results to reports/stress_node_failure_result.json.

Usage:
  python scripts/stress_test_node_failure.py --base-url http://localhost:8000 --node roach2

Notes:
- This script can use `docker` CLI (default) OR custom stop/start commands (for local cockroach.exe processes).
- The API should be pointed at a cluster endpoint; with app-level failover configured it can recover via other nodes.
"""
from __future__ import annotations
import argparse, concurrent.futures, json, os, random, subprocess, time, uuid
import requests

def sh(cmd):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr.strip()

def create_account(base, name, email, balance="10000.00"):
    r = requests.post(f"{base}/api/accounts", json={"owner_name": name, "email": email, "initial_balance": balance, "currency":"EGP"}, timeout=10)
    r.raise_for_status()
    return r.json()["account"]

def transfer_once(base, frm, to, amount, idem):
    t0 = time.perf_counter()
    try:
        r = requests.post(f"{base}/api/transfers", headers={"Idempotency-Key": idem}, json={
            "from_account_id": frm, "to_account_id": to, "amount": amount, "currency":"EGP", "note":"node-failure-test"
        }, timeout=15)
        ms = (time.perf_counter()-t0)*1000
        return {"ok": r.status_code in (200,201), "status": r.status_code, "ms": ms, "ts": time.time()}
    except Exception as e:
        ms = (time.perf_counter()-t0)*1000
        return {"ok": False, "status": None, "ms": ms, "ts": time.time(), "error": str(e)}

def worker(base, accounts, stop_flag, results, rate_per_sec=5):
    # Simple rate-limited worker
    interval = 1.0 / max(rate_per_sec, 1)
    while not stop_flag["stop"]:
        frm, to = random.sample(accounts, 2)
        amt = f"{random.uniform(1,5):.2f}"
        res = transfer_once(base, frm, to, amt, f"nf-{uuid.uuid4()}")
        results.append(res)
        time.sleep(interval)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--node", default="roach2", help="Node/container name to stop/start")
    ap.add_argument("--duration", type=int, default=40, help="Total test duration seconds")
    ap.add_argument("--warmup", type=int, default=10, help="Seconds before stopping node")
    ap.add_argument("--down-duration", type=int, default=10, help="Seconds node stays down")
    ap.add_argument("--clients", type=int, default=10)
    ap.add_argument("--stop-cmd", default=None, help="Custom command to stop the node (overrides docker stop)")
    ap.add_argument("--start-cmd", default=None, help="Custom command to start the node (overrides docker start)")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")

    # Setup
    accounts = []
    for i in range(6):
        a = create_account(base, f"NF User {i}", f"nf{i}-{uuid.uuid4().hex[:6]}@example.com", "100000.00")
        accounts.append(a["id"])
    print(f"Created {len(accounts)} accounts")

    results = []
    stop_flag = {"stop": False}
    phases = []
    t_start = time.time()

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.clients) as ex:
        futs = [ex.submit(worker, base, accounts, stop_flag, results, 2) for _ in range(args.clients)]

        # Phase 1: warmup
        print(f"Phase 1: warmup for {args.warmup}s")
        time.sleep(args.warmup)
        phases.append({"phase":"warmup_end", "time": time.time(), "total": len(results), "ok": sum(1 for r in results if r["ok"])})

        # Phase 2: stop node
        stop_cmd = args.stop_cmd or f"docker stop {args.node}"
        print(f"Phase 2: stopping node {args.node} using: {stop_cmd}")
        rc, out, err = sh(stop_cmd)
        phases.append({"phase":"node_stopped", "time": time.time(), "rc": rc, "out": out, "err": err, "cmd": stop_cmd})
        print(f"stop rc={rc} out={out} err={err}")

        time.sleep(args.down_duration)
        phases.append({"phase":"during_failure_end", "time": time.time(), "total": len(results), "ok": sum(1 for r in results if r["ok"])})

        # Phase 3: restart node
        start_cmd = args.start_cmd or f"docker start {args.node}"
        print(f"Phase 3: starting node {args.node} using: {start_cmd}")
        rc, out, err = sh(start_cmd)
        phases.append({"phase":"node_started", "time": time.time(), "rc": rc, "out": out, "err": err, "cmd": start_cmd})
        print(f"start rc={rc} out={out} err={err}")

        # Phase 4: recovery observation
        remaining = max(5, args.duration - args.warmup - args.down_duration)
        print(f"Phase 4: observe recovery for {remaining}s")
        time.sleep(remaining)

        stop_flag["stop"] = True
        for f in futs: f.result(timeout=10)

    # Summarize by phase windows
    t_stop = phases[1]["time"]
    t_restart = phases[3]["time"]
    before = [r for r in results if r["ts"] < t_stop]
    during = [r for r in results if t_stop <= r["ts"] < t_restart]
    after = [r for r in results if r["ts"] >= t_restart]

    def summarize(name, arr):
        return {
            "phase": name,
            "total": len(arr),
            "ok": sum(1 for r in arr if r["ok"]),
            "failed": sum(1 for r in arr if not r["ok"]),
            "success_rate_pct": round(100*sum(1 for r in arr if r["ok"])/len(arr),2) if arr else None,
            "avg_ms": round(sum(r["ms"] for r in arr)/len(arr),2) if arr else None,
        }

    total_duration = time.time() - t_start
    summary = {
        "test": "node_failure",
        "total_duration_seconds": round(total_duration, 3),
        "node": args.node,
        "phases": phases,
        "windows": [summarize("before_failure", before), summarize("during_failure", during), summarize("after_recovery", after)],
        "overall": summarize("overall", results),
        "note": "Some errors during the failure window are expected as connections in-flight to the stopped node fail; the app/HAProxy should recover. Key signal: successes continue during and after recovery.",
    }
    os.makedirs("reports", exist_ok=True)
    with open("reports/stress_node_failure_result.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))
    print("Saved: reports/stress_node_failure_result.json")

if __name__ == "__main__":
    main()
