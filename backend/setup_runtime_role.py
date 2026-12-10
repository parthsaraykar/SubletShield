"""Give the least-privilege runtime role (subletshield_app, created by migration 0006) a login, and point the API at it.

  cd backend && uv run python setup_runtime_role.py            # first time: moves the admin URL, sets runtime URL
  cd backend && uv run python setup_runtime_role.py --rotate   # new password for subletshield_app

What it does (no secret is ever printed):
  1. Reads the admin connection from SUBLETSHIELD_ADMIN_DATABASE_URL, or, on first run, from SUBLETSHIELD_DATABASE_URL.
  2. ALTER ROLE subletshield_app LOGIN with a fresh 32-byte random password, a connection limit and statement timeout.
     The role stays NOSUPERUSER NOBYPASSRLS NOCREATEROLE (verified after the change).
  3. Rewrites backend/.env: SUBLETSHIELD_ADMIN_DATABASE_URL = admin URL (migrations / ingestion / verification only);
     SUBLETSHIELD_DATABASE_URL = runtime URL (the API process). The previous file is kept as backend/.env.bak-<ts>
     (git-ignored by the `.env.*` rule).
  4. Connects with the runtime URL and checks current_user and a quota-free read.
Supabase's pooler (Supavisor) addresses a project role as `<role>.<project_ref>`; the same host/port is reused.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import secrets
import shutil
import sys
import time
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit

import psycopg
from psycopg import sql

ENV = Path(__file__).resolve().parent / ".env"
ROLE = "subletshield_app"


def runtime_url(admin_url: str, password: str) -> str:
    parts = urlsplit(admin_url)
    if parts.scheme not in ("postgres", "postgresql") or not parts.hostname or not parts.username:
        raise ValueError("admin URL must be postgresql://user:pass@host:port/db")
    user = unquote(parts.username)
    suffix = user.split(".", 1)[1] if "." in user else None  # pooler: postgres.<project_ref>
    new_user = f"{ROLE}.{suffix}" if suffix else ROLE
    netloc = f"{quote(new_user, safe='.')}:{quote(password, safe='')}@{parts.hostname}"
    if parts.port:
        netloc += f":{parts.port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def scram_verifier(password: str, iterations: int = 4096, salt: bytes | None = None) -> str:
    """Client-side SCRAM-SHA-256 verifier (RFC 5802 / RFC 7677, PostgreSQL format). Sending this instead of the
    plaintext keeps the password out of server statement logs (activation review L3)."""
    salt = salt or secrets.token_bytes(16)
    salted = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    client_key = hmac.new(salted, b"Client Key", hashlib.sha256).digest()
    stored_key = hashlib.sha256(client_key).digest()
    server_key = hmac.new(salted, b"Server Key", hashlib.sha256).digest()
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return f"SCRAM-SHA-256${iterations}:{b64(salt)}${b64(stored_key)}:{b64(server_key)}"


def set_env(text: str, key: str, value: str) -> str:
    lines, done = [], False
    for line in text.splitlines():
        if line.split("=", 1)[0].strip() == key:
            if not done:
                lines.append(f"{key}={value}")
                done = True
            continue
        lines.append(line)
    if not done:
        lines.append(f"{key}={value}")
    return "\n".join(lines) + "\n"


def get_env(text: str, key: str) -> str | None:
    for line in text.splitlines():
        k, _, v = line.partition("=")
        if k.strip() == key:
            return v.strip().strip('"').strip("'") or None
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rotate", action="store_true", help="issue a new password even if already configured")
    ap.add_argument("--connection-limit", type=int, default=10)
    a = ap.parse_args(argv)
    text = ENV.read_text() if ENV.exists() else ""
    admin = get_env(text, "SUBLETSHIELD_ADMIN_DATABASE_URL")
    current = get_env(text, "SUBLETSHIELD_DATABASE_URL")
    if admin and current and not a.rotate:
        print("Already configured (admin and runtime URLs present). Use --rotate for a new password.")
        return 0
    admin = admin or current
    if not admin:
        print("No database URL in backend/.env.", file=sys.stderr)
        return 2
    password = secrets.token_urlsafe(32)
    with psycopg.connect(admin, autocommit=True, connect_timeout=10) as c:
        if not c.execute("select 1 from pg_roles where rolname=%s", (ROLE,)).fetchone():
            print(f"Role {ROLE} missing: apply migrations first (verify_hosted_db.py --apply-migrations).")
            return 3
        # Identifiers are constants; the password is passed as a literal via format() quoting, never logged.
        c.execute(
            sql.SQL("alter role {} login password {} connection limit {}").format(
                sql.Identifier(ROLE), sql.Literal(scram_verifier(password)), sql.Literal(a.connection_limit)
            )
        )
        c.execute(sql.SQL("alter role {} set statement_timeout = '15s'").format(sql.Identifier(ROLE)))
        attrs = c.execute(
            "select rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolcanlogin from pg_roles where rolname=%s",
            (ROLE,),
        ).fetchone()
    if attrs != (False, False, False, False, True):
        print(f"Unexpected role attributes {attrs}; aborting before writing .env.", file=sys.stderr)
        return 4
    rt = runtime_url(admin, password)
    for attempt in range(6):  # the pooler may take a moment to see the new password
        try:
            with psycopg.connect(rt, connect_timeout=10) as c:
                who = c.execute("select current_user").fetchone()[0]
                n = c.execute("select count(*) from public.knowledge_documents").fetchone()[0]
            break
        except psycopg.OperationalError as e:
            if attempt == 5:
                print(f"Runtime login failed ({type(e).__name__}); .env not changed.", file=sys.stderr)
                return 5
            time.sleep(5)
    if ENV.exists():
        backup = ENV.with_name(f".env.bak-{int(time.time())}")
        shutil.copy2(ENV, backup)
        backup.chmod(0o600)
    text = set_env(text, "SUBLETSHIELD_ADMIN_DATABASE_URL", admin)
    text = set_env(text, "SUBLETSHIELD_DATABASE_URL", rt)
    ENV.write_text(text)
    ENV.chmod(0o600)
    print(f"OK: runtime login works as {who} (knowledge_documents visible: {n}); backend/.env updated (values hidden).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
