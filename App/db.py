"""
Database connectivity and transaction helpers.

Key responsibilities:
- Provide connections using a DSN list (HAProxy endpoint + direct node fallbacks).
- Connection failover: if a connection attempt fails, try the next endpoint.
- Transaction retry: retry the FULL transaction on CockroachDB retryable errors (40001 / SerializationFailure / DeadlockDetected).
- Exponential backoff with jitter and bounded attempts.
- Safety for "unknown commit result": if commit fails with a transient connection error,
  we do NOT blindly retry a non-idempotent transaction. For transfers (idempotent by key)
  the service layer can safely re-issue the same request.

This module uses psycopg 3 (psycopg) which is PostgreSQL-compatible and works with CockroachDB.
"""
from __future__ import annotations

import logging
import random
import time
from contextlib import contextmanager
from typing import Any, Callable, Iterator, Optional, Sequence, TypeVar

import psycopg
from psycopg.rows import dict_row
from psycopg import errors as pg_errors

from .config import config
from .errors import ServiceUnavailableError

log = logging.getLogger(__name__)
T = TypeVar("T")

# CockroachDB retryable errors are signaled via SQLSTATE 40001 (serialization failure)
# and sometimes deadlocks. psycopg exposes them as SerializationFailure / DeadlockDetected.
RETRYABLE_SQLSTATES = {"40001", "40P01"}

# Transient connection/operational errors that warrant reconnect / endpoint failover.
TRANSIENT_CONNECTION_CLASSES = (
    pg_errors.OperationalError,
    pg_errors.InterfaceError,
)

class TransactionError(RuntimeError):
    """Raised when a transaction fails after retries or with a non-retryable error."""


def _is_retryable(exc: BaseException) -> bool:
    # psycopg exposes sqlstate on DB-API errors
    sqlstate = getattr(exc, "sqlstate", None)
    if sqlstate in RETRYABLE_SQLSTATES:
        return True
    # Also handle by class name as a fallback (defensive)
    if isinstance(exc, (pg_errors.SerializationFailure, pg_errors.DeadlockDetected)):
        return True
    return False


def _is_transient_connection(exc: BaseException) -> bool:
    if isinstance(exc, TRANSIENT_CONNECTION_CLASSES):
        # Some OperationalErrors are server-side issues (not connectivity) but retrying
        # the connection attempt on another endpoint is still reasonable.
        return True
    # psycopg3 raises connection errors with sqlstate None frequently
    msg = str(exc).lower()
    transient_markers = [
        "connection refused", "connection failed", "timeout", "timed out",
        "server closed the connection", "terminating connection", "connection reset",
        "could not receive data", "could not send data", "broken pipe", "ssl syscall error",
        "admin shutdown", "cannot connect now", "connection is closed"
    ]
    return any(m in msg for m in transient_markers)


def _sleep_backoff(attempt: int, base: float, cap: float) -> None:
    # Exponential backoff with full jitter
    exp = min(cap, base * (2 ** (attempt - 1)))
    delay = random.uniform(0, exp)
    log.warning("Retrying transaction after transient error (attempt=%s, sleep=%.3fs)", attempt, delay)
    time.sleep(delay)


def connect_with_failover(*, autocommit: bool = False) -> psycopg.Connection:
    """Try to connect using configured DSNs in order. Raises ServiceUnavailableError if all fail."""
    last_exc: Optional[BaseException] = None
    dsns = config.all_dsns()
    for i, dsn in enumerate(dsns):
        try:
            conn = psycopg.connect(
                dsn,
                autocommit=autocommit,
                row_factory=dict_row,
                connect_timeout=config.db_connect_timeout,
            )
            # Basic sanity check
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            if i > 0:
                log.info("Connected via fallback endpoint index %s", i)
            return conn
        except Exception as exc:  # noqa: BLE001 - we want to try next endpoint
            last_exc = exc
            log.warning("Connection attempt failed for endpoint %s/%s: %s", i + 1, len(dsns), exc)
            continue
    raise ServiceUnavailableError(
        "Unable to connect to any CockroachDB endpoint. Check cluster/HAProxy status.",
        details={"attempted_endpoints": len(dsns), "last_error": str(last_exc)},
    )


@contextmanager
def get_connection(*, autocommit: bool = False) -> Iterator[psycopg.Connection]:
    conn = connect_with_failover(autocommit=autocommit)
    try:
        yield conn
    finally:
        try:
            conn.close()
        except Exception:
            pass


