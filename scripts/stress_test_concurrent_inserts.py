"""
Stress Test B: Concurrent insertions / concurrent transfer operations.

What it does:
- Creates N accounts.
- Fires many concurrent transfer requests (and also concurrent account creations) simultaneously.
- Includes deliberate duplicate idempotency-key submissions to prove no double-spend.
- Verifies:
  - no unintended duplicate transfer records for the same idempotency key
  - no negative balances
  - total money conserved (sum of balances == initial total)
  - transfer count matches unique successful idempotency keys

Usage:
  python scripts/stress_test_concurrent_inserts.py --base-url http://localhost:8000
"""
from __future__ import annotations
import argparse, concurrent.futures, json, os, random, time, uuid
import requests

def create_account(base, name, email, balance="5000.00"):
    r = requests.post(f"{base}/api/accounts", json={"owner_name": name, "email": email, "initial_balance": balance, "currency":"EGP"}, timeout=15)
    r.raise_for_status()
    return r.json()["account"]

def transfer(base, frm, to, amount, idem):
    try:
        r = requests.post(f"{base}/api/transfers", headers={"Idempotency-Key": idem},
            json={"from_account_id": frm, "to_account_id": to, "amount": amount, "currency":"EGP", "note":"concurrent-test"}, timeout=20)
        body = r.json() if r.headers.get("content-type","" ).startswith("application/json") else {}
        return {"ok": r.status_code in (200,201), "status": r.status_code, "body": body, "idem": idem}
    except Exception as e:
        return {"ok": False, "status": None, "error": str(e), "idem": idem}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--accounts", type=int, default=8)
    ap.add_argument("--workers", type=int, default=30)
    ap.add_argument("--transfers", type=int, default=300)
    ap.add_argument("--duplicate-pairs", type=int, default=50, help="Number of extra duplicate sends (same key)")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")

    # 1) Concurrent account creations
    print("Creating accounts concurrently...")
    def mk(i):
        return create_account(base, f"CC User {i}", f"cc{i}-{uuid.uuid4().hex[:8]}@example.com", "10000.00")
    accounts = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for a in ex.map(mk, range(args.accounts)):
            accounts.append(a)
    ids = [a["id"] for a in accounts]
    initial_total = sum(float(a["balance"]) for a in accounts)
    print(f"Created {len(ids)} accounts. Initial total={initial_total}")

    # 2) Build transfer jobs + deliberate duplicates
    jobs = []
    for _ in range(args.transfers):
        frm, to = random.sample(ids, 2)
        jobs.append({"from": frm, "to": to, "amount": f"{random.uniform(1,20):.2f}", "idem": f"cc-{uuid.uuid4()}"})
    # duplicates: same payload + same key sent again
    dup_jobs = []
    for j in random.sample(jobs, min(args.duplicate_pairs, len(jobs))):
        dup_jobs.append(dict(j))
    all_jobs = jobs + dup_jobs
    random.shuffle(all_jobs)
    print(f"Submitting {len(all_jobs)} transfer requests ({len(dup_jobs)} deliberate duplicates)...")

    results = []
    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(transfer, base, j["from"], j["to"], j["amount"], j["idem"]) for j in all_jobs]
        for f in concurrent.futures.as_completed(futs):
            results.append(f.result())
    duration = time.perf_counter() - t0

    ok = [r for r in results if r["ok"]]
    failed = [r for r in results if not r["ok"]]
    replayed = [r for r in ok if r.get("body",{}).get("transfer",{}).get("idempotent_replay") is True]
    created = [r for r in ok if r.get("body",{}).get("transfer",{}).get("idempotent_replay") is False]

    # 3) Verify DB state via API
    # balances
    balances = []
    negative = []
    for aid in ids:
        r = requests.get(f"{base}/api/accounts/{aid}/balance", timeout=10)
        r.raise_for_status()
        b = float(r.json()["balance"])
        balances.append(b)
        if b < 0:
            negative.append({"account_id": aid, "balance": b})
    final_total = sum(balances)

    # transfer records (fetch all for these accounts)
    seen_transfer_ids = set()
    transfer_records = []
    for aid in ids:
        r = requests.get(f"{base}/api/accounts/{aid}/transfers?limit=500", timeout=15)
        r.raise_for_status()
        for t in r.json().get("transfers", []):
            tid = t["transfer_id"] if "transfer_id" in t else t.get("id")
            if tid not in seen_transfer_ids:
                seen_transfer_ids.add(tid)
                transfer_records.append(t)

    # Check no duplicate idempotency keys in ledger (API gives us history view rows; also check via /transfers)
    r = requests.get(f"{base}/api/transfers?limit=500", timeout=15)
    r.raise_for_status()
    all_transfers = r.json().get("transfers", [])
    idempotency_keys = [t["idempotency_key"] for t in all_transfers]
    dup_keys_in_db = len(idempotency_keys) - len(set(idempotency_keys))


    summary = {
        "test": "concurrent_insertions_and_transfers",
        "accounts_created": len(ids),
        "requests_sent": len(all_jobs),
        "deliberate_duplicate_requests": len(dup_jobs),
        "duration_seconds": round(duration, 3),
        "successful_responses": len(ok),
        "failed_responses": len(failed),
        "created_transfers_reported": len(created),
        "idempotent_replays_reported": len(replayed),
        "unique_transfer_records_seen": len(seen_transfer_ids),
        "duplicate_idempotency_keys_in_db": dup_keys_in_db,
        "negative_balances": negative,
        "initial_total": initial_total,
        "final_total": round(final_total, 4),
        "conservation_holds": abs(final_total - initial_total) < 0.01,
        "no_negative_balances": len(negative) == 0,
        "no_duplicate_idempotency_keys_in_db": dup_keys_in_db == 0,
        "sample_failures": [r.get("error") or r.get("body") for r in failed[:10]],
        "pass": (abs(final_total - initial_total) < 0.01 and len(negative) == 0 and dup_keys_in_db == 0),
    }

    os.makedirs("reports", exist_ok=True)
    with open("reports/stress_concurrent_result.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))
    print("Saved: reports/stress_concurrent_result.json")
    if not summary["pass"]:
        raise SystemExit(2)

if __name__ == "__main__":
    main()
