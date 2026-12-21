from __future__ import annotations

import hashlib
import json
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional

from psycopg import errors as pg_errors

from ..db import run_tx, run_query
from ..errors import (
    ValidationError, NotFoundError, InsufficientFundsError,
    IdempotencyConflictError, AccountNotActiveError, ConflictError
)


def _parse_amount(value: Any) -> Decimal:
    try:
        if isinstance(value, float):
            raise InvalidOperation("float not allowed")
        amt = Decimal(str(value))
    except Exception:
        raise ValidationError("amount must be a valid decimal number")
    # Normalize to 4 decimal places (money)
    amt = amt.quantize(Decimal("0.0001"))
    return amt


def _canonical_request_hash(*, from_account_id: str, to_account_id: str, amount: Decimal, currency: str, note: Optional[str]) -> str:
    payload = {
        "from_account_id": str(from_account_id),
        "to_account_id": str(to_account_id),
        "amount": str(amount),  # normalized decimal string
        "currency": currency.upper(),
        "note": note or "",
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _validate_transfer_inputs(*, from_account_id: str, to_account_id: str, amount: Any, currency: str, idempotency_key: str, note: Optional[str]):
    if not idempotency_key or not str(idempotency_key).strip():
        raise ValidationError("idempotency_key is required")
    if len(str(idempotency_key)) > 200:
        raise ValidationError("idempotency_key is too long (max 200 chars)")
    try:
        from_uid = uuid.UUID(str(from_account_id))
        to_uid = uuid.UUID(str(to_account_id))
    except Exception:
        raise ValidationError("from_account_id and to_account_id must be valid UUIDs")
    if from_uid == to_uid:
        raise ValidationError("from_account_id and to_account_id must be different")
    amt = _parse_amount(amount)
    if amt <= 0:
        raise ValidationError("amount must be greater than zero")
    currency = (currency or "EGP").strip().upper()
    if len(currency) != 3:
        raise ValidationError("currency must be a 3-letter code")
    if note is not None and len(note) > 1000:
        raise ValidationError("note is too long (max 1000 chars)")
    return from_uid, to_uid, amt, currency, str(idempotency_key).strip(), (note.strip() if isinstance(note, str) and note.strip() else None)


def create_transfer(*, from_account_id: str, to_account_id: str, amount: Any, currency: str = "EGP",
                    idempotency_key: str, note: Optional[str] = None) -> Dict[str, Any]:
    """
    Executes an atomic transfer with idempotency.

    Idempotency strategy (DB-enforced, safe under concurrency/retries):
    - `transfers.idempotency_key` has a UNIQUE constraint.
    - We compute a request_hash (SHA-256 of canonical payload). On insert we store it.
    - Transaction flow:
        1. If a transfer with the same idempotency_key exists: return it if request_hash matches,
           else raise IdempotencyConflictError (same key reused with different payload).
        2. Lock both account rows in deterministic order (ORDER BY id FOR UPDATE) to prevent deadlocks.
        3. Validate accounts exist, are active, same currency, sufficient funds.
        4. Debit sender, credit receiver, insert transfer row (same transaction).
    - If two concurrent requests race with the same key, the unique constraint prevents double insert.
      We then re-read the existing row and return it (or conflict on payload mismatch).

    This protects against duplicate charges during client retries and also against "unknown commit outcome"
    when a connection drops around commit time (client can safely retry same request).
    """
    from_uid, to_uid, amt, currency, idem_key, note = _validate_transfer_inputs(
        from_account_id=from_account_id, to_account_id=to_account_id,
        amount=amount, currency=currency, idempotency_key=idempotency_key, note=note,
    )
    req_hash = _canonical_request_hash(
        from_account_id=str(from_uid), to_account_id=str(to_uid), amount=amt, currency=currency, note=note
    )

    def work(conn):
        with conn.cursor() as cur:
            # 1) Check for existing transfer with same idempotency key
            cur.execute(
                """
                SELECT id, idempotency_key, from_account_id, to_account_id, amount, currency, status,
                       request_hash, note, failure_reason, created_at
                FROM transfers
                WHERE idempotency_key = %s
                """,
                (idem_key,),
            )
            existing = cur.fetchone()
            if existing:
                if existing["request_hash"] != req_hash:
                    raise IdempotencyConflictError(
                        "idempotency_key was already used with a different transfer payload",
                        details={"idempotency_key": idem_key}
                    )
                return {**existing, "idempotent_replay": True}

            # 2) Lock account rows in deterministic order to avoid deadlocks
            cur.execute(
                """
                SELECT id, owner_name, balance, currency, status
                FROM accounts
                WHERE id IN (%s, %s)
                ORDER BY id
                FOR UPDATE
                """,
                (from_uid, to_uid),
            )
            rows = cur.fetchall()
            by_id = {row["id"]: row for row in rows}

            from_acct = by_id.get(from_uid)
            to_acct = by_id.get(to_uid)
            if not from_acct:
                raise NotFoundError("Sender account not found", details={"from_account_id": str(from_uid)})
            if not to_acct:
                raise NotFoundError("Receiver account not found", details={"to_account_id": str(to_uid)})

            # 3) Validate business rules
            if from_acct["status"] != "active":
                raise AccountNotActiveError("Sender account is not active", details={"account_id": str(from_uid), "status": from_acct["status"]})
            if to_acct["status"] != "active":
                raise AccountNotActiveError("Receiver account is not active", details={"account_id": str(to_uid), "status": to_acct["status"]})
            if from_acct["currency"] != currency or to_acct["currency"] != currency:
                raise ValidationError("Account currency mismatch", details={
                    "transfer_currency": currency,
                    "from_currency": from_acct["currency"],
                    "to_currency": to_acct["currency"],
                })
            if Decimal(from_acct["balance"]) < amt:
                raise InsufficientFundsError(
                    "Insufficient funds",
                    details={
                        "account_id": str(from_uid),
                        "balance": str(from_acct["balance"]),
                        "requested_amount": str(amt),
                    },
                )

            # 4) Apply balance updates atomically
            cur.execute(
                """
                UPDATE accounts
                SET balance = balance - %s, updated_at = now()
                WHERE id = %s AND balance >= %s
                RETURNING balance
                """,
                (amt, from_uid, amt),
            )
            updated_from = cur.fetchone()
            if not updated_from:
                # Defensive: concurrent change despite FOR UPDATE should be rare, but handle safely.
                raise InsufficientFundsError("Insufficient funds (concurrent update)", details={"account_id": str(from_uid)})

            cur.execute(
                """
                UPDATE accounts
                SET balance = balance + %s, updated_at = now()
                WHERE id = %s
                RETURNING balance
                """,
                (amt, to_uid),
            )
            updated_to = cur.fetchone()

            # 5) Insert ledger row (idempotency enforced by unique constraint)
            cur.execute(
                """
                INSERT INTO transfers (
                    idempotency_key, from_account_id, to_account_id, amount, currency,
                    status, request_hash, note
                ) VALUES (%s, %s, %s, %s, %s, 'completed', %s, %s)
                RETURNING id, idempotency_key, from_account_id, to_account_id, amount, currency, status,
                          request_hash, note, failure_reason, created_at
                """,
                (idem_key, from_uid, to_uid, amt, currency, req_hash, note),
            )
            transfer = cur.fetchone()

            # 6) Audit log (best-effort inside same tx for consistency of the demo)
            cur.execute(
                """
                INSERT INTO audit_log (event_type, entity_type, entity_id, details)
                VALUES ('transfer_completed', 'transfer', %s, %s::jsonb)
                """,
                (transfer["id"], json.dumps({
                    "from_account_id": str(from_uid),
                    "to_account_id": str(to_uid),
                    "amount": str(amt),
                    "currency": currency,
                    "idempotency_key": idem_key,
                })),
            )

            return {
                **transfer,
                "idempotent_replay": False,
                "from_balance_after": updated_from["balance"],
                "to_balance_after": updated_to["balance"],
            }

    try:
        return run_tx(work)
    except pg_errors.UniqueViolation as exc:
        # Race: another concurrent request inserted the same idempotency_key first.
        # Re-read and return if same payload; otherwise conflict.
        existing = run_query(
            """
            SELECT id, idempotency_key, from_account_id, to_account_id, amount, currency, status,
                   request_hash, note, failure_reason, created_at
            FROM transfers WHERE idempotency_key = %s
            """,
            (idem_key,),
            fetch="one",
        )
        if existing and existing["request_hash"] == req_hash:
            return {**existing, "idempotent_replay": True}
        if existing:
            raise IdempotencyConflictError(
                "idempotency_key was already used with a different transfer payload",
                details={"idempotency_key": idem_key},
            ) from exc
        raise ConflictError("Concurrent insert conflict", details={"idempotency_key": idem_key}) from exc


def get_transfer(transfer_id: str) -> Dict[str, Any]:
    try:
        tid = uuid.UUID(str(transfer_id))
    except Exception:
        raise ValidationError("Invalid transfer id")
    row = run_query(
        """
        SELECT id, idempotency_key, from_account_id, to_account_id, amount, currency, status,
               request_hash, note, failure_reason, created_at
        FROM transfers WHERE id = %s
        """,
        (tid,),
        fetch="one",
    )
    if not row:
        raise NotFoundError("Transfer not found", details={"transfer_id": str(tid)})
    return row


def list_transfers(*, account_id: Optional[str] = None, limit: int = 100, offset: int = 0):
    limit = max(1, min(int(limit), 500))
    offset = max(0, int(offset))
    if account_id:
        try:
            uid = uuid.UUID(str(account_id))
        except Exception:
            raise ValidationError("Invalid account id")
        return run_query(
            """
            SELECT id, idempotency_key, from_account_id, to_account_id, amount, currency, status,
                   request_hash, note, failure_reason, created_at
            FROM transfers
            WHERE from_account_id = %s OR to_account_id = %s
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s
            """,
            (uid, uid, limit, offset),
            fetch="all",
        )
    return run_query(
        """
        SELECT id, idempotency_key, from_account_id, to_account_id, amount, currency, status,
               request_hash, note, failure_reason, created_at
        FROM transfers
        ORDER BY created_at DESC
        LIMIT %s OFFSET %s
        """,
        (limit, offset),
        fetch="all",
    )


def get_account_history(account_id: str, *, limit: int = 100, offset: int = 0):
    # Validates UUID and existence
    from .accounts import get_account
    get_account(account_id)
    try:
        uid = uuid.UUID(str(account_id))
    except Exception:
        raise ValidationError("Invalid account id")
    limit = max(1, min(int(limit), 500))
    offset = max(0, int(offset))
    return run_query(
        """
        SELECT transfer_id, created_at, idempotency_key, amount, currency, status,
               from_account_id, to_account_id, note, signed_amount
        FROM account_ledger
        WHERE account_id = %s
        ORDER BY created_at DESC
        LIMIT %s OFFSET %s
        """,
        (uid, limit, offset),
        fetch="all",
    )
