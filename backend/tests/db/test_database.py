"""Database migration, constraint and Row Level Security tests against a local PostgreSQL + pgvector.

Safety:
  * Uses a NEW database with a unique name `subletshield_test_<hex>`; existing databases are never touched.
  * Before DROP, the name is re-validated against the prefix regex.
  * Roles anon / authenticated / service_role / ss_test_authenticator are created only if absent, and only the
    ones this run created are dropped afterwards.
Access-path realism: tests connect as `ss_test_authenticator` (LOGIN, NOSUPERUSER, NOBYPASSRLS, NOINHERIT) and
`SET ROLE` to anon/authenticated/service_role with `request.jwt.claims` — the same pattern PostgREST uses.
This is still a local approximation; hosted Supabase verification remains a deployment requirement.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import uuid
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
from psycopg import errors  # noqa: E402

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS = sorted((ROOT / "supabase" / "migrations").glob("*.sql"))
SHIM = ROOT / "supabase" / "tests" / "local_auth_shim.sql"
SEED = ROOT / "supabase" / "seed.sql"
HOST = os.environ.get("SUBLETSHIELD_TEST_PGHOST", "/tmp")
PORT = os.environ.get("SUBLETSHIELD_TEST_PGPORT", "5432")
SAFE_NAME = re.compile(r"^subletshield_test_[0-9a-f]{12}$")
AUTHENTICATOR = "ss_test_authenticator"
ROLES = ("anon", "authenticated", "service_role")
MIGRATION_ROLES = ("subletshield_app",)  # created by migrations; dropped afterwards if this run created them


def _admin(dbname="postgres"):
    return psycopg.connect(host=HOST, port=PORT, dbname=dbname, autocommit=True, connect_timeout=3)


@pytest.fixture(scope="module")
def db():
    try:
        admin = _admin()
    except psycopg.OperationalError as e:
        pytest.skip(f"local PostgreSQL not reachable: {e}")
    name = f"subletshield_test_{uuid.uuid4().hex[:12]}"
    assert SAFE_NAME.match(name)
    created_roles: list[str] = []
    with admin:
        for role in ROLES:
            if not admin.execute("select 1 from pg_roles where rolname=%s", (role,)).fetchone():
                attrs = "nologin noinherit nobypassrls" if role != "service_role" else "nologin noinherit bypassrls"
                admin.execute(f'create role "{role}" {attrs}')  # service_role mirrors Supabase (BYPASSRLS)
                created_roles.append(role)
        if not admin.execute("select 1 from pg_roles where rolname=%s", (AUTHENTICATOR,)).fetchone():
            admin.execute(f"create role {AUTHENTICATOR} login noinherit nosuperuser nobypassrls nocreatedb nocreaterole")
            created_roles.append(AUTHENTICATOR)
        admin.execute(f"grant anon, authenticated, service_role to {AUTHENTICATOR}")
        pre_existing = {r[0] for r in admin.execute("select rolname from pg_roles where rolname = any(%s)",
                                                       (list(MIGRATION_ROLES),)).fetchall()}
        admin.execute(f'create database "{name}"')
    try:
        with _admin(name) as c:
            for path in [SHIM, *MIGRATIONS, SEED]:
                c.execute(path.read_text())
            c.execute(f'grant connect on database "{name}" to {AUTHENTICATOR}')
        yield name
    finally:
        assert SAFE_NAME.match(name), "refusing to drop a database outside the test prefix"
        with _admin() as admin:
            admin.execute("select pg_terminate_backend(pid) from pg_stat_activity where datname=%s and pid<>pg_backend_pid()",
                          (name,))
            admin.execute(f'drop database if exists "{name}"')
            for role in MIGRATION_ROLES:
                if role not in pre_existing:
                    admin.execute(f'drop role if exists "{role}"')
            for role in reversed(created_roles):
                admin.execute(f'drop role if exists "{role}"')


def as_role(dbname: str, role: str, sub: str | None = None):
    """Connection as the non-superuser authenticator, switched to `role` with JWT claims (PostgREST-style)."""
    conn = psycopg.connect(host=HOST, port=PORT, dbname=dbname, user=AUTHENTICATOR, autocommit=True)
    conn.execute(f"set role {role}")
    claims = json.dumps({"sub": sub, "role": role} if sub else {"role": role})
    conn.execute("select set_config('request.jwt.claims', %s, false)", (claims,))
    return conn


@pytest.fixture(scope="module")
def users(db):
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    with _admin(db) as c:
        c.execute("insert into auth.users (id) values (%s), (%s)", (a, b))
    for u in (a, b):
        with as_role(db, "authenticated", u) as c:
            c.execute("insert into public.profiles (id) values (%s)", (u,))
    return a, b


def _insert_analysis(conn, user_id, verdict="CAUTION"):
    return conn.execute(
        "insert into public.analyses (user_id, mode, verdict, ruleset_version, report, saved_with_consent) "
        "values (%s, 'LIVE', %s, 'test', '{}'::jsonb, true) returning id", (user_id, verdict)).fetchone()[0]


def _insert_result(conn, analysis_id, check="PROPERTY"):
    return conn.execute(
        "insert into public.verification_results (analysis_id, check_name, status, availability, critical, summary) "
        "values (%s, %s, 'UNKNOWN', 'MISSING_USER_INPUT', true, 's') returning id", (analysis_id, check)).fetchone()[0]


def _insert_evidence(conn, analysis_id, vr_id, key="e-1"):
    conn.execute(
        "insert into public.evidence (analysis_id, verification_result_id, evidence_key, claim, stance, relevance, "
        "quality, summary, source_name) values (%s, %s, %s, 'PROPERTY_EXISTS', 'NEUTRAL', 'DIRECT', "
        "'OFFICIAL_RECORD', 's', 'src')", (analysis_id, vr_id, key))


# ---- role safety -------------------------------------------------------------------------------------

def test_client_roles_cannot_bypass_rls(db):
    with _admin(db) as c:
        rows = dict(c.execute("select rolname, (rolsuper or rolbypassrls) from pg_roles where rolname = any(%s)",
                              (["anon", "authenticated", AUTHENTICATOR],)).fetchall())
    assert rows == {"anon": False, "authenticated": False, AUTHENTICATOR: False}
    with as_role(db, "authenticated", str(uuid.uuid4())) as c:
        assert c.execute("select current_user, current_setting('is_superuser')").fetchone() == ("authenticated", "off")


def test_rls_enabled_on_every_public_table(db):
    with _admin(db) as c:
        missing = c.execute("select relname from pg_class where relnamespace='public'::regnamespace and relkind='r' "
                            "and not relrowsecurity").fetchall()
    assert missing == []


# ---- anonymous access -----------------------------------------------------------------------------------

@pytest.mark.parametrize("table", ["analyses", "verification_results", "evidence", "profiles", "user_feedback",
                                   "properties_cache", "evaluation_runs", "api_usage", "quota_counters",
                                   "quota_reservations"])
def test_anon_cannot_read_private_or_internal_tables(db, table):
    with as_role(db, "anon") as c, pytest.raises(errors.InsufficientPrivilege):
        c.execute(f"select * from public.{table}")


def test_anon_reads_public_reference_data_but_cannot_write(db):
    with as_role(db, "anon") as c:
        assert c.execute("select count(*) from public.knowledge_documents").fetchone()[0] == 1
        c.execute("select count(*) from public.rent_benchmarks")
        with pytest.raises(errors.InsufficientPrivilege):
            c.execute("insert into public.rent_benchmarks (source, geography_type, geography, rental_type, statistic, "
                      "monthly_rent_usd, period, relevance, retrieved_at) values ('x','ZIP','02115','ENTIRE_UNIT','s',"
                      "1,'p','DIRECT',now())")
        with pytest.raises(errors.InsufficientPrivilege):
            c.execute("delete from public.knowledge_documents")
        with pytest.raises(errors.InsufficientPrivilege):
            c.execute("insert into public.analyses (user_id, mode, verdict, ruleset_version, report, "
                      "saved_with_consent) values (gen_random_uuid(), 'LIVE', 'CAUTION', 't', '{}', true)")


# ---- authenticated: own vs cross-user ------------------------------------------------------------------

def test_owner_read_delete_and_cross_user_isolation(db, users):
    a, b = users
    with as_role(db, "service_role") as svc, as_role(db, "authenticated", a) as ca, \
            as_role(db, "authenticated", b) as cb:
        aid = _insert_analysis(svc, a)  # reports are written by the backend (service role)
        assert ca.execute("select count(*) from public.analyses where id=%s", (aid,)).fetchone()[0] == 1
        # B cannot see, update or delete A's analysis
        assert cb.execute("select count(*) from public.analyses where id=%s", (aid,)).fetchone()[0] == 0
        assert cb.execute("update public.analyses set research_use_consent=false where id=%s", (aid,)).rowcount == 0
        assert cb.execute("delete from public.analyses where id=%s", (aid,)).rowcount == 0
        # Only the consent column is updatable, and only by the owner
        with pytest.raises(errors.InsufficientPrivilege):
            ca.execute("update public.analyses set verdict='CHECKS_PASSED' where id=%s", (aid,))
        # B cannot read or edit A's profile
        assert cb.execute("select count(*) from public.profiles where id=%s", (a,)).fetchone()[0] == 0
        assert cb.execute("update public.profiles set display_name='x' where id=%s", (a,)).rowcount == 0
        # deletion (user right to delete saved reports)
        assert ca.execute("delete from public.analyses where id=%s", (aid,)).rowcount == 1


def test_clients_cannot_write_reports_results_or_evidence(db, users):
    """Review M5: clients must not forge verdicts, evidence or retention dates — even for their own rows."""
    a, _ = users
    with as_role(db, "service_role") as svc, as_role(db, "authenticated", a) as ca:
        aid = _insert_analysis(svc, a)
        vr = _insert_result(svc, aid)
        with pytest.raises(errors.InsufficientPrivilege):
            _insert_analysis(ca, a)
        with pytest.raises(errors.InsufficientPrivilege):
            _insert_result(ca, aid, "RENT")
        with pytest.raises(errors.InsufficientPrivilege):
            _insert_evidence(ca, aid, vr, "e-forged")
        with pytest.raises(errors.InsufficientPrivilege):
            ca.execute("update public.analyses set expires_at='9999-01-01' where id=%s", (aid,))


def test_research_consent_requires_profile_consent(db, users):
    a, _ = users
    with as_role(db, "service_role") as svc, as_role(db, "authenticated", a) as ca:
        aid = _insert_analysis(svc, a)
        with pytest.raises(errors.InsufficientPrivilege):  # RLS WITH CHECK
            ca.execute("update public.analyses set research_use_consent=true where id=%s", (aid,))
        ca.execute("update public.profiles set research_consent=true, research_consent_at=now() where id=%s", (a,))
        assert ca.execute("update public.analyses set research_use_consent=true where id=%s", (aid,)).rowcount == 1
        ca.execute("update public.profiles set research_consent=false, research_consent_at=null where id=%s", (a,))


def test_child_tables_follow_parent_ownership(db, users):
    a, b = users
    with as_role(db, "service_role") as svc, as_role(db, "authenticated", a) as ca, \
            as_role(db, "authenticated", b) as cb:
        aid = _insert_analysis(svc, a)
        vr = _insert_result(svc, aid)
        _insert_evidence(svc, aid, vr)
        assert ca.execute("select count(*) from public.evidence where analysis_id=%s", (aid,)).fetchone()[0] == 1
        assert ca.execute("select count(*) from public.verification_results where analysis_id=%s",
                          (aid,)).fetchone()[0] == 1
        # B sees nothing and cannot delete A's rows
        assert cb.execute("select count(*) from public.verification_results where analysis_id=%s", (aid,)).fetchone()[0] == 0
        assert cb.execute("select count(*) from public.evidence where analysis_id=%s", (aid,)).fetchone()[0] == 0
        with pytest.raises(errors.InsufficientPrivilege):  # Phase 2: no piecemeal deletion, even by the owner
            ca.execute("delete from public.evidence where analysis_id=%s", (aid,))
        with pytest.raises(errors.InsufficientPrivilege):
            cb.execute("delete from public.verification_results where analysis_id=%s", (aid,))
        # cascading delete by owner
        ca.execute("delete from public.analyses where id=%s", (aid,))
        assert svc.execute("select count(*) from public.evidence where analysis_id=%s", (aid,)).fetchone()[0] == 0


def test_evidence_cannot_point_to_another_analysis_result(db, users):
    a, _ = users
    with as_role(db, "service_role") as svc:
        a1, a2 = _insert_analysis(svc, a), _insert_analysis(svc, a)
        vr2 = _insert_result(svc, a2)
        with pytest.raises(errors.ForeignKeyViolation):
            _insert_evidence(svc, a1, vr2)


def test_client_privileges_match_allowlist(db):
    """Guards against Supabase's permissive default privileges leaking into this or future migrations."""
    allowed = {
        ("anon", "rent_benchmarks", "SELECT"), ("anon", "knowledge_documents", "SELECT"),
        ("anon", "knowledge_chunks", "SELECT"),
        ("authenticated", "rent_benchmarks", "SELECT"), ("authenticated", "knowledge_documents", "SELECT"),
        ("authenticated", "knowledge_chunks", "SELECT"),
        ("authenticated", "profiles", "SELECT"), ("authenticated", "profiles", "INSERT"),
        ("authenticated", "analyses", "SELECT"), ("authenticated", "analyses", "DELETE"),
        ("authenticated", "verification_results", "SELECT"),
        ("authenticated", "evidence", "SELECT"),
        ("authenticated", "user_feedback", "SELECT"), ("authenticated", "user_feedback", "INSERT"),
    }
    with _admin(db) as c:
        table_grants = set(c.execute(
            "select grantee, table_name, privilege_type from information_schema.role_table_grants "
            "where table_schema='public' and grantee in ('anon','authenticated')").fetchall())
        column_updates = set(c.execute(
            "select grantee, table_name, column_name from information_schema.column_privileges "
            "where table_schema='public' and grantee in ('anon','authenticated') and privilege_type='UPDATE'"
        ).fetchall())
    assert table_grants == allowed
    assert column_updates == {("authenticated", "profiles", "display_name"),
                              ("authenticated", "profiles", "research_consent"),
                              ("authenticated", "profiles", "research_consent_at"),
                              ("authenticated", "analyses", "research_use_consent")}


