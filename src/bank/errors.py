from typing import Any

class BankError(Exception):
    status_code = 500
    code = "internal_error"
    def __init__(self, message: str, *, details: Any = None):
        super().__init__(message)
        self.message = message
        self.details = details
    def to_dict(self):
        payload = {"error": {"code": self.code, "message": self.message}}
        if self.details is not None:
            payload["error"]["details"] = self.details
        return payload

class ValidationError(BankError):
    status_code = 400
    code = "validation_error"

class NotFoundError(BankError):
    status_code = 404
    code = "not_found"

class ConflictError(BankError):
    status_code = 409
    code = "conflict"

class InsufficientFundsError(BankError):
    status_code = 422
    code = "insufficient_funds"

class IdempotencyConflictError(ConflictError):
    code = "idempotency_key_conflict"

class AccountNotActiveError(BankError):
    status_code = 422
    code = "account_not_active"

class ServiceUnavailableError(BankError):
    status_code = 503
    code = "service_unavailable"
