from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Dict, Any, List
import uuid

from psycopg import errors as pg_errors

from ..db import run_tx, run_query
from ..errors import ValidationError, NotFoundError, ConflictError


def _parse_amount(value: Any, field: str) -> Decimal:
    try:
        # Accept str/int/Decimal; avoid float for money
        if isinstance(value, float):
            # explicitly disallow float to prevent precision bugs
            raise InvalidOperation("float not allowed")
        amt = Decimal(str(value))
    except Exception:
        raise ValidationError(f"{field} must be a valid decimal number")
    return amt


def create_account(*, owner_name: str, email: str, initial_balance: Any = "0", currency: str = "EGP") -> Dict[str, Any]:
    if not owner_name or not owner_name.strip():
        raise ValidationError("owner_name is required")
    if not email or not email.strip() or "@" not in email:
        raise ValidationError("valid email is required")
    currency = (currency or "EGP").strip().upper()
    if len(currency) != 3:
        raise ValidationError("currency must be a 3-letter code")

    balance = _parse_amount(initial_balance, "initial_balance")
    if balance < 0:
        raise ValidationError("initial_balance cannot be negative")
    # quantize to 4 dp
    balance = balance.quantize(Decimal("0.0001"))

    def work(conn):
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO accounts (owner_name, email, balance, currency)
                VALUES (%s, %s, %s, %s)
                RETURNING id, owner_name, email, balance, currency, status, created_at, updated_at
                """,
                (owner_name.strip(), email.strip().lower(), balance, currency),
            )
            return cur.fetchone()

    try:
        return run_tx(work)
    except pg_errors.UniqueViolation as exc:
        raise ConflictError("An account with this email already exists", details={"email": email.lower()}) from exc


def get_account(account_id: str) -> Dict[str, Any]:
    try:
        uid = uuid.UUID(str(account_id))
    except Exception:
        raise ValidationError("Invalid account id")
    row = run_query(
        """
        SELECT id, owner_name, email, balance, currency, status, created_at, updated_at
        FROM accounts WHERE id = %s
        """,
        (uid,),
        fetch="one",
    )
    if not row:
        raise NotFoundError("Account not found", details={"account_id": str(uid)})
    return row


def list_accounts(*, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
    limit = max(1, min(int(limit), 500))
    offset = max(0, int(offset))
    return run_query(
        """
        SELECT id, owner_name, email, balance, currency, status, created_at, updated_at
        FROM accounts
        ORDER BY created_at DESC
        LIMIT %s OFFSET %s
        """,
        (limit, offset),
        fetch="all",
    )


def get_balance(account_id: str) -> Dict[str, Any]:
    acct = get_account(account_id)
    return {"account_id": acct["id"], "balance": acct["balance"], "currency": acct["currency"], "status": acct["status"]}
