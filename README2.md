# Distributed Banking Transfer System (CockroachDB v23.1)

A minimal but complete **distributed banking transfer system** built for the Distributed Database Systems final project. The system uses **CockroachDB v23.1** (3-node cluster) as a distributed SQL database, a **Python/Flask REST API** (plus CLI), and demonstrates transaction safety, retry handling, idempotency, connection failover, and stress/load testing.

> **Topic:** Simple Banking Transfer System
> **Database:** CockroachDB v23.1 (distributed, 3 nodes)
> **Backend:** Python + Psycopg 3
> **Interface:** REST API + CLI (no UI)
> **Deployment:** Docker Compose + HAProxy (default config) or local 3-process CockroachDB cluster on Windows

## Team Members
- Mostafa Amr Mostafa Yakout - 23011544
- Amr Bekhit Mohamed Bekhit - 23011394
- Fouad Nabil Fouad Ahmed Abdelrazek - 23011403
- Youssef Mohamed Abdelshafy Mohamed Abdallah - 23011653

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
├── .env.example
├── .gitattributes
├── .gitignore
├── README.md
├── docker-compose.yml
├── requirements.txt
├── db/
│   └── init/
│       └── init.sql                        # Schema + indexes + view (idempotent)
├── haproxy/
│   └── haproxy.cfg                         # HAProxy load balancer config
├── src/
│   └── bank/
│       ├── app.py                          # Flask app entrypoint
│       ├── cli.py                          # CLI interface
│       ├── config.py                       # Environment config
│       ├── db.py                           # Connection failover + tx retry logic
│       ├── errors.py                       # Typed API/domain errors
│       ├── routes/
│       │   └── api.py                      # REST endpoints
│       └── services/
│           ├── accounts.py                 # Account operations
│           └── transfers.py                # Atomic + idempotent transfer logic
├── scripts/
│   ├── load_test.py                        # Concurrent load test
│   ├── stress_test_node_failure.py         # Stress Test A: node failure
│   └── stress_test_concurrent_inserts.py   # Stress Test B: concurrent insertions/transfers
├── tests/
│   └── test_unit.py                        # Unit tests (no DB required)
├── docs/
│   ├── architecture.md
│   ├── schema.md
│   ├── erd.svg
│   ├── testing.md
│   └── requirements-checklist.md
└── reports/
    └── final_report.md                     # Report source (convertible to PDF)