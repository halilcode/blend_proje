"""Create a fresh development database or prepare settings for manual restore."""

import argparse
import getpass
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("fresh", "restore"), default="fresh")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    if args.demo and args.mode != "fresh":
        parser.error("--demo is only available during fresh installation")

    os.chdir(ROOT)
    env_file = ROOT / ".env"
    if not env_file.exists():
        template = (ROOT / ".env.example").read_text(encoding="utf-8")
        content = template.replace("SECRET_KEY=\n", f"SECRET_KEY={secrets.token_urlsafe(48)}\n", 1)
        with env_file.open("x", encoding="utf-8") as handle:
            handle.write(content)

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connection

    django.setup()
    call_command("check")
    if args.mode == "restore":
        print("Configuration prepared. Follow RESTORE.md before applying migrations.")
        return

    if not settings.DEBUG:
        parser.error("fresh setup is intended for DEBUG=1 development databases")
    if connection.vendor == "sqlite" and Path(connection.settings_dict["NAME"]).exists():
        parser.error("existing SQLite file detected; follow RESTORE.md or use a new SQLite path")
    if connection.vendor == "postgresql" and connection.introspection.table_names():
        parser.error("existing PostgreSQL tables detected; follow RESTORE.md or use a new database")
    call_command("migrate", interactive=False)
    if args.demo:
        if not os.getenv("OUTCOMIA_DEMO_PASSWORD"):
            if not sys.stdin.isatty():
                parser.error("supply OUTCOMIA_DEMO_PASSWORD in the environment for non-interactive demo setup")
            candidate = getpass.getpass("New local demo password: ")
            if len(candidate) < 12:
                parser.error("use a demo password of at least 12 characters")
            os.environ["OUTCOMIA_DEMO_PASSWORD"] = candidate
        call_command("seed_demo")


if __name__ == "__main__":
    main()

