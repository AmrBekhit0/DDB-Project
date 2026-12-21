# Distributed Banking Transfer System (CockroachDB v23.1)

A minimal but complete **distributed banking transfer system** built for the Distributed Database Systems final project. The system uses **CockroachDB v23.1** (3-node cluster) as a distributed SQL database, a **Python/Flask REST API** (plus CLI), and demonstrates transaction safety, retry handling, idempotency, connection failover, and stress/load testing.

> **Topic:** Simple Banking Transfer System  
> **Database:** CockroachDB v23.1 (distributed, 3 nodes)  
> **Backend:** Python + Psycopg 3  
> **Interface:** REST API + CLI (no UI)  
> **Deployment:** Local 3-process CockroachDB cluster (Windows, no Docker/HAProxy). Docker Compose + HAProxy files are included but were not executed in this run.

## Team Members
- ????? ???? ????? ????? - 23011544 (Mostafa Amr Mostafa Yakout - 23011544)
- ???? ???? ???? ???? - 23011394 (Amr Bekhit Mohamed Bekhit - 23011394)
- ???? ???? ???? ???? ????????? - 23011403 (Fouad Nabil Fouad Ahmed Abdelrazek - 23011403)
- ???? ???? ????????? ???? ??? ???? - 23011653 (Youssef Mohamed Abdelshafy Mohamed Abdallah - 23011653)

---

## 1. What this project demonstrates

- Distributed SQL cluster (3 CockroachDB nodes) with replication and fault tolerance.
- Atomic money transfers (debit + credit in one transaction).
- **Serialization retry handling** for CockroachDB retryable errors (`SQLSTATE 40001` / `40P01`) with bounded exponential backoff.
- **Idempotent transfers** using a client-provided `Idempotency-Key` + DB unique constraint + request hash.
- **Connection failover** via HAProxy load balancer + app-level endpoint fallback/reconnect logic.
- Load testing and stress tests (node failure, concurrent insertions/transfers).
- Auditable transaction ledger and balance conservation checks.

## 2. Repository structure

```text
.
??? README.md
??? requirements.txt
??? .env.example
??? docker-compose.yml
??? config/
?   ??? haproxy/haproxy.cfg
??? db/
?   ??? init/init.sql                 # Schema + indexes + view (idempotent)
??? src/
?   ??? bank/
?       ??? app.py                    # Flask app entrypoint
?       ??? cli.py                    # CLI interface
?       ??? config.py                 # Environment config
?       ??? db.py                     # Connection failover + tx retry logic
?       ??? errors.py                  # Typed API/domain errors
?       ??? routes/api.py             # REST endpoints
?       ??? services/
?           ??? accounts.py           # Account operations
?           ??? transfers.py          # Atomic + idempotent transfer logic
??? scripts/
?   ??? load_test.py                  # Concurrent load test
?   ??? stress_test_node_failure.py   # Stress Test A: node failure
?   ??? stress_test_concurrent_inserts.py # Stress Test B: concurrent insertions/transfers
??? tests/
?   ??? test_unit.py                  # Unit tests (no DB required)
??? docs/
?   ??? architecture.md
?   ??? schema.md
?   ??? erd.svg
?   ??? testing.md
?   ??? requirements-checklist.md
??? reports/
    ??? final_report.md               # Report source (convertible to PDF)
```

## 3. Prerequisites

- **Python 3.10+** (tested with Python 3.11) and `pip`
- **CockroachDB v23.1.x Windows binary** (`cockroach.exe`) ? download from https://www.cockroachlabs.com/docs/releases/#v23-1 (do **not** commit the binary to git); place it in the project root and verify with `.\cockroach.exe version`
- **(Optional, not executed in this run)** Docker Desktop + Docker Compose for the included Docker/HAProxy profile

## 4. Setup (Windows PowerShell)

```powershell
# 1) Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2) Install dependencies
pip install -r requirements.txt

# 3) Create local env file (optional; defaults work with docker-compose)
Copy-Item .env.example .env
```

## 5. Start the distributed CockroachDB cluster

### Option A ? Local 3-process cluster (used for actual tests, no Docker/HAProxy)
Run each node in its own PowerShell window (keep windows open):

```powershell
# Node 1
.\cockroach.exe start --insecure --store=n1 --listen-addr=localhost:26357 --http-addr=localhost:8081 --sql-addr=localhost:26257 --join=localhost:26357,localhost:26358,localhost:26359 --cache=.2 --max-sql-memory=.2

# Node 2
.\cockroach.exe start --insecure --store=n2 --listen-addr=localhost:26358 --http-addr=localhost:8082 --sql-addr=localhost:26258 --join=localhost:26357,localhost:26358,localhost:26359 --cache=.2 --max-sql-memory=.2

# Node 3
.\cockroach.exe start --insecure --store=n3 --listen-addr=localhost:26359 --http-addr=localhost:8083 --sql-addr=localhost:26259 --join=localhost:26357,localhost:26358,localhost:26359 --cache=.2 --max-sql-memory=.2
```

Initialize once:
```powershell
.\cockroach.exe init --insecure --host=localhost:26357
.\cockroach.exe sql --insecure --host=localhost:26257 -f db/init/init.sql
.\cockroach.exe node status --insecure --host=localhost:26257
```

### Option B ? Docker Compose (files provided, NOT executed in this environment)
```powershell
docker compose up -d
docker compose ps
```

### Endpoints (local 3-process run)
- **SQL (node 1, primary):** `localhost:26257`
- **SQL (node 2):** `localhost:26258`
- **SQL (node 3):** `localhost:26259`
- **Admin UIs:** `http://localhost:8081` (n1), `http://localhost:8082` (n2), `http://localhost:8083` (n3)
- **App failover list:** `DB_ENDPOINTS=localhost:26257,localhost:26258,localhost:26259` (no HAProxy)

## 6. Run the application

### REST API
```powershell
# from project root
python -m src.bank.app
```
API base URL: `http://localhost:8000`

### CLI
```powershell
python -m src.bank.cli health
python -m src.bank.cli create-account --name "Alice" --email "alice@example.com" --balance 1000
python -m src.bank.cli create-account --name "Bob" --email "bob@example.com" --balance 500
python -m src.bank.cli list-accounts

# Transfer (idempotency key is REQUIRED)
python -m src.bank.cli transfer --from-account <FROM_UUID> --to-account <TO_UUID> --amount 100 --idempotency-key tx-001 --note "rent"

# Repeat the SAME request (same key + same payload) -> returns the original transfer (idempotent replay)
python -m src.bank.cli transfer --from-account <FROM_UUID> --to-account <TO_UUID> --amount 100 --idempotency-key tx-001 --note "rent"

# History
python -m src.bank.cli history <ACCOUNT_UUID>
```

## 7. REST API reference (summary)

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | DB connectivity/health |
| POST | `/api/accounts` | Create account |
| GET | `/api/accounts` | List accounts |
| GET | `/api/accounts/{id}` | Get account |
| GET | `/api/accounts/{id}/balance` | Get balance |
| GET | `/api/accounts/{id}/transfers` | Account transfer history |
| POST | `/api/transfers` | Create transfer (**requires idempotency key**) |
| GET | `/api/transfers` | List transfers |
| GET | `/api/transfers/{id}` | Get transfer |

### Example: create account
```bash
curl -X POST http://localhost:8000/api/accounts \
  -H "Content-Type: application/json" \
  -d '{"owner_name":"Alice","email":"alice@example.com","initial_balance":"1000.00","currency":"EGP"}'
```

### Example: transfer (idempotent)
```bash
curl -X POST http://localhost:8000/api/transfers \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: tx-001" \
  -d '{"from_account_id":"<UUID>","to_account_id":"<UUID>","amount":"100.00","currency":"EGP","note":"rent"}'
```

**Idempotency behavior:**
- Same `Idempotency-Key` + same payload => returns the original transfer result (`idempotent_replay: true`).
- Same `Idempotency-Key` + different payload => `409 idempotency_key_conflict` (prevents accidental misuse).
- Concurrent duplicates are safe (DB unique constraint + transaction logic).

## 8. How the key distributed-systems requirements are met

### Transaction retry (serialization failures)
- `src/bank/db.py` runs transactions via `run_tx()` which retries the **entire transaction** on retryable CockroachDB errors (`40001` serialization failure / `40P01` deadlock).
- Uses bounded retries (`TX_MAX_RETRIES`, default 5) with exponential backoff + jitter.
- Non-retryable errors are not blindly retried.

