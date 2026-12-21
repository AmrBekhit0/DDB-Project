-- Distributed Banking Transfer System - CockroachDB v23.1 schema
-- This script is idempotent (safe to re-run).

CREATE DATABASE IF NOT EXISTS bank;
SET DATABASE = bank;

-- Accounts table
CREATE TABLE IF NOT EXISTS accounts (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_name   STRING NOT NULL,
    email        STRING NOT NULL,
    balance      DECIMAL(19,4) NOT NULL DEFAULT 0.0000,
    currency     STRING NOT NULL DEFAULT 'EGP',
    status       STRING NOT NULL DEFAULT 'active', -- active | frozen | closed
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT balance_non_negative CHECK (balance >= 0),
    CONSTRAINT valid_status CHECK (status IN ('active', 'frozen', 'closed')),
    CONSTRAINT valid_currency CHECK (length(currency) = 3),
    CONSTRAINT email_not_empty CHECK (length(trim(email)) > 3)
);

-- Unique email for simple identity constraint (realistic for a banking demo)
CREATE UNIQUE INDEX IF NOT EXISTS idx_accounts_email ON accounts (email);
CREATE INDEX IF NOT EXISTS idx_accounts_status ON accounts (status);

-- Transfers / transaction ledger table.
-- This is the source of truth for money movement and also enforces idempotency.
CREATE TABLE IF NOT EXISTS transfers (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key   STRING NOT NULL,
    from_account_id   UUID NOT NULL REFERENCES accounts(id),
    to_account_id     UUID NOT NULL REFERENCES accounts(id),
    amount            DECIMAL(19,4) NOT NULL,
    currency          STRING NOT NULL DEFAULT 'EGP',
    status            STRING NOT NULL DEFAULT 'completed', -- completed | failed
    request_hash      STRING NOT NULL, -- SHA-256 of canonical request payload
    note              STRING NULL,
    failure_reason    STRING NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT amount_positive CHECK (amount > 0),
    CONSTRAINT distinct_accounts CHECK (from_account_id <> to_account_id),
    CONSTRAINT valid_transfer_status CHECK (status IN ('completed', 'failed')),
    CONSTRAINT valid_transfer_currency CHECK (length(currency) = 3),
    CONSTRAINT transfers_idempotency_key_unique UNIQUE (idempotency_key)
);

-- Indexes to support transaction history lookups
CREATE INDEX IF NOT EXISTS idx_transfers_from_created ON transfers (from_account_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_transfers_to_created   ON transfers (to_account_id, created_at DESC);
-- Hash-sharded to avoid write hotspot on monotonically increasing created_at in a distributed cluster.
-- Trade-off: hash-sharding distributes writes across ranges but makes pure time-ordered scans less optimal;
-- the per-account history indexes above remain the primary path for account history queries.
CREATE INDEX IF NOT EXISTS idx_transfers_created ON transfers (created_at DESC) USING HASH WITH (bucket_count=16);

-- Optional: a lightweight audit log for operational events (useful for demo/debugging)
CREATE TABLE IF NOT EXISTS audit_log (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type   STRING NOT NULL,
    entity_type  STRING NOT NULL,
    entity_id    UUID NULL,
    details      JSONB NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Hash-sharded for the same reason (append-heavy time index).
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log (created_at DESC) USING HASH WITH (bucket_count=16);

-- A view for convenient account statement/history (optional but nice for CLI/API)
CREATE OR REPLACE VIEW account_ledger AS
SELECT
    t.id AS transfer_id,
    t.created_at,
    t.idempotency_key,
    t.amount,
    t.currency,
    t.status,
    t.from_account_id,
    t.to_account_id,
    t.note,
    CASE
        WHEN t.from_account_id = a.id THEN -t.amount
        WHEN t.to_account_id   = a.id THEN  t.amount
        ELSE 0
    END AS signed_amount,
    a.id AS account_id
FROM transfers t
JOIN accounts a ON a.id = t.from_account_id OR a.id = t.to_account_id;