def run_tx(fn: Callable[[psycopg.Connection], T], *, max_retries: Optional[int] = None) -> T:
    """
    Execute `fn(conn)` inside a transaction with retry on retryable errors.

    IMPORTANT:
    - `fn` must be side-effect free outside the DB transaction (or idempotent) because it may be re-executed.
    - `fn` should use the provided connection/cursor only; do not commit/rollback inside it.
    - The entire transaction is retried (not just a single statement), as required by CockroachDB.

    If a transient connection error happens during commit, we surface a ServiceUnavailableError.
    Callers implementing idempotent operations (e.g., transfers with idempotency_key) can safely
    re-submit the same request; the server-side idempotency will return the original result.
    """
    retries = config.tx_max_retries if max_retries is None else max_retries
    last_exc: Optional[BaseException] = None

    for attempt in range(1, retries + 1):
        conn = None
        try:
            conn = connect_with_failover(autocommit=False)
            try:
                result = fn(conn)
                conn.commit()
                return result
            except Exception as exc:
                # Roll back and decide whether to retry
                try:
                    conn.rollback()
                except Exception:
                    pass
                last_exc = exc

                if _is_retryable(exc) and attempt < retries:
                    log.warning(
                        "Retryable transaction error (sqlstate=%s, attempt=%s/%s): %s",
                        getattr(exc, "sqlstate", None), attempt, retries, exc,
                    )
                    _sleep_backoff(attempt, config.tx_retry_backoff_base, config.tx_retry_backoff_max)
                    continue

                if _is_transient_connection(exc) and attempt < retries:
                    # Connection dropped mid-transaction; safe to retry the whole transaction
                    # because we never committed.
                    log.warning("Transient connection error during transaction (attempt=%s/%s): %s", attempt, retries, exc)
                    _sleep_backoff(attempt, config.tx_retry_backoff_base, config.tx_retry_backoff_max)
                    continue

                # Non-retryable or out of attempts
                if _is_retryable(exc):
                    raise ServiceUnavailableError(
                        "Transaction failed after retrying serialization/deadlock errors.",
                        details={"sqlstate": getattr(exc, "sqlstate", None), "attempts": attempt, "last_error": str(exc)},
                    ) from exc
                raise
        except (pg_errors.SerializationFailure, pg_errors.DeadlockDetected) as exc:
            # Should have been handled above, but keep defensive.
            last_exc = exc
            if attempt < retries:
                _sleep_backoff(attempt, config.tx_retry_backoff_base, config.tx_retry_backoff_max)
                continue
            raise ServiceUnavailableError(
                "Transaction failed after retrying serialization/deadlock errors.",
                details={"sqlstate": getattr(exc, "sqlstate", None), "attempts": attempt, "last_error": str(exc)},
            ) from exc
        except ServiceUnavailableError:
            raise
        except Exception as exc:
            # If commit failed with a transient error, the commit outcome may be unknown.
            # We cannot safely auto-retry a non-idempotent transaction here.
            if _is_transient_connection(exc) and "commit" in str(exc).lower():
                raise ServiceUnavailableError(
                    "Connection lost during commit; transaction outcome is unknown. "
                    "Retry the request with the same idempotency key if this was a transfer.",
                    details={"last_error": str(exc)},
                ) from exc
            # For other transient errors after we've exhausted retries or decided not to retry:
            if _is_transient_connection(exc):
                raise ServiceUnavailableError(
                    "Database connection error after retries.",
                    details={"last_error": str(exc), "attempts": attempt},
                ) from exc
            raise
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    # Should not reach
    raise ServiceUnavailableError("Transaction failed after retries.", details={"last_error": str(last_exc)})


def run_query(sql: str, params: Optional[Sequence[Any]] = None, *, fetch: str = "all") -> Any:
    """Simple helper for read-only queries (no explicit retry loop needed for single-statement reads)."""
    with get_connection(autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            if fetch == "one":
                return cur.fetchone()
            if fetch == "all":
                return cur.fetchall()
            if fetch == "none":
                return None
            raise ValueError(f"invalid fetch mode: {fetch}")


def health_check() -> dict:
    """Return basic cluster connectivity info."""
    try:
        with get_connection(autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT now() AS now, crdb_internal.node_id() AS node_id")
                row = cur.fetchone()
                return {"ok": True, "node_id": row["node_id"], "now": str(row["now"])}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
