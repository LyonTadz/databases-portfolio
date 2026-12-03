"""Module 6b homework — what kv_compare.py is actually measuring.

`kv_compare.py` says writes lose badly and reads tie, which is the answer the
module predicts. The reason is not the one it predicts. On Python 3.13 the
backend `shelve` picks is `dbm.sqlite3`, so the "key-value store" in that
benchmark is SQLite with a dict API bolted on. Both columns are the same engine.

  1. the backend  — which store shelve opened, proved from the file itself
  2. the gap      — commit boundaries, not engines
  3. the pickle   — what the dict API costs on top
  4. the question — the cross-session query, both ways, timed
  5. the disk     — bytes for the same 20,000 sessions

Run with:  uv run python module-06b/kv_deeper.py

The module warns that shelve's backend differs between platforms and asks for
orders of magnitude rather than decimals. This is that warning coming true, so
the backend is reported alongside every number.
"""
import dbm
import pickle
import shelve
import sqlite3
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
N = 20_000
STEM = HERE / "sessions_deep"
SQL_DB = HERE / "sessions_deep.db"


def rule(title):
    print(f"\n{'=' * 72}\n{title}\n{'=' * 72}")


def value(i):
    return f"user-{i % 100}:filter=city:{i % 4}"


def wipe():
    for p in HERE.glob("sessions_deep*"):
        p.unlink(missing_ok=True)


# ------------------------------------------------------------- 1. the backend
def step_backend():
    rule("1. Which store did shelve actually open?")

    importable = []
    for mod in ("dbm.sqlite3", "dbm.gnu", "dbm.ndbm", "dbm.dumb"):
        try:
            __import__(mod)
            importable.append(mod)
        except ImportError:
            pass
    print(f"  python                {sys.version.split()[0]}")
    print(f"  dbm backends present  {', '.join(importable)}")

    wipe()
    with shelve.open(str(STEM)) as db:
        db["session-0"] = value(0)
    chosen = dbm.whichdb(str(STEM))
    print(f"  shelve chose          {chosen}")

    path = next(p for p in HERE.glob("sessions_deep*") if p.suffix != ".db")
    header = path.read_bytes()[:16]
    print(f"\n  file                  {path.name}")
    print(f"  first 16 bytes        {header!r}")

    if header.startswith(b"SQLite format 3"):
        con = sqlite3.connect(path)
        schema = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table'").fetchone()[0]
        stored = con.execute("SELECT key, value FROM Dict LIMIT 1").fetchone()
        con.close()
        print(f"  schema                {' '.join(schema.split())}")
        print(f"  stored key            {stored[0]!r}")
        print(f"  stored value          {stored[1]!r}")
        print(f"  unpickled             {pickle.loads(stored[1])!r}")
        print("\n  The key-value store is a SQLite database with two BLOB columns and\n"
              "  a UNIQUE index, holding pickled Python objects. Every number below\n"
              "  compares SQLite to SQLite; the engine is not the variable.")
    else:
        print("\n  Not a SQLite file — this run used a real dbm. The comparison below\n"
              "  is then between two engines, and the committed output in this\n"
              "  folder (dbm.sqlite3) is not the right baseline for it.")
    wipe()
    return chosen