def test_authenticated_without_subject_sees_nothing(db, users):
    with as_role(db, "authenticated") as c:
        assert c.execute("select count(*) from public.analyses").fetchone()[0] == 0


def test_authenticated_cannot_touch_internal_tables_or_functions(db, users):
    with as_role(db, "authenticated", users[0]) as c:
        for stmt in ["select * from public.api_usage", "select * from public.quota_counters",
                     "select * from public.properties_cache", "select * from public.evaluation_runs",
                     "select public.reserve_quota('global:test', 1, 10)", "select public.purge_expired_analyses()",
                     "insert into public.knowledge_chunks (document_id, chunk_index, content) "
                     "select id, 99, 'x' from public.knowledge_documents limit 1"]:
            with pytest.raises(errors.InsufficientPrivilege):
                c.execute(stmt)


# ---- constraints ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("cols,vals,err", [
    ("verdict", "'SAFE'", errors.CheckViolation),
    ("expires_at", "now() + interval '400 days'", errors.CheckViolation),
    ("saved_with_consent", "false", errors.CheckViolation),
    ("mode", "'FIXTURE'", errors.CheckViolation),  # fixture without demo_scenario
])
def test_analysis_constraints(db, users, cols, vals, err):
    base = {"user_id": f"'{users[0]}'", "mode": "'LIVE'", "verdict": "'CAUTION'", "ruleset_version": "'t'",
            "report": "'{}'::jsonb", "saved_with_consent": "true"}
    base[cols] = vals
    with _admin(db) as c, pytest.raises(err):
        c.execute(f"insert into public.analyses ({','.join(base)}) values ({','.join(base.values())})")


