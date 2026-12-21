"""Rolleri ve şemayı kurar. Yalnızca kurulum adımında, yönetici bağlantısıyla çalışır."""

from pathlib import Path

import psycopg
from psycopg import sql

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def migrate(admin_url: str, passwords: dict[str, str]) -> list[str]:
    applied = []
    with psycopg.connect(admin_url) as c:
        c.execute("SELECT pg_advisory_xact_lock(42)")
        for role in ("app", "runner", "worker"):
            if not c.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
                c.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(role)))
            c.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(role), sql.Literal(passwords[role])))
        c.execute("GRANT app TO runner")
        c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)")
        done = {r[0] for r in c.execute("SELECT name FROM schema_migrations")}
        for path in sorted(MIGRATIONS.glob("*.sql")):
            if path.name not in done:
                c.execute(path.read_text(encoding="utf-8"))
                c.execute("INSERT INTO schema_migrations VALUES (%s)", (path.name,))
                applied.append(path.name)
    return applied


if __name__ == "__main__":
    import os

    print("Uygulanan:", migrate(os.environ["ADMIN_DATABASE_URL"], {
        "app": os.environ["APP_DB_PASSWORD"],
        "runner": os.environ["RUNNER_DB_PASSWORD"],
        "worker": os.environ["WORKER_DB_PASSWORD"],
    }) or "yok")