# ----------------------------------------------------------------- 2. the gap
def step_gap():
    rule("2. Where the write gap comes from")

    def shelve_default():
        wipe()
        with shelve.open(str(STEM)) as db:
            t0 = time.perf_counter()
            for i in range(N):
                db[f"session-{i}"] = value(i)
            return time.perf_counter() - t0

    def sqlite_per_row_commit(journal="delete"):
        wipe()
        con = sqlite3.connect(SQL_DB)
        con.execute(f"PRAGMA journal_mode = {journal}")
        con.execute("CREATE TABLE session(k TEXT PRIMARY KEY, v TEXT)")
        con.commit()
        t0 = time.perf_counter()
        for i in range(N):
            con.execute("INSERT OR REPLACE INTO session(k, v) VALUES (?, ?)",
                        (f"session-{i}", value(i)))
            con.commit()
        elapsed = time.perf_counter() - t0
        con.close()
        return elapsed

    def sqlite_one_transaction():
        wipe()
        con = sqlite3.connect(SQL_DB)
        con.execute("CREATE TABLE session(k TEXT PRIMARY KEY, v TEXT)")
        con.commit()
        t0 = time.perf_counter()
        con.executemany("INSERT OR REPLACE INTO session(k, v) VALUES (?, ?)",
                        ((f"session-{i}", value(i)) for i in range(N)))
        con.commit()
        elapsed = time.perf_counter() - t0
        con.close()
        return elapsed

    cases = [
        ("shelve (wal, per key)", shelve_default),
        ("sqlite, per row, delete", lambda: sqlite_per_row_commit("delete")),
        ("sqlite, per row, wal", lambda: sqlite_per_row_commit("wal")),
        ("sqlite, one transaction", sqlite_one_transaction),
    ]
    out, spread = {}, {}
    runs = 3
    print(f"  {N:,} writes, median of {runs} runs, interleaved\n")
    samples = {label: [] for label, _ in cases}
    for _ in range(runs):                 # interleaved, so drift hits every arm
        for label, fn in cases:
            samples[label].append(fn())
    for label, _ in cases:
        xs = samples[label]
        out[label] = statistics.median(xs)
        spread[label] = (min(xs), max(xs))
        print(f"  {label:<26}{out[label]:8.3f} s   "
              f"{N / out[label]:>10,.0f} writes/s   "
              f"[{min(xs):.3f}–{max(xs):.3f}]")

    a = out["shelve (wal, per key)"]
    d = out["sqlite, per row, delete"]
    w = out["sqlite, per row, wal"]
    c = out["sqlite, one transaction"]
    print(f"\n  shelve vs sqlite-one-transaction      {a / c:7.0f}x")
    print(f"  per-row delete vs per-row wal        {d / w:7.1f}x")
    print(f"  shelve vs per-row wal, same journal  {a / w:7.2f}x")
    print(f"  per-row wal vs one transaction       {w / c:7.0f}x")
    print(f"\n  Two variables, and neither is the engine. `dbm.sqlite3` sets\n"
          f"  PRAGMA journal_mode = wal, which is why the naive per-row SQLite row\n"
          f"  above is the slowest line on the board — rollback-journal mode pays\n"
          f"  for a journal file per commit. Matched on journal mode, shelve and\n"
          f"  SQLite land on the same number ({a / w:.2f}x), because they are the\n"
          f"  same code. What is left is the commit boundary: `shelve` has no\n"
          f"  transaction API, so a dict assignment is a commit, and 20,000 of them\n"
          f"  cannot be batched. That is the {a / c:.0f}x headline, and it is an API\n"
          f"  limit, not a storage one.")
    wipe()
    return out


# -------------------------------------------------------------- 3. the pickle
def step_pickle():
    rule("3. What the dict API adds on top")

    vals = [value(i) for i in range(N)]

    t0 = time.perf_counter()
    blobs = [pickle.dumps(v, protocol=pickle.HIGHEST_PROTOCOL) for v in vals]
    t_dump = time.perf_counter() - t0
    t0 = time.perf_counter()
    for b in blobs:
        pickle.loads(b)
    t_load = time.perf_counter() - t0

    raw = sum(len(v.encode()) for v in vals)
    pickled = sum(len(b) for b in blobs)

    print(f"  pickling {N:,} values      {t_dump * 1000:8.1f} ms")
    print(f"  unpickling {N:,} values    {t_load * 1000:8.1f} ms")
    print(f"  as text                   {raw:>10,} B")
    print(f"  as pickle                 {pickled:>10,} B  "
          f"({pickled / raw:.2f}x)")
    print("\n  Tens of milliseconds against the seconds in step 2, so serialisation\n"
          "  is not the story either. What it does buy is the reason to prefer the\n"
          "  dict: `db[k] = anything_picklable`, no schema, no column types. And\n"
          "  what it costs is that the value is opaque to the database — which is\n"
          "  step 4.")
    return t_dump, t_load, raw, pickled


