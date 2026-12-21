from __future__ import annotations

from flask import Blueprint, request, jsonify
from decimal import Decimal

from ..services import accounts as acct_svc
from ..services import transfers as xfer_svc
from ..errors import BankError
from ..db import health_check

api = Blueprint("api", __name__)


def _json_body():
    data = request.get_json(silent=True)
    if data is None:
        # allow empty body for some endpoints
        return {}
    if not isinstance(data, dict):
        raise BankError("JSON body must be an object")  # will be 500; but validated below
    return data


def _serialize(obj):
    """Convert Decimals/UUIDs/datetimes to JSON-safe types."""
    if isinstance(obj, list):
        return [_serialize(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _serialize(v) for k, v in obj.items()}
    if isinstance(obj, Decimal):
        # keep as string to avoid float precision issues in money
        return str(obj)
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    if hasattr(obj, "hex") and hasattr(obj, "int"):  # UUID
        return str(obj)
    return obj


@api.errorhandler(BankError)
def handle_bank_error(err: BankError):
    return jsonify(_serialize(err.to_dict())), err.status_code


@api.errorhandler(Exception)
def handle_unexpected(err: Exception):
    # Don't leak internals; log in real life
    return jsonify({"error": {"code": "internal_error", "message": "Unexpected server error", "details": str(err)}}), 500


@api.get("/health")
def health():
    h = health_check()
    return jsonify(_serialize(h)), (200 if h.get("ok") else 503)


@api.post("/accounts")
def create_account():
    body = _json_body()
    acct = acct_svc.create_account(
        owner_name=body.get("owner_name"),
        email=body.get("email"),
        initial_balance=body.get("initial_balance", "0"),
        currency=body.get("currency", "EGP"),
    )
    return jsonify(_serialize({"account": acct})), 201


@api.get("/accounts")
def list_accounts():
    limit = request.args.get("limit", 100)
    offset = request.args.get("offset", 0)
    rows = acct_svc.list_accounts(limit=limit, offset=offset)
    return jsonify(_serialize({"accounts": rows, "limit": int(limit), "offset": int(offset)}))


@api.get("/accounts/<account_id>")
def get_account(account_id: str):
    acct = acct_svc.get_account(account_id)
    return jsonify(_serialize({"account": acct}))


@api.get("/accounts/<account_id>/balance")
def get_balance(account_id: str):
    bal = acct_svc.get_balance(account_id)
    return jsonify(_serialize(bal))


@api.get("/accounts/<account_id>/transfers")
def get_account_transfers(account_id: str):
    limit = request.args.get("limit", 100)
    offset = request.args.get("offset", 0)
    rows = xfer_svc.get_account_history(account_id, limit=limit, offset=offset)
    return jsonify(_serialize({"account_id": account_id, "transfers": rows, "limit": int(limit), "offset": int(offset)}))


@api.post("/transfers")
def create_transfer():
    body = _json_body()
    idem = request.headers.get("Idempotency-Key") or body.get("idempotency_key")
    transfer = xfer_svc.create_transfer(
        from_account_id=body.get("from_account_id"),
        to_account_id=body.get("to_account_id"),
        amount=body.get("amount"),
        currency=body.get("currency", "EGP"),
        idempotency_key=idem,
        note=body.get("note"),
    )
    status = 200 if transfer.get("idempotent_replay") else 201
    return jsonify(_serialize({"transfer": transfer})), status


@api.get("/transfers")
def list_transfers():
    account_id = request.args.get("account_id")
    limit = request.args.get("limit", 100)
    offset = request.args.get("offset", 0)
    rows = xfer_svc.list_transfers(account_id=account_id, limit=limit, offset=offset)
    return jsonify(_serialize({"transfers": rows, "limit": int(limit), "offset": int(offset)}))


@api.get("/transfers/<transfer_id>")
def get_transfer(transfer_id: str):
    t = xfer_svc.get_transfer(transfer_id)
    return jsonify(_serialize({"transfer": t}))
