# ruff: noqa: E501 - the embedded driver script keeps long lines
"""Ladder steps (d) cache, (e) pre-generated blobs, (f) async jobs, measured on a sandbox.

One offline stack per run: the MariaDB sandbox (synthetic data, legacy SQL objects), Redis
(`redis:7-alpine`, unix socket only, no persistence) and a driver container
(lma-python-opt:3.12: pymysql, redis-py, cryptography) that imports the SAME generated
module the migrated app gets (lma/optimize/runtime/report_cache.py). All timings are taken
inside the driver. Keys are random per run and never leave the container."""

from __future__ import annotations

import json
import shutil
import statistics
import time
from pathlib import Path
from typing import Any

from lma.ingest.manifest import Manifest
from lma.modeb.stack import LIMITS, SOCKET_DIR, StackError, docker
from lma.optimize.sandbox import OptSandbox, Scale

SERVE_IMAGE = "lma-python-opt:3.12"
REDIS_IMAGE = "redis:7-alpine"
RUNTIME = Path(__file__).parent / "runtime" / "report_cache.py"

SERVE_PY = r'''
"""lma serving driver: cache (d), pre-generated blobs (e), async jobs (f), clock drift,
scope isolation, encryption and event-based invalidation. Prints one JSON line."""
import json, os, sys, threading, time
from pathlib import Path
sys.path.insert(0, "/lma/runtime")
import pymysql, redis
from report_cache import (BlobStore, ReportCache, ReportJobs, Scope, Sealer, SealError,
                          canonical, drain_outbox, outbox_ddl, run_pinned)

p = json.load(open(sys.argv[1]))
def conn():
    return pymysql.connect(unix_socket="/run/mysqld/mysqld.sock", user="root",
                           database=p["database"], autocommit=True, charset="utf8mb4")
db = conn()
r = redis.Redis(unix_socket_path="/run/redis/redis.sock")
r.flushall()
key, secret = os.urandom(32), os.urandom(32)
sealer = Sealer(key)
as_of, runs, hits_n = p["as_of"], p["runs"], p["hit_runs"]
A = Scope("tenant-a", "finance", "alice")
OTHERS = {"other tenant": Scope("tenant-b", "finance", "alice"),
          "other role": Scope("tenant-a", "auditor", "alice"),
          "other user": Scope("tenant-a", "finance", "bob")}
reqs = p["requests"]
sql_of = {(q["report"], json.dumps(q["params"], sort_keys=True)): q["sql"] for q in reqs}

def timed(f):
    t0 = time.perf_counter(); x = f(); return x, round((time.perf_counter() - t0) * 1000, 3)

def live(q, at=None):
    return run_pinned(db, q["sql"], None, as_of if at is None else at)

out = {"as_of": as_of, "requests": {}, "checks": [], "drift": {}}
def check(step, name, ok, detail=""):
    out["checks"].append({"step": step, "check": name, "ok": bool(ok), "detail": str(detail)[:300]})

cache = ReportCache(r, sealer, secret, p.get("cache_reads") or p["reads"], ttl_s=p["ttl_s"], vary_by=p["vary_by"])
store = BlobStore(Path("/lma/blobs"), sealer, secret, vary_by=p["vary_by"])
tokens = {}
for q in reqs:
    base = live(q)
    rec = {"live_ms": [], "stable": True}
    for _ in range(runs):
        x, ms = timed(lambda: live(q)); rec["live_ms"].append(ms); rec["stable"] &= x == base
    tokens[q["id"]] = [str(v) for row in base["rows"] for v in row if isinstance(v, str) and len(str(v)) >= 4]
    # (d) cache: misses (generation bumped before each), then hits
    miss, hit, same = [], [], True
    for _ in range(runs):
        cache.on_write(p["reads"][q["report"]][0])
        (val, was), ms = timed(lambda: cache.get_or_compute(q["report"], q["params"], A, as_of, lambda: live(q)))
        miss.append(ms); same &= (not was) and val == base
    for _ in range(hits_n):
        (val, was), ms = timed(lambda: cache.get_or_compute(q["report"], q["params"], A, as_of, lambda: live(q)))
        hit.append(ms); same &= was and val == base
    rec["cache"] = {"miss_ms": miss, "hit_ms": hit, "identical": same}
    # (e) pre-generate at as_of, then serve
    (path, gen_ms) = timed(lambda: store.put(q["report"], q["params"], A, as_of, live(q)))
    serve, same_e = [], True
    for _ in range(hits_n):
        val, ms = timed(lambda: store.get(q["report"], q["params"], A, as_of)); serve.append(ms); same_e &= val == base
    blob = Path(path).read_bytes()
    rec["pre_generate"] = {"generate_ms": gen_ms, "serve_ms": serve, "identical": same_e,
                           "blob_bytes": len(blob), "blob_name": Path(path).name[:16] + "..."}
    # time drift: same request, clock moved, no data change
    out["drift"][q["id"]] = {"plus_1_day": live(q, as_of + 86400) != base,
                             "plus_31_days": live(q, as_of + 31 * 86400) != base}
    rec["rows"] = len(base["rows"])
    out["requests"][q["id"]] = rec

# ---- isolation (d): A's entry is never served to another tenant / role / user
q0 = reqs[0]
cache.get_or_compute(q0["report"], q0["params"], A, as_of, lambda: live(q0))
for label, S in OTHERS.items():
    called = []
    val, was = cache.get_or_compute(q0["report"], q0["params"], S, as_of,
                                    lambda: called.append(1) or {"columns": ["sentinel"], "rows": []})
    check("cache", f"{label} misses A's entry", (not was) and called and val["columns"] == ["sentinel"])
gen = cache.generation(q0["report"])
ka = cache.key(q0["report"], q0["params"], A, as_of, gen)
kb = cache.key(q0["report"], q0["params"], OTHERS["other tenant"], as_of, gen)
check("cache", "scopes never share a key", ka != kb)
r.set(kb, r.get(ka))  # forge: A's sealed value under B's key
rej = cache.stats["rejected"]
val, was = cache.get_or_compute(q0["report"], q0["params"], OTHERS["other tenant"], as_of,
                                lambda: {"columns": ["sentinel"], "rows": []})
check("cache", "A's value copied under B's key fails authentication, is not served",
      (not was) and val["columns"] == ["sentinel"] and cache.stats["rejected"] == rej + 1)
try:
    Scope("", "finance", "alice"); check("cache", "a request without a tenant is refused", False)
except ValueError:
    check("cache", "a request without a tenant is refused", True)
names = [k.decode() for k in r.keys("*")]
leak = [n for n in names if any(s in n for s in ("tenant", "alice", "finance", q0["report"]))]
check("cache", "no tenant, user, role or report name in any Redis key", not leak, leak[:3])
raw = r.get(ka)
check("cache", "cached values are encrypted (no result text in the stored bytes)",
      raw is not None and not any(t.encode() in raw for t in tokens[q0["id"]]))
try:
    Sealer(os.urandom(32)).open(raw, canonical(q0["report"], q0["params"], A, as_of))
    check("cache", "another key cannot decrypt a cached value", False)
except SealError:
    check("cache", "another key cannot decrypt a cached value", True)

# ---- encryption (e)
pa = store.path(q0["report"], q0["params"], A, as_of)
blob = pa.read_bytes()
check("pre_generate", "blob bytes contain no result text",
      not any(t.encode() in blob for t in tokens[q0["id"]]) and tokens[q0["id"]], len(tokens[q0["id"]]))
check("pre_generate", "blob names are opaque (no report, params or tenant)",
      all(s not in pa.name for s in ("tenant", q0["report"], "alice")))
try:
    BlobStore(Path("/lma/blobs"), Sealer(os.urandom(32)), secret).get(q0["report"], q0["params"], A, as_of)
    check("pre_generate", "another key cannot decrypt a blob", False)
except SealError:
    check("pre_generate", "another key cannot decrypt a blob", True)
pb = store.path(q0["report"], q0["params"], OTHERS["other tenant"], as_of)
pb.write_bytes(blob)
try:
    store.get(q0["report"], q0["params"], OTHERS["other tenant"], as_of)
    check("pre_generate", "A's blob copied to B's name fails authentication", False)
except SealError:
    check("pre_generate", "A's blob copied to B's name fails authentication", True)
pb.unlink()
t = bytearray(blob); t[len(t) // 2] ^= 1; pa.write_bytes(bytes(t))
try:
    store.get(q0["report"], q0["params"], A, as_of)
    check("pre_generate", "a tampered blob is refused", False)
except SealError:
    check("pre_generate", "a tampered blob is refused", True)
pa.write_bytes(blob)
check("pre_generate", "a later as-of bucket does not find this blob",
      store.get(q0["report"], q0["params"], A, as_of + p["ttl_s"]) is None)

# ---- (f) async jobs: worker thread with its own connection
jobs = ReportJobs(r, sealer)
stop = threading.Event()
def worker():
    wdb = conn()
    def run(rep, params, at):
        return run_pinned(wdb, sql_of[(rep, json.dumps(params, sort_keys=True))], None, at)
    while not stop.is_set():
        if jobs.work_once(run) is None:
            time.sleep(0.002)
th = threading.Thread(target=worker, daemon=True); th.start()
for q in reqs:
    base = live(q)
    sub, total, same = [], [], True
    for _ in range(runs):
        t0 = time.perf_counter()
        jid, ms = timed(lambda: jobs.submit(q["report"], q["params"], A, as_of))
        sub.append(ms)
        while True:
            st = jobs.status(jid, A)
            if st["status"] in ("done", "failed"):
                break
            time.sleep(0.002)
        total.append(round((time.perf_counter() - t0) * 1000, 3))
        same &= st.get("result") == base
    out["requests"][q["id"]]["async_job"] = {"submit_ms": sub, "result_ms": total, "identical": same}
jid = jobs.submit(q0["report"], q0["params"], A, as_of)
time.sleep(0.05)
check("async_job", "another tenant cannot see the job", jobs.status(jid, OTHERS["other tenant"]) == {"status": "unknown"})
stop.set(); th.join(timeout=10)

# ---- (d) event-based invalidation through the outbox (mutates data: last)
for stmt in outbox_ddl(sorted({t for ts in p["reads"].values() for t in ts})):
    with db.cursor() as c:
        c.execute(stmt)
entries = [(q["report"], q["params"], s) for q in reqs for s in (A, OTHERS["other tenant"])]
for rep in p["reads"]:
    if rep not in {q["report"] for q in reqs}:
        entries.append((rep, {}, A))
def fill():
    for rep, params, s in entries:
        q = next((q for q in reqs if q["report"] == rep and q["params"] == params), None)
        cache.get_or_compute(rep, params, s, as_of, (lambda q=q: live(q)) if q else (lambda: {"columns": ["x"], "rows": [[1]]}))
def present():
    return {f"{rep}|{json.dumps(params, sort_keys=True)}|{s.tenant}": r.exists(cache.key(rep, params, s, as_of, cache.generation(rep))) == 1
            for rep, params, s in entries}
inval = []
for w in p["writes"]:
    fill()
    before = present()
    pre = {q["id"]: live(q) for q in reqs}
    with db.cursor() as c:
        c.execute(f"SET timestamp = {as_of}")
        c.execute(w["sql"])
        c.execute("SET timestamp = DEFAULT")
    done = drain_outbox(db, cache)
    after = present()
    hit_reports = sorted({rep for t in done for rep in done[t]})
    expected = sorted({rep for rep, ts in p["reads"].items() if w["table"] in ts})
    gone = sorted(k for k in before if before[k] and not after[k])
    kept = sorted(k for k in before if before[k] and after[k])
    wrong = [k for k in gone if k.split("|")[0] not in expected] + [k for k in kept if k.split("|")[0] in expected]
    fresh_ok, changed = True, []
    for q in reqs:
        val, was = cache.get_or_compute(q["report"], q["params"], A, as_of, lambda: live(q))
        now_live = live(q)
        fresh_ok &= val == now_live
        if now_live != pre[q["id"]]:
            changed.append(q["id"])
    inval.append({"write": w["what"], "table": w["table"], "outbox": done,
                  "invalidated_reports": hit_reports, "expected_reports": expected,
                  "entries_dropped": len(gone), "entries_kept": len(kept), "wrong": wrong,
                  "results_changed": changed, "served_after_write_identical_to_live": fresh_ok})
    check("cache", f"write to {w['table']}: exactly the reports reading it are invalidated",
          hit_reports == expected and not wrong, {"invalidated": hit_reports, "expected": expected})
    check("cache", f"write to {w['table']}: served result equals live after the write", fresh_ok)
out["invalidation"] = inval
out["cache_stats"] = cache.stats
print(json.dumps(out))
'''