### Idempotent transfers
- Client must provide `Idempotency-Key` (header or JSON field).
- `transfers.idempotency_key` has a **UNIQUE** constraint in the DB.
- A canonical `request_hash` (SHA-256) is stored; same key + different payload is rejected.
- Concurrent duplicate requests are handled safely (unique violation -> re-read existing row).

### Atomic transfer
- Transfer executes in one DB transaction: lock rows (`FOR UPDATE` in deterministic order), validate, debit, credit, insert ledger row.
- `CHECK (balance >= 0)` and `CHECK (amount > 0)` enforce invariants at the DB level too.

### Connection failover
- Primary connection goes through **HAProxy** (`localhost:26257`) which health-checks nodes and routes around failed ones.
- The app also supports **endpoint failover**: it tries DSNs from `DB_ENDPOINTS` in order (HAProxy + direct node ports) on connection failure.
- Transient connection errors trigger reconnect/retry; commit-uncertainty is handled safely by requiring idempotent transfer retries.

## 9. Testing

### Unit tests (no DB required)
```powershell
.\.venv\Scripts\python -m unittest tests.test_unit -v
```

### Actual results (executed on local 3-process cluster)
See `docs/testing.md` and `reports/` for real outputs. Summary: unit tests 10/10 PASS; smoke test PASS; load test 315 req / 0 fail / p95 4184ms / conservation OK; concurrent test 230 req / 0 fail / 0 dup keys / conserved; node-failure test (n2 stopped/started) 71 req / 0 fail / n2 rejoined.

### Load test (requires running cluster + API)
```powershell
python scripts/load_test.py --base-url http://localhost:8000 --clients 20 --transfers 200
```
Outputs: `reports/load_test_result.json` (and prints summary including conservation check).

### Stress Test A: Node failure (requires Docker + running cluster + API)
```powershell
python scripts/stress_test_node_failure.py --base-url http://localhost:8000 --node roach2 --duration 40
```
This stops `roach2` mid-test, continues sending transfers, then restarts the node and reports success rates before/during/after.

### Stress Test B: Concurrent insertions/transfers (requires running cluster + API)
```powershell
python scripts/stress_test_concurrent_inserts.py --base-url http://localhost:8000 --workers 30 --transfers 300 --duplicate-pairs 50
```
Verifies no duplicate idempotency keys, no negative balances, and total balance conservation.

## 10. Verification notes (important)

- **Do not rely only on API responses.** After tests, verify balances and transfer records in the DB:
  ```powershell
  docker compose exec roach1 /cockroach/cockroach sql --insecure --host=roach1:26257 -d bank -e "SELECT sum(balance) FROM accounts;"
  docker compose exec roach1 /cockroach/cockroach sql --insecure --host=roach1:26257 -d bank -e "SELECT count(*) FROM transfers;"
  docker compose exec roach1 /cockroach/cockroach sql --insecure --host=roach1:26257 -d bank -e "SELECT idempotency_key, count(*) FROM transfers GROUP BY idempotency_key HAVING count(*) > 1;"
  ```
- The node-failure test will show some in-flight request errors during failover (expected). The key signal is that requests continue succeeding during/after recovery and no money is double-spent.

## 11. Limitations (local dev environment)

- This local Docker setup uses **insecure mode** (`--insecure`) for simplicity, which is appropriate for a class demo but not production.
- A 3-node cluster on one machine demonstrates CockroachDB distributed behavior but does **not** represent real network partitions/latency/fault domains.
- HAProxy failover prevents routing *new* connections to a down node; in-flight connections on the failed node will error and must be retried by the client/app (the app does this).
- If a connection drops after commit is sent but before acknowledgment, the client cannot know the outcome. For transfers, this is safe because the client can retry with the same idempotency key.

## 12. References

- CockroachDB Transaction Retry Error Reference: https://www.cockroachlabs.com/docs/stable/transaction-retry-error-reference
- CockroachDB Transaction Retry Error Example: https://www.cockroachlabs.com/docs/stable/transaction-retry-error-example
- Psycopg 3 Docs: https://www.psycopg.org/psycopg3/docs/
- Psycopg 3 Transactions: https://www.psycopg.org/psycopg3/docs/basic/transactions.html
- Psycopg 3 Errors: https://www.psycopg.org/psycopg3/docs/api/errors.html
- HAProxy Docs: https://docs.haproxy.org/3.4/intro.html
- Raft (consensus): https://raft.github.io/
