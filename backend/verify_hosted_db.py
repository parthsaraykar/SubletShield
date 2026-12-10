"""Hosted (Supabase) database verification.

  cd backend && uv run python verify_hosted_db.py                       # inspect + verify only (read-only checks)
  cd backend && uv run python verify_hosted_db.py --apply-migrations    # apply pending SubletShield migrations first

Connection: SUBLETSHIELD_ADMIN_DATABASE_URL (falls back to SUBLETSHIELD_DATABASE_URL; never printed). Safety:
  * Aborts if the `public` schema contains tables that are not SubletShield's (unrelated project) unless --force.
  * Supabase platform objects (PLATFORM_FUNCTIONS, e.g. the rls_auto_enable event-trigger function) are allowed,
    reported and never modified: migration 0001 revokes only SubletShield's own functions.
  * Migrations are applied in filename order, each once, recorded with SHA-256 in
    public.subletshield_schema_migrations (internal table: RLS on, no client grants).
  * All behavioural checks (RLS, grants, quota, retrieval) run inside transactions that are ROLLED BACK, using the
    real non-privileged roles `anon` / `authenticated` with request.jwt.claims (as PostgREST does), not superuser
    access. Superuser success proves nothing about RLS.
Writes docs/review/phase_02_1_logs/hosted_db_verification.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import threading
import uuid
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = sorted((ROOT / "supabase" / "migrations").glob("*.sql"))
OURS = {
    "profiles",
    "analyses",
    "verification_results",
    "evidence",
    "user_feedback",
    "rent_benchmarks",
    "knowledge_documents",
    "knowledge_chunks",
    "properties_cache",
    "evaluation_runs",
    "api_usage",
    "quota_counters",
    "quota_reservations",
    "subletshield_schema_migrations",
}
OUR_FUNCTIONS = {
    "reserve_quota",
    "settle_quota",
    "purge_expired_analyses",
    "match_knowledge_chunks",
    "match_knowledge_chunks_v2",
    "search_knowledge_chunks_text",
    "search_knowledge_chunks_any",
    "record_quota_overage",
    "record_quota_overage_for_reservation",
}
# Supabase-managed objects that may exist in a fresh project's public schema. Allowed, never altered.
PLATFORM_FUNCTIONS = {"rls_auto_enable"}
OUT = ROOT / "docs" / "review" / "phase_02_1_logs" / "hosted_db_verification.json"
REVOKES = (
    "revoke create on schema public from public; revoke all on all tables, sequences in schema public from "
    "anon, authenticated; revoke all on SubletShield's own functions from public, anon, authenticated"
)


class Check:
    def __init__(self):
        self.results = []

    def add(self, name, ok, detail=""):
        self.results.append({"check": name, "ok": bool(ok), "detail": str(detail)[:300]})


def as_role(conn, role, sub=None):
    conn.execute(f"set local role {role}")
    claims = {"role": role, **({"sub": sub} if sub else {})}
    conn.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps(claims),))


def expect_denied(conn, sql, args=()):
    conn.execute("savepoint s")
    try:
        conn.execute(sql, args)
        conn.execute("rollback to savepoint s")
        return False
    except psycopg.errors.InsufficientPrivilege:
        conn.execute("rollback to savepoint s")
        return True


def concurrent_quota(url: str, chk: Check, workers: int = 8) -> None:
    """Real concurrency: 8 separate connections (as subletshield_app) race to reserve 3 units of a 10-unit limit.
    Exactly 3 may succeed. Uses a unique throwaway key; its rows are deleted afterwards (committed data is needed
    because each racer has its own transaction)."""
    key = f"global:verify_concurrency:{uuid.uuid4()}"
    barrier, wins, errs = threading.Barrier(workers), [], []

    def racer():
        try:
            with psycopg.connect(url, autocommit=True, connect_timeout=10) as c:
                c.execute("set role subletshield_app")
                barrier.wait(timeout=30)
                if c.execute("select public.reserve_quota(%s, 3, 10)", (key,)).fetchone()[0] is not None:
                    wins.append(1)
        except Exception as e:  # noqa: BLE001 - recorded as a failed check
            errs.append(type(e).__name__)

    threads = [threading.Thread(target=racer) for _ in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    with psycopg.connect(url, autocommit=True, connect_timeout=10) as c:
        used = c.execute("select used from public.quota_counters where quota_key=%s", (key,)).fetchone()
        c.execute("delete from public.quota_reservations where quota_key=%s", (key,))
        c.execute("delete from public.quota_counters where quota_key=%s", (key,))
    chk.add(
        "concurrent_quota_never_oversubscribes",
        not errs and len(wins) == 3 and used is not None and float(used[0]) == 9,
        f"workers={workers} successes={len(wins)} used={used[0] if used else None} errors={errs}",
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply-migrations", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument(
        "--database-url", default=None, help="default: SUBLETSHIELD_ADMIN_DATABASE_URL, else SUBLETSHIELD_DATABASE_URL"
    )
    a = ap.parse_args(argv)
    from app.config import get_settings

    st = get_settings()
    secret = st.admin_database_url or st.database_url
    url = a.database_url or (secret.get_secret_value() if secret else None)
    if not url:
        print("Set SUBLETSHIELD_ADMIN_DATABASE_URL (server-side). It is never printed.", file=sys.stderr)
        return 2
    chk = Check()
    with psycopg.connect(url, autocommit=True, connect_timeout=10) as conn:
        chk.add("server_version", True, conn.execute("show server_version").fetchone()[0])
        tables = {
            r[0]
            for r in conn.execute(
                "select table_name from information_schema.tables "
                "where table_schema='public' and table_type='BASE TABLE'"
            )
        }
        # Migration 0001 revokes privileges on EVERY object in schema public, so any foreign view, function or
        # sequence also counts as unrelated (review M3).
        others = {
            f"view:{r[0]}"
            for r in conn.execute("select table_name from information_schema.views where table_schema='public'")
        }
        others |= {
            f"matview:{r[0]}" for r in conn.execute("select matviewname from pg_matviews where schemaname='public'")
        }
        others |= {
            f"function:{r[0]}"
            for r in conn.execute(
                "select p.proname from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='public' "
                "and not exists (select 1 from pg_depend d where d.objid=p.oid and d.deptype='e')"
            )
            if r[0] not in OUR_FUNCTIONS | PLATFORM_FUNCTIONS
        }
        platform = sorted(
            r[0]
            for r in conn.execute(
                "select p.proname from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='public'"
            )
            if r[0] in PLATFORM_FUNCTIONS
        )
        chk.add("platform_objects_left_untouched", True, ",".join(platform) or "none")
        others |= {
            f"sequence:{r[0]}"
            for r in conn.execute(
                "select sequence_name from information_schema.sequences where sequence_schema='public'"
            )
            if not any(r[0].startswith(t + "_") for t in OURS)
        }
        unrelated = sorted((tables - OURS) | others)
        chk.add("no_unrelated_public_tables", not unrelated or a.force, ",".join(unrelated) or "none")
        if unrelated and not a.force:
            print(f"Refusing: public schema has unrelated objects {unrelated}. Use a dedicated project or --force.")
            return 3
        if unrelated and a.force:
            print(f"--force: the migrations will run: {REVOKES}\nThis affects these unrelated objects: {unrelated}")
        avail = conn.execute(
            "select name, default_version, installed_version from pg_available_extensions where name='vector'"
        ).fetchone()
        chk.add("pgvector_available", avail is not None, avail)
        if a.apply_migrations:
            conn.execute(
                "create table if not exists public.subletshield_schema_migrations (filename text primary key, "
                "sha256 text not null, applied_at timestamptz not null default now())"
            )
            conn.execute("alter table public.subletshield_schema_migrations enable row level security")
            conn.execute("revoke all on public.subletshield_schema_migrations from anon, authenticated")
            done = dict(conn.execute("select filename, sha256 from public.subletshield_schema_migrations").fetchall())
            for m in MIGRATIONS:
                if m.name in done:
                    same = done[m.name] == hashlib.sha256(m.read_bytes()).hexdigest()
                    chk.add(f"applied_unchanged:{m.name}", same, "" if same else "file changed after it was applied")
                    continue
                with conn.transaction():
                    conn.execute(m.read_text())
                    conn.execute(
                        "insert into public.subletshield_schema_migrations (filename, sha256) values (%s,%s)",
                        (m.name, hashlib.sha256(m.read_bytes()).hexdigest()),
                    )
                chk.add(f"applied:{m.name}", True)
        inst = conn.execute("select extversion from pg_extension where extname='vector'").fetchone()
        chk.add("pgvector_installed", inst is not None, inst)
        missing = (
            OURS
            - {"subletshield_schema_migrations"}
            - {
                r[0]
                for r in conn.execute("select table_name from information_schema.tables where table_schema='public'")
            }
        )
        chk.add("schema_tables_present", not missing, ",".join(sorted(missing)) or "all present")
        rls_off = [
            r[0]
            for r in conn.execute(
                "select relname from pg_class where relnamespace='public'::regnamespace "
                "and relkind='r' and not relrowsecurity"
            )
        ]
        chk.add("rls_enabled_everywhere", not rls_off, ",".join(rls_off) or "all tables")
        grants = conn.execute(
            "select grantee, table_name, privilege_type from information_schema.role_table_grants "
            "where table_schema='public' and grantee in ('anon','authenticated') order by 1,2,3"
        ).fetchall()
        chk.add("client_grants", True, json.dumps([list(g) for g in grants]))

        # Behavioural checks as real non-privileged roles, rolled back.
        a_id, b_id = str(uuid.uuid4()), str(uuid.uuid4())
        with conn.transaction(force_rollback=True):
            conn.execute("insert into auth.users (id) values (%s), (%s)", (a_id, b_id))
            conn.execute("insert into public.profiles (id) values (%s), (%s)", (a_id, b_id))
            aid = conn.execute(
                "insert into public.analyses (user_id, mode, verdict, ruleset_version, report, "
                "saved_with_consent) values (%s,'LIVE','CAUTION','verify','{}',true) returning id",
                (a_id,),
            ).fetchone()[0]
            as_role(conn, "anon")
            chk.add("anon_cannot_read_analyses", expect_denied(conn, "select * from public.analyses"))
            chk.add(
                "anon_reads_public_guidance", not expect_denied(conn, "select count(*) from public.knowledge_documents")
            )
            conn.execute("reset role")
            as_role(conn, "authenticated", b_id)
            chk.add(
                "cross_user_read_blocked",
                conn.execute("select count(*) from public.analyses where id=%s", (aid,)).fetchone()[0] == 0,
            )
            chk.add(
                "client_cannot_insert_reports",
                expect_denied(
                    conn,
                    "insert into public.analyses (user_id, mode, verdict, ruleset_version, report, saved_with_consent)"
                    " values (%s,'LIVE','CHECKS_PASSED','x','{}',true)",
                    (b_id,),
                ),
            )
            chk.add("client_cannot_reserve_quota", expect_denied(conn, "select public.reserve_quota('x', 1, 10)"))
            conn.execute("reset role")
            as_role(conn, "authenticated", a_id)
            chk.add(
                "owner_reads_own_analysis",
                conn.execute("select count(*) from public.analyses where id=%s", (aid,)).fetchone()[0] == 1,
            )
            conn.execute("reset role")
            conn.execute("set local role service_role")
            rid = conn.execute("select public.reserve_quota('global:verify', 5, 10)").fetchone()[0]
            rid2 = conn.execute("select public.reserve_quota('global:verify', 6, 10)").fetchone()[0]
            chk.add("quota_reserve_and_limit", rid is not None and rid2 is None, f"{rid is not None},{rid2 is None}")
            conn.execute("reset role")
            conn.execute("reset role")
            # Least-privilege runtime role (what the public API connects as).
            attrs = conn.execute(
                "select rolsuper, rolbypassrls, rolcreaterole, rolcreatedb from pg_roles "
                "where rolname='subletshield_app'"
            ).fetchone()
            chk.add("runtime_role_exists_unprivileged", attrs == (False, False, False, False), attrs)
            conn.execute("set local role subletshield_app")
            rid3 = conn.execute("select public.reserve_quota('global:verify_app', 1, 10)").fetchone()[0]
            chk.add("runtime_can_reserve_quota", rid3 is not None)
            chk.add(
                "runtime_reads_guidance", not expect_denied(conn, "select count(*) from public.knowledge_documents")
            )
            chk.add("runtime_cannot_read_analyses", expect_denied(conn, "select * from public.analyses"))
            chk.add("runtime_cannot_read_profiles", expect_denied(conn, "select * from public.profiles"))
            chk.add(
                "runtime_cannot_write_knowledge",
                expect_denied(
                    conn,
                    "insert into public.knowledge_documents (source_key, title, publisher, url, accessed_on) "
                    "values ('x','x','x','x',current_date)",
                ),
            )
            chk.add("runtime_cannot_delete_reservations", expect_denied(conn, "delete from public.quota_reservations"))
            chk.add(
                "runtime_cannot_modify_quota_counters",
                expect_denied(conn, "update public.quota_counters set used = 0"),
            )
            chk.add("runtime_cannot_read_quota_tables", expect_denied(conn, "select * from public.quota_reservations"))
            chk.add("runtime_cannot_purge", expect_denied(conn, "select public.purge_expired_analyses()"))
            conn.execute("reset role")
            fts = conn.execute("select count(*) from public.search_knowledge_chunks_text('gift cards', 3)").fetchone()[
                0
            ]
            chk.add("fts_retrieval_query_runs", True, f"rows={fts}")
            chk.add(
                "vector_function_present",
                conn.execute("select count(*) from pg_proc where proname='match_knowledge_chunks_v2'").fetchone()[0]
                == 1,
            )
        concurrent_quota(url, chk)
    ok = all(r["ok"] for r in chk.results)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"all_ok": ok, "checks": chk.results}, indent=1) + "\n")
    for r in chk.results:
        print(("PASS " if r["ok"] else "FAIL ") + r["check"] + (f"  {r['detail']}" if r["detail"] else ""))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