def _start_redis(sb: OptSandbox) -> str:
    st = sb.stack
    vol = f"lma-mb-redis-{st.run_id}"
    docker(["volume", "create", vol])
    st.volumes.append(vol)
    name = st._name("redis")
    docker(
        [
            "run",
            "-d",
            "--name",
            name,
            "--network",
            "none",
            *LIMITS,
            "-v",
            f"{vol}:/data",
            REDIS_IMAGE,
            "redis-server",
            "--port",
            "0",
            "--unixsocket",
            "/data/redis.sock",
            "--unixsocketperm",
            "777",
            "--save",
            "",
            "--appendonly",
            "no",
        ],
    )
    st.containers.append(name)
    for _ in range(60):
        ok = docker(["exec", name, "redis-cli", "-s", "/data/redis.sock", "ping"], check=False)
        if ok.strip() == "PONG":
            return vol
        time.sleep(0.5)
    raise StackError(f"redis {name} did not start")


def evaluate_serving(
    m: Manifest,
    requests: list[dict[str, Any]],
    reads: dict[str, list[str]],
    writes: list[dict[str, Any]],
    *,
    as_of: int,
    ttl_s: int,
    vary_by: list[str],
    database: str,
    work: Path,
    scale: Scale,
    runs: int = 3,
    hit_runs: int = 50,
    cache_reads: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Run the serving driver once on a fresh sandbox; return its raw measurements.
    `reads` (from the graph) decides what each write must invalidate; the cache is built
    from `cache_reads` when given (a wrong map = the negative control), else from `reads`."""
    with OptSandbox(m, database, work, scale) as sb:
        vol = _start_redis(sb)
        w = sb.h.work
        (w / "runtime").mkdir(exist_ok=True)
        shutil.copy(RUNTIME, w / "runtime" / "report_cache.py")
        (w / "serve.py").write_text(SERVE_PY)
        (w / "blobs").mkdir(exist_ok=True)
        (w / "serve.json").write_text(
            json.dumps(
                {
                    "database": database,
                    "as_of": as_of,
                    "runs": runs,
                    "hit_runs": hit_runs,
                    "ttl_s": ttl_s,
                    "vary_by": vary_by,
                    "requests": requests,
                    "reads": reads,
                    "cache_reads": cache_reads,
                    "writes": writes,
                }
            )
        )
        out = docker(
            [
                "run",
                "--rm",
                "--network",
                "none",
                *LIMITS,
                "-v",
                f"{w.resolve()}:/lma",
                "-v",
                f"{sb.stack.sock_volume}:{SOCKET_DIR}",
                "-v",
                f"{vol}:/run/redis",
                SERVE_IMAGE,
                "python",
                "/lma/serve.py",
                "/lma/serve.json",
            ],
            timeout=1800,
        )
        shutil.rmtree(w / "blobs", ignore_errors=True)  # sealed with a key that is gone
    data: dict[str, Any] = json.loads(out.strip().splitlines()[-1])
    return data


def _med(xs: list[float]) -> float:
    return round(statistics.median(xs), 3) if xs else 0.0


def serving_verdicts(raw: dict[str, Any], min_speedup: float = 1.2) -> list[dict[str, Any]]:
    """Raw driver output -> one verdict per step, same bar as (a)/(b): identical results
    (at the pinned as-of) and a measured before/after; plus the step's safety checks."""
    reqs = raw["requests"]
    checks = raw.get("checks", [])
    out = []
    for step, after_key, label in (
        ("cache", "hit_ms", "cache hit"),
        ("pre_generate", "serve_ms", "blob served"),
        ("async_job", "submit_ms", "request answered (job id)"),
    ):
        why, parity, timings = [], {}, {}
        for pid, r in reqs.items():
            d = r.get(step, {})
            parity[pid] = bool(d.get("identical")) and bool(r.get("stable"))
            if not d.get("identical"):
                why.append(f"{pid}: {step} result differs from the legacy SQL at as_of")
            timings[pid] = {
                "legacy_median": _med(r["live_ms"]),
                "candidate_median": _med(d.get(after_key, [])),
            }
            if step == "cache":
                timings[pid]["miss_median"] = _med(d.get("miss_ms", []))
            if step == "pre_generate":
                timings[pid]["generate_ms"] = d.get("generate_ms")
            if step == "async_job":
                timings[pid]["result_median"] = _med(d.get("result_ms", []))
        bad = [c for c in checks if c["step"] == step and not c["ok"]]
        why += [f"check failed: {c['check']} {c['detail']}" for c in bad]
        tb = sum(t["legacy_median"] for t in timings.values())
        ta = sum(t["candidate_median"] for t in timings.values())
        speedup = round(tb / ta, 1) if ta > 0 else None
        if step != "async_job" and (speedup is None or speedup < min_speedup):
            why.append(f"not faster enough: {speedup}x")
        timings["total"] = {"legacy_median_ms": round(tb, 1), "candidate_median_ms": round(ta, 3)}
        out.append(
            {
                "candidate": step,
                "step": step,
                "measure": label,
                "status": "accepted" if not why and all(parity.values()) else "rejected",
                "why": why,
                "parity": parity,
                "timings": timings,
                "speedup": speedup,
                "checks": [c for c in checks if c["step"] == step],
            }
        )
    return out
