"""Bu bilgisayardaki siteyi PostgreSQL ve cache ile çalışacak hâle getirir.

Önce PostgreSQL'i kurun, sonra: python scripts/use_postgres.py
"""

import getpass
import os
import secrets
import subprocess
import sys
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parent.parent
DATABASE = "outcomia"


def update_env(values):
    """Set these keys in .env and leave every other line as it is."""
    path = ROOT / ".env"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    kept = [line for line in lines if line.partition("=")[0].strip() not in values]
    if not any(line.startswith("SECRET_KEY=") and line.strip() != "SECRET_KEY=" for line in kept):
        kept = [line for line in kept if not line.startswith("SECRET_KEY=")]
        kept.append(f"SECRET_KEY={secrets.token_urlsafe(48)}")
    path.write_text("\n".join([*kept, *(f"{key}={value}" for key, value in values.items())]) + "\n", encoding="utf-8")


def main():
    host = os.getenv("POSTGRES_HOST") or "localhost"
    port = os.getenv("POSTGRES_PORT") or "5432"
    user = os.getenv("POSTGRES_USER") or "postgres"
    password = os.getenv("POSTGRES_PASSWORD") or getpass.getpass(
        "PostgreSQL parolası (kurulumda belirlediğiniz, yazarken görünmez): ")
    if any(character in password for character in "\"'#\\ $") or not password:
        sys.exit("Parolada boşluk, tırnak, #, $ veya ters bölü olmamalı.")
    try:
        with psycopg.connect(host=host, port=port, user=user, password=password, dbname="postgres",
                             autocommit=True, connect_timeout=5) as connection:
            if not connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", [DATABASE]).fetchone():
                connection.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0").format(
                    sql.Identifier(DATABASE)))
    except psycopg.OperationalError as exc:
        sys.exit(f"PostgreSQL'e bağlanılamadı. Parolayı ve PostgreSQL'in çalıştığını kontrol edin.\n{exc}")
    update_env({
        "DATABASE_URL": "", "POSTGRES_HOST": host, "POSTGRES_PORT": port, "POSTGRES_DB": DATABASE,
        "POSTGRES_USER": user, "POSTGRES_PASSWORD": password, "ANALYTICS_CACHE_SECONDS": "30",
    })
    environment = {key: value for key, value in os.environ.items()
                   if not key.startswith("POSTGRES_") and key not in ("DATABASE_URL", "ANALYTICS_CACHE_SECONDS")}
    for command in (["migrate", "-v", "0"], ["seed_role_demo", "--if-empty"], ["refresh_scores"]):
        subprocess.run([sys.executable, "manage.py", *command], cwd=ROOT, env=environment, check=True)
    print("\nHazır: PostgreSQL ve cache açık. Siteyi başlatın: python manage.py runserver")


if __name__ == "__main__":
    main()