def test_embedding_dimension_enforced(db):
    with _admin(db) as c:
        doc = c.execute("select id from public.knowledge_documents limit 1").fetchone()[0]
        with pytest.raises(errors.DataException):
            c.execute("insert into public.knowledge_chunks (document_id, chunk_index, content, embedding, embedding_model) "
                      "values (%s, 1, 'x', %s::extensions.vector, 'm')", (doc, str([0.1] * 383)))


# ---- functions: privileges, search_path, behaviour ---------------------------------------------------------

def test_function_hardening(db):
    with _admin(db) as c:
        rows = c.execute("""select p.proname, p.proconfig, p.prosecdef,
                                   has_function_privilege('anon', p.oid, 'execute'),
                                   has_function_privilege('authenticated', p.oid, 'execute'),
                                   has_function_privilege('service_role', p.oid, 'execute')
                              from pg_proc p where p.pronamespace = 'public'::regnamespace""").fetchall()
    by = {r[0]: r for r in rows}
    assert set(by) == {"reserve_quota", "settle_quota", "purge_expired_analyses", "match_knowledge_chunks",
                       "match_knowledge_chunks_v2", "search_knowledge_chunks_text", "record_quota_overage",
                       "record_quota_overage_for_reservation", "search_knowledge_chunks_any", "quota_rolling_24h"}
    for name, (_, config, secdef, anon, auth_, svc) in by.items():
        assert config == ['search_path=""'], (name, config)
        # Only the three quota functions the API calls are SECURITY DEFINER (migration 0008, review M4), so the
        # runtime role needs no direct access to the quota tables.
        # quota_rolling_24h (migration 0009) is read-only and, like the others, the runtime role has no table access.
        assert secdef is (name in {"reserve_quota", "settle_quota", "record_quota_overage_for_reservation",
                                   "quota_rolling_24h"}), name
        assert svc is True
        if name == "search_knowledge_chunks_any":  # server runtime role only (migration 0007)
            assert not anon and not auth_
        elif name.startswith(("match_knowledge_chunks", "search_knowledge")):
            assert anon and auth_
        else:
            assert not anon and not auth_, name
    with _admin(db) as c:
        public_exec = c.execute("select count(*) from pg_proc p, aclexplode(p.proacl) a where p.pronamespace="
                                "'public'::regnamespace and a.grantee = 0").fetchone()[0]
    assert public_exec == 0  # nothing executable by PUBLIC


