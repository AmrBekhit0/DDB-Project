"""
Load test for the Distributed Banking Transfer System.

Simulates concurrent transfer requests from multiple clients against the REST API.
Measures throughput, latency, success/failure counts, and retry/idempotency behavior.

Usage:
  python scripts/load_test.py --base-url http://localhost:8000 --clients 20 --transfers 200

Prerequisites:
- Cluster running (docker compose up -d)
- API running (python -m src.bank.app)
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import random
import statistics
import time
import uuid
import requests


def create_account(base_url, name, email, balance="1000.00", currency="EGP"):
    r = requests.post(f"{base_url}/api/accounts", json={
        "owner_name": name, "email": email, "initial_balance": balance, "currency": currency
    }, timeout=10)
    r.raise_for_status()
    return r.json()["account"]


def do_transfer(base_url, from_id, to_id, amount, idem_key):
    t0 = time.perf_counter()
    try:
        r = requests.post(
            f"{base_url}/api/transfers",
            headers={"Idempotency-Key": idem_key},
            json={
                "from_account_id": from_id,
                "to_account_id": to_id,
                "amount": amount,
                "currency": "EGP",
                "note": "load-test"
            },
            timeout=15,
        )
        dt = (time.perf_counter() - t0) * 1000
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"raw": r.text}
        return {
            "ok": r.status_code in (200, 201),
            "status": r.status_code,
            "ms": dt,
            "idempotent_replay": bool(body.get("transfer", {}).get("idempotent_replay")) if isinstance(body, dict) else False,
            "error": None if r.status_code in (200,201) else body,
        }
    except Exception as e:
        dt = (time.perf_counter() - t0) * 1000
        return {"ok": False, "status": None, "ms": dt, "idempotent_replay": False, "error": str(e)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--clients", type=int, default=20, help="Concurrent worker threads")
    ap.add_argument("--transfers", type=int, default=200, help="Total transfer requests")
    ap.add_argument("--accounts", type=int, default=10, help="Number of accounts to create")
    ap.add_argument("--seed-balance", default="100000.00")
    ap.add_argument("--amount-min", default="1.00")
    ap.add_argument("--amount-max", default="10.00")
    ap.add_argument("--duplicate-rate", type=float, default=0.05, help="Fraction of requests to resend with same idempotency key")
    args = ap.parse_args()

    base = args.base_url.rstrip("/")
    print("=== Load Test ===")
    print(f"Base URL: {base}")
    print(f"Accounts: {args.accounts}, Clients: {args.clients}, Transfers: {args.transfers}, Duplicate rate: {args.duplicate_rate}")

    # Setup accounts
    accounts = []
    for i in range(args.accounts):
        acct = create_account(base, f"Load User {i}", f"load{i}-{uuid.uuid4().hex[:8]}@example.com", args.seed_balance)
        accounts.append(acct["id"])
    print(f"Created {len(accounts)} accounts.")

    # Build transfer jobs
    jobs = []
    for i in range(args.transfers):
        frm, to = random.sample(accounts, 2)
        amt = round(random.uniform(float(args.amount_min), float(args.amount_max)), 2)
        idem = f"load-{uuid.uuid4()}"
        jobs.append({"from": frm, "to": to, "amount": f"{amt:.2f}", "idem": idem})

    # Inject some deliberate duplicate requests (same idempotency key) to test idempotency under load
    dup_count = max(0, int(len(jobs) * args.duplicate_rate))
    for i in range(dup_count):
        j = jobs[i].copy()
        jobs.append(j)  # same idempotency key repeated
    random.shuffle(jobs)
    print(f"Total requests (including duplicates): {len(jobs)}")

    results = []
    t_start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.clients) as ex:
        futs = [ex.submit(do_transfer, base, j["from"], j["to"], j["amount"], j["idem"]) for j in jobs]
        for fut in concurrent.futures.as_completed(futs):
            results.append(fut.result())
    t_end = time.perf_counter()

    duration = t_end - t_start
    ok = [r for r in results if r["ok"]]
    created = [r for r in ok if not r["idempotent_replay"]]
    replays = [r for r in ok if r["idempotent_replay"]]
    failed = [r for r in results if not r["ok"]]
    latencies = [r["ms"] for r in results]
    
    def pct(vals, p):
        if not vals: return None
        vals = sorted(vals)
        k = int(round((p/100) * (len(vals)-1)))
        return vals[k]

    summary = {
        "total_requests": len(results),
        "successful": len(ok),
        "created_transfers": len(created),
        "idempotent_replays": len(replays),
        "failed": len(failed),
        "duration_seconds": round(duration, 3),
        "throughput_rps": round(len(results) / duration, 2) if duration > 0 else None,
        "latency_ms": {
            "min": round(min(latencies), 2) if latencies else None,
            "avg": round(statistics.mean(latencies), 2) if latencies else None,
            "p50": round(pct(latencies, 50), 2) if latencies else None,
            "p95": round(pct(latencies, 95), 2) if latencies else None,
            "p99": round(pct(latencies, 99), 2) if latencies else None,
            "max": round(max(latencies), 2) if latencies else None,
        },
        "status_counts": {},
        "sample_errors": [r["error"] for r in failed[:10]],
    }
    for r in results:
        k = str(r["status"])
        summary["status_counts"][k] = summary["status_counts"].get(k, 0) + 1

    print("\n=== Results ===")
    print(json.dumps(summary, indent=2))

    # Basic balance sanity check: total money in system should equal initial total
    total = 0.0
    for aid in accounts:
        br = requests.get(f"{base}/api/accounts/{aid}/balance", timeout=10)
        br.raise_for_status()
        total += float(br.json()["balance"])
    expected = args.accounts * float(args.seed_balance)
    summary["conservation_check"] = {
        "expected_total": expected,
        "actual_total": round(total, 4),
        "balanced": abs(total - expected) < 0.01,
    }
    print("\n=== Conservation Check ===")
    print(json.dumps(summary["conservation_check"], indent=2))

    # Write report
    out = "reports/load_test_result.json"
    import os, json as _json
    os.makedirs("reports", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        _json.dump(summary, f, indent=2)
    print(f"\nSaved: {out}")


if __name__ == "__main__":
    main()

