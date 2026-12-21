from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal

from .services import accounts as acct_svc
from .services import transfers as xfer_svc
from .db import health_check
from .errors import BankError


def _print(data):
    def default(o):
        if isinstance(o, Decimal):
            return str(o)
        if hasattr(o, "isoformat"):
            return o.isoformat()
        if hasattr(o, "hex"):
            return str(o)
        return str(o)
    print(json.dumps(data, indent=2, default=default, ensure_ascii=False))


def cmd_health(args):
    _print(health_check())


def cmd_create_account(args):
    acct = acct_svc.create_account(
        owner_name=args.name,
        email=args.email,
        initial_balance=args.balance,
        currency=args.currency,
    )
    _print({"account": acct})


def cmd_get_account(args):
    _print({"account": acct_svc.get_account(args.id)})


def cmd_balance(args):
    _print(acct_svc.get_balance(args.id))


def cmd_list_accounts(args):
    _print({"accounts": acct_svc.list_accounts(limit=args.limit, offset=args.offset)})


def cmd_transfer(args):
    t = xfer_svc.create_transfer(
        from_account_id=args.from_account,
        to_account_id=args.to_account,
        amount=args.amount,
        currency=args.currency,
        idempotency_key=args.idempotency_key,
        note=args.note,
    )
    _print({"transfer": t})


def cmd_transfer_get(args):
    _print({"transfer": xfer_svc.get_transfer(args.id)})


def cmd_history(args):
    rows = xfer_svc.get_account_history(args.account_id, limit=args.limit, offset=args.offset)
    _print({"account_id": args.account_id, "transfers": rows})


def build_parser():
    p = argparse.ArgumentParser(prog="bank", description="Distributed Banking Transfer System CLI (CockroachDB)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("health", help="Check DB connectivity")
    s.set_defaults(func=cmd_health)

    s = sub.add_parser("create-account", help="Create an account")
    s.add_argument("--name", required=True)
    s.add_argument("--email", required=True)
    s.add_argument("--balance", default="0")
    s.add_argument("--currency", default="EGP")
    s.set_defaults(func=cmd_create_account)

    s = sub.add_parser("get-account", help="Get account details")
    s.add_argument("id")
    s.set_defaults(func=cmd_get_account)

    s = sub.add_parser("balance", help="Get account balance")
    s.add_argument("id")
    s.set_defaults(func=cmd_balance)

    s = sub.add_parser("list-accounts", help="List accounts")
    s.add_argument("--limit", type=int, default=100)
    s.add_argument("--offset", type=int, default=0)
    s.set_defaults(func=cmd_list_accounts)

    s = sub.add_parser("transfer", help="Transfer money between accounts")
    s.add_argument("--from-account", required=True)
    s.add_argument("--to-account", required=True)
    s.add_argument("--amount", required=True)
    s.add_argument("--currency", default="EGP")
    s.add_argument("--idempotency-key", required=True)
    s.add_argument("--note")
    s.set_defaults(func=cmd_transfer)

    s = sub.add_parser("get-transfer", help="Get transfer by ID")
    s.add_argument("id")
    s.set_defaults(func=cmd_transfer_get)

    s = sub.add_parser("history", help="Get account transfer history")
    s.add_argument("account_id")
    s.add_argument("--limit", type=int, default=100)
    s.add_argument("--offset", type=int, default=0)
    s.set_defaults(func=cmd_history)

    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except BankError as e:
        _print(e.to_dict())
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
