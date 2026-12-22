"""Kullanıcı ekleme. Yönetici bağlantısıyla, kurulum adımında çalışır:

    docker compose run --rm migrate python -m app.users                      örnek iki kullanıcı
    docker compose run --rm migrate python -m app.users ayse "Ayşe Yılmaz"   tek kullanıcı; varsa parolasını yeniler
"""

import secrets
import sys
from uuid import UUID

import psycopg
from argon2 import PasswordHasher

hasher = PasswordHasher()


def create_user(conn: psycopg.Connection, username: str, display_name: str, password: str) -> UUID:
    return conn.execute(
        """INSERT INTO users (username, display_name, password_hash) VALUES (%s, %s, %s)
           ON CONFLICT (username) DO UPDATE SET display_name = excluded.display_name, password_hash = excluded.password_hash,
               failed_logins = 0, locked_until = NULL
           RETURNING id""", (username, display_name, hasher.hash(password))).fetchone()[0]


def add_with_random_password(conn: psycopg.Connection, people: list[tuple[str, str]]) -> dict[str, str]:
    """Parolalar yalnızca burada görünür; veritabanında yalnızca özetleri durur."""
    passwords = {username: secrets.token_urlsafe(12) for username, _ in people}
    for username, name in people:
        user = create_user(conn, username, name, passwords[username])
        conn.execute("DELETE FROM sessions WHERE user_id = %s", (user,))  # parola yenilenince eski oturumlar biter
    return passwords


if __name__ == "__main__":
    import os

    if len(sys.argv) not in (1, 3):
        sys.exit(__doc__)
    people = [(sys.argv[1], sys.argv[2])] if len(sys.argv) == 3 else [("ayse", "Ayşe Yılmaz"), ("can", "Can Demir")]
    with psycopg.connect(os.environ["ADMIN_DATABASE_URL"], autocommit=True) as c:
        for name, password in add_with_random_password(c, people).items():
            print(f"{name}  {password}")