# ------------------------------------------------------------ 4. the question
def step_question():
    rule("4. \"How many users filtered by city?\" — the thing shelve cannot do")

    wipe()
    with shelve.open(str(STEM)) as db:
        for i in range(N):
            db[f"session-{i}"] = value(i)

    con = sqlite3.connect(SQL_DB)
    con.execute("CREATE TABLE session(k TEXT PRIMARY KEY, v TEXT)")
    con.executemany("INSERT INTO session(k, v) VALUES (?, ?)",
                    ((f"session-{i}", value(i)) for i in range(N)))
    con.commit()

    sql = """
        SELECT substr(v, instr(v, 'city:') + 5) AS city, COUNT(*) AS n
        FROM session GROUP BY city ORDER BY city
    """

    def by_sql():
        return con.execute(sql).fetchall()

    def by_shelve():
        counts = {}
        with shelve.open(str(STEM), flag="r") as db:
            for k in db.keys():
                city = db[k].rsplit("city:", 1)[1]
                counts[city] = counts.get(city, 0) + 1
        return sorted(counts.items())

    sql_rows, shelve_rows = by_sql(), by_shelve()
    assert sql_rows == shelve_rows, (sql_rows, shelve_rows)

    def median_s(fn, runs=5):
        fn()
        ts = []
        for _ in range(runs):
            t0 = time.perf_counter()
            fn()
            ts.append(time.perf_counter() - t0)
        return statistics.median(ts)

    t_sql, t_shelve = median_s(by_sql), median_s(by_shelve)

    print(f"  both agree: {sql_rows}\n")
    print(f"  one SQL statement         {t_sql * 1000:8.1f} ms")
    print(f"  every key, in Python      {t_shelve * 1000:8.1f} ms   "
          f"({t_shelve / t_sql:.0f}x)")

    # And the same question once an index exists for it.
    con.execute("CREATE INDEX ix_session_city ON session("
                "substr(v, instr(v, 'city:') + 5))")
    con.commit()
    t_idx = median_s(lambda: con.execute(
        "SELECT COUNT(*) FROM session "
        "WHERE substr(v, instr(v, 'city:') + 5) = '2'").fetchone())
    t_one = median_s(lambda: con.execute(
        "SELECT v FROM session WHERE k = 'session-7'").fetchone())
    print(f"  one city, with an index   {t_idx * 1000:8.3f} ms")
    print(f"  one session by key        {t_one * 1000:8.3f} ms")

    con.close()
    wipe()

    print("\n  `shelve` can answer it, but only by reading all 20,000 values and\n"
          "  doing the work in Python — there is no WHERE, no GROUP BY, no index to\n"
          "  build, and no way to ask the question without touching every record.\n"
          "  The key lookup both stores do equally well; it is the second question,\n"
          "  the one nobody designed for, that the relational engine answers for\n"
          "  free.")
    return t_sql, t_shelve, t_idx, t_one, sql_rows


# ------------------------------------------------------------------ 5. on disk
def step_disk():
    rule("5. Bytes for the same 20,000 sessions")

    wipe()
    with shelve.open(str(STEM)) as db:
        for i in range(N):
            db[f"session-{i}"] = value(i)
    files = sorted(p for p in HERE.glob("sessions_deep*") if p.suffix != ".db")
    shelve_bytes = sum(p.stat().st_size for p in files)

    con = sqlite3.connect(SQL_DB)
    con.execute("CREATE TABLE session(k TEXT PRIMARY KEY, v TEXT)")
    con.executemany("INSERT INTO session(k, v) VALUES (?, ?)",
                    ((f"session-{i}", value(i)) for i in range(N)))
    con.commit()
    con.close()
    sqlite_bytes = SQL_DB.stat().st_size

    for p in files:
        print(f"  {p.name:<28}{p.stat().st_size:>10,} B")
    print(f"  {'(shelve total)':<28}{shelve_bytes:>10,} B")
    print(f"  {SQL_DB.name:<28}{sqlite_bytes:>10,} B")
    print(f"\n  {shelve_bytes / sqlite_bytes:.2f}x — and `shelve` wrote "
          f"{len(files)} file(s), which is the\n"
          f"  .gitignore warning in the module: `*.db` does not catch them.")
    wipe()
    return shelve_bytes, sqlite_bytes, [p.name for p in files]


def main():
    print(__doc__.split("Run with:")[0].rstrip())
    backend = step_backend()
    step_gap()
    step_pickle()
    step_question()
    step_disk()

    rule("The answer for the decision record")
    print(f"  backend measured: {backend}")
    print("""
  Ship SQLite for dashboard sessions. The key lookup is a tie, the write
  path is faster by two orders of magnitude at the same durability, and
  the second question — "how many users filtered by city?" — is a
  statement rather than a loop. The case for a key-value store here was
  never speed; it was that a dict is simpler than a schema. With the
  session table already next to `machine` and `device`, one engine fewer
  is the simpler system.""")


if __name__ == "__main__":
    main()
