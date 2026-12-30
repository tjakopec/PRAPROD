"""Konfiguracija crawlera iz okoline (bez tajni u kodu).

DATABASE_URL          obavezno, npr. iz /etc/praprod/praprod.env
PRAPROD_DATA_DIR      mapa za sirovi HTML i datoteke (zadano /opt/praprod/podaci)
PRAPROD_RATE_LIMIT_S  najmanji razmak zahtjeva po hostu (zadano 2.0)
PRAPROD_USER_AGENT    nadjačava user_agent vala pobiranja
PRAPROD_MAX_FILE_BYTES najveća datoteka koja se sprema (zadano 100 MB)
PRAPROD_TIMEOUT_S     timeout zahtjeva (zadano 30)
PRAPROD_MAX_PAGES     sigurnosni strop stranica po domeni, 0 = bez stropa
"""
import os
import socket
from dataclasses import dataclass


@dataclass
class Settings:
    database_url: str
    data_dir: str = "/opt/praprod/podaci"
    rate_limit_s: float = 2.0
    user_agent: str = ""
    max_file_bytes: int = 100 * 1024 * 1024
    timeout_s: float = 30.0
    max_pages: int = 0
    worker_id: str = ""

    @classmethod
    def from_env(cls):
        url = os.environ.get("DATABASE_URL", "").strip()
        if not url:
            raise RuntimeError(
                "Nedostaje DATABASE_URL u okolini "
                "(npr. set -a; . /etc/praprod/praprod.env; set +a)")
        return cls(
            database_url=url,
            data_dir=os.environ.get("PRAPROD_DATA_DIR", "/opt/praprod/podaci"),
            rate_limit_s=float(os.environ.get("PRAPROD_RATE_LIMIT_S", "2.0")),
            user_agent=os.environ.get("PRAPROD_USER_AGENT", ""),
            max_file_bytes=int(os.environ.get(
                "PRAPROD_MAX_FILE_BYTES", str(100 * 1024 * 1024))),
            timeout_s=float(os.environ.get("PRAPROD_TIMEOUT_S", "30")),
            max_pages=int(os.environ.get("PRAPROD_MAX_PAGES", "0")),
            worker_id=os.environ.get(
                "PRAPROD_WORKER_ID", f"{socket.gethostname()}-{os.getpid()}"),
        )