def test_quota_reservation_concurrency_against_shared_limit(db):
    key = f"global:test_{uuid.uuid4().hex[:8]}"
    results: list[int | None] = []
    lock = threading.Lock()
    barrier = threading.Barrier(25)

    def worker():
        with as_role(db, "service_role") as c:
            barrier.wait()
            rid = c.execute("select public.reserve_quota(%s, 10, 100)", (key,)).fetchone()[0]
            with lock:
                results.append(rid)

    threads = [threading.Thread(target=worker) for _ in range(25)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    granted = [r for r in results if r is not None]
    assert len(results) == 25 and len(granted) == 10
    with as_role(db, "service_role") as c:
        assert c.execute("select used from public.quota_counters where quota_key=%s", (key,)).fetchone()[0] == 100
        c.execute("select public.settle_quota(%s, 4)", (granted[0],))  # return 6 unused units
        assert c.execute("select used from public.quota_counters where quota_key=%s", (key,)).fetchone()[0] == 94
        assert c.execute("select public.reserve_quota(%s, 6, 100)", (key,)).fetchone()[0] is not None
        assert c.execute("select public.reserve_quota(%s, 1, 100)", (key,)).fetchone()[0] is None
        with pytest.raises(errors.RaiseException):
            c.execute("select public.settle_quota(%s, 1)", (granted[0],))  # double settle


def test_retention_purge(db, users):
    with _admin(db) as c:
        c.execute("insert into public.analyses (user_id, mode, verdict, ruleset_version, report, saved_with_consent, "
                  "created_at, expires_at) values (%s, 'LIVE', 'CAUTION', 't', '{}', true, now() - interval '100 days', "
                  "now() - interval '1 day')", (users[0],))
    with as_role(db, "service_role") as c:
        assert c.execute("select public.purge_expired_analyses()").fetchone()[0] >= 1


def test_exact_vector_search_without_ann_index(db):
    with _admin(db) as c:
        doc = c.execute("select id from public.knowledge_documents limit 1").fetchone()[0]
        for i, hot in enumerate([0, 1, 2]):
            vec = [0.0] * 384
            vec[hot] = 1.0
            c.execute("insert into public.knowledge_chunks (document_id, chunk_index, content, embedding, "
                      "embedding_model) values (%s, %s, %s, %s::extensions.vector, 'test-onehot')",
                      (doc, 100 + i, f"chunk {hot}", str(vec)))
        idx = c.execute("select count(*) from pg_indexes where tablename='knowledge_chunks' and "
                        "(indexdef ilike '%hnsw%' or indexdef ilike '%ivfflat%')").fetchone()[0]
        assert idx == 0
    q = [0.0] * 384
    q[1] = 1.0
    with as_role(db, "anon") as c:
        rows = c.execute("select content, distance from public.match_knowledge_chunks(%s::extensions.vector, 2)",
                         (str(q),)).fetchall()
    assert rows[0][0] == "chunk 1" and rows[0][1] == pytest.approx(0.0)


def test_quota_day_is_utc(db):
    with as_role(db, "service_role") as c:
        key = f"global:utc_{uuid.uuid4().hex[:6]}"
        c.execute("set timezone = 'Pacific/Kiritimati'")  # UTC+14: local date differs from UTC most of the day
        c.execute("select public.reserve_quota(%s, 1, 10)", (key,))
        day, utc = c.execute("select quota_day, (now() at time zone 'utc')::date from public.quota_counters "
                             "where quota_key=%s", (key,)).fetchone()
    assert day == utc


def test_keyword_and_model_filtered_vector_search(db):
    with _admin(db) as c:
        doc = c.execute("select id from public.knowledge_documents limit 1").fetchone()[0]
        v = [0.0] * 384
        v[5] = 1.0
        c.execute("insert into public.knowledge_chunks (document_id, chunk_index, content, embedding, embedding_model,"
                  " embedding_pooling) values (%s, 300, 'Never pay with gift cards or wire transfers.', "
                  "%s::extensions.vector, 'model-a', 'mean'), (%s, 301, 'Unrelated text about parking.', "
                  "%s::extensions.vector, 'model-b', 'mean')", (doc, str(v), doc, str(v)))
    with as_role(db, "anon") as c:
        kw = c.execute("select content from public.search_knowledge_chunks_text('gift cards', 5)").fetchall()
        assert kw and "gift cards" in kw[0][0]
        rows = c.execute("select content from public.match_knowledge_chunks_v2(%s::extensions.vector, 'model-a', "
                         "'mean', 5)", (str(v),)).fetchall()
        assert [r[0] for r in rows] == ["Never pay with gift cards or wire transfers."]  # model-b never mixed in


def test_postgres_quota_adapter_against_real_functions(db):
    import asyncio

    from app.quota import PostgresQuota
    q = PostgresQuota(f"host={HOST} port={PORT} dbname={db}")
    key = f"global:adapter_{uuid.uuid4().hex[:6]}"

    async def go():
        r1 = await q.reserve(key, 6, 10)
        r2 = await q.reserve(key, 6, 10)
        await q.settle(r1, 2)
        r3 = await q.reserve(key, 6, 10)
        await q.record_overage(r3, 100)  # charged to r3's UTC day, capped at the limit -> blocks the rest of the day
        r4 = await q.reserve(key, 1, 10)
        return r1, r2, r3, r4
    r1, r2, r3, r4 = asyncio.run(go())
    assert r1 is not None and r2 is None and r3 is not None and r4 is None


def test_real_corpus_ingestion_and_postgres_keyword_retrieval(db):
    """Loads the actual kb-v1 corpus (authored note + cached Boston pages if present) into the test DB and queries
    it through Postgres full-text search. No embeddings are fabricated (keyword path only)."""
    import asyncio
    import sys

    sys.path.insert(0, str(ROOT / "backend"))
    from app.retrieval.knowledge import PgHybridRetriever, default_retriever
    from ingest_knowledge import load_database
    r = default_retriever()
    manifest = {"version": "kb-v1", "embedding": {"model": "@cf/baai/bge-small-en-v1.5"},
                "documents": [{**d, "status": "INGESTED", "retrieved_at": "2026-12-10T00:00:00+00:00",
                               "content_sha256": "0" * 64}
                              for d in r.docs.values() if any(c["source_key"] == d["source_key"] for c in r.chunks)]}
    chunks = [{**c, "sha256": c.get("sha256") or hashlib.sha256(c["text"].encode()).hexdigest()} for c in r.chunks]
    dsn = f"host={HOST} port={PORT} dbname={db}"
    load_database(manifest, chunks, dsn, embeddings=None)
    res = asyncio.run(PgHybridRetriever(dsn).search("gift cards wiring money cryptocurrency", 2))
    assert res and res[0].method == "KEYWORD_FTS" and "gift cards" in res[0].text.lower()


def test_runtime_role_is_least_privilege(db, users):
    """The API process role (subletshield_app): quota + guidance only; no user data; no RLS bypass."""
    with _admin(db) as c:
        attrs = c.execute("select rolsuper, rolbypassrls, rolcreaterole from pg_roles where rolname='subletshield_app'"
                          ).fetchone()
        c.execute(f"grant subletshield_app to {AUTHENTICATOR}")
    assert attrs == (False, False, False)
    conn = psycopg.connect(host=HOST, port=PORT, dbname=db, user=AUTHENTICATOR, autocommit=True)
    with conn:
        conn.execute("set role subletshield_app")
        rid = conn.execute("select public.reserve_quota('global:runtime_test', 1, 10)").fetchone()[0]
        assert rid is not None
        conn.execute("select public.settle_quota(%s, 1)", (rid,))
        assert conn.execute("select count(*) from public.knowledge_documents").fetchone()[0] >= 1
        conn.execute("select count(*) from public.search_knowledge_chunks_text('gift cards', 3)")
        for stmt in ["select * from public.analyses", "select * from public.evidence", "select * from public.profiles",
                     "insert into public.knowledge_documents (source_key, title, publisher, url, accessed_on) values "
                     "('x', 'x', 'x', 'x', current_date)",
                     "delete from public.quota_reservations", "select public.purge_expired_analyses()",
                     "update public.quota_counters set used = 0", "select * from public.quota_counters",
                     "select * from public.quota_reservations",
                     "insert into public.rent_benchmarks (source, geography_type, geography, rental_type, statistic, "
                     "monthly_rent_usd, period, relevance, retrieved_at) values ('x','ZIP','02115','ENTIRE_UNIT','s',1,"
                     "'p','DIRECT',now())"]:
            with pytest.raises(errors.InsufficientPrivilege):
                conn.execute(stmt)


def test_postgres_quota_adapter_accepts_float_amounts(db):
    """Real providers pass float neuron amounts (psycopg binds them as double precision). Hosted activation found
    reserve_quota(text, numeric, numeric) unresolvable for floats; the adapter must cast explicitly."""
    import asyncio

    from app.quota import PostgresQuota
    q = PostgresQuota(f"host={HOST} port={PORT} dbname={db}")
    key = f"global:float_{uuid.uuid4().hex[:6]}"

    async def go():
        r1 = await q.reserve(key, 6.946, 8000.0)
        await q.settle(r1, 3.9727234840393066)
        r2 = await q.reserve(key, 7996.5, 8000.0)  # 3.973 + 7996.5 > 8000 -> refused
        await q.record_overage(r1, 0.5)
        return r1, r2
    r1, r2 = asyncio.run(go())
    assert r1 is not None and r2 is None


def test_rolling_24h_usage_counts_only_the_last_24_hours(db):
    """Migration 0009: settled usage (or the reservation while in flight) within 24 h, per key."""
    key = f"global:roll_{uuid.uuid4().hex[:8]}"
    with _admin(db) as c:
        rid = c.execute("select public.reserve_quota(%s, 40, 1000)", (key,)).fetchone()[0]
        assert float(c.execute("select public.quota_rolling_24h(%s)", (key,)).fetchone()[0]) == 40.0  # in flight
        c.execute("select public.settle_quota(%s, 25)", (rid,))
        old = c.execute("select public.reserve_quota(%s, 30, 1000)", (key,)).fetchone()[0]
        c.execute("update public.quota_reservations set created_at = now() - interval '25 hours' where id = %s", (old,))
        assert float(c.execute("select public.quota_rolling_24h(%s)", (key,)).fetchone()[0]) == 25.0
