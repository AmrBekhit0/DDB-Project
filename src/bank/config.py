import os
from dataclasses import dataclass, field
from typing import List
from dotenv import load_dotenv

load_dotenv()

def _bool(v: str, default: bool=False) -> bool:
    if v is None:
        return default
    return v.strip().lower() in {"1","true","yes","on"}

@dataclass
class Config:
    database_url: str = os.getenv("DATABASE_URL", "postgresql://root@localhost:26257/bank?sslmode=disable")
    # Comma-separated host:port endpoints. Include HAProxy and/or direct node ports for failover.
    # Defaults match docker-compose: HAProxy=26257, roach1=26260, roach2=26258, roach3=26259
    db_endpoints: List[str] = field(default_factory=lambda: [e.strip() for e in os.getenv("DB_ENDPOINTS", "localhost:26257,localhost:26260,localhost:26258,localhost:26259").split(",") if e.strip()])
    db_name: str = os.getenv("DB_NAME", "bank")
    db_user: str = os.getenv("DB_USER", "root")
    db_password: str = os.getenv("DB_PASSWORD", "")
    db_sslmode: str = os.getenv("DB_SSLMODE", "disable")
    db_connect_timeout: int = int(os.getenv("DB_CONNECT_TIMEOUT", "5"))
    db_app_name: str = os.getenv("DB_APP_NAME", "banking_transfer_app")

    tx_max_retries: int = int(os.getenv("TX_MAX_RETRIES", "5"))
    tx_retry_backoff_base: float = float(os.getenv("TX_RETRY_BACKOFF_BASE", "0.1"))
    tx_retry_backoff_max: float = float(os.getenv("TX_RETRY_BACKOFF_MAX", "2.0"))

    api_host: str = os.getenv("API_HOST", "0.0.0.0")
    api_port: int = int(os.getenv("API_PORT", "8000"))
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    def endpoint_dsn(self, endpoint: str) -> str:
        host, port = endpoint.split(":", 1)
        # Cockroach insecure default uses root with no password
        auth = self.db_user
        if self.db_password:
            auth = f"{self.db_user}:{self.db_password}"
        return f"postgresql://{auth}@{host}:{port}/{self.db_name}?sslmode={self.db_sslmode}&connect_timeout={self.db_connect_timeout}&application_name={self.db_app_name}"

    def all_dsns(self) -> List[str]:
        # Primary DATABASE_URL first, then explicit endpoints as fallbacks (deduped)
        dsns = [self.database_url]
        for ep in self.db_endpoints:
            dsn = self.endpoint_dsn(ep)
            if dsn not in dsns:
                dsns.append(dsn)
        return dsns

config = Config()
