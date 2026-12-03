# module-06a/boundary.py — run with:  uv run python module-06a/boundary.py
"""1,000 single-row writes and lookups: the workload DuckDB is not built for."""
import sqlite3
import time

import duckdb

N = 1_000


def run_sqlite():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE s(id INTEGER PRIMARY KEY, k TEXT, v REAL)")
    t0 = time.perf_counter()
    for i in range(N):
        con.execute("INSERT INTO s VALUES (?, ?, ?)", (i, f"k{i}", i * 1.5))
    con.commit()
    insert = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    for i in range(N):
        con.execute("SELECT v FROM s WHERE id = ?", (i,)).fetchone()
    lookup = (time.perf_counter() - t0) * 1000
    return insert, lookup


def run_duckdb():
    con = duckdb.connect()
    con.execute("CREATE TABLE s(id INTEGER PRIMARY KEY, k TEXT, v DOUBLE)")
    t0 = time.perf_counter()
    for i in range(N):
        con.execute("INSERT INTO s VALUES (?, ?, ?)", (i, f"k{i}", i * 1.5))
    insert = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    for i in range(N):
        con.execute("SELECT v FROM s WHERE id = ?", (i,)).fetchone()
    lookup = (time.perf_counter() - t0) * 1000
    return insert, lookup


si, sl = run_sqlite()
di, dl = run_duckdb()
print(f"inserts sqlite {si:8.1f} ms | duckdb {di:8.1f} ms")
print(f"lookups sqlite {sl:8.1f} ms | duckdb {dl:8.1f} ms")

# ---------------------------------------------------------------------------
# The module's suggested follow-up: batch the writes with executemany.
# Required for the evidence checklist ("including the executemany variant").
# ---------------------------------------------------------------------------
rows = [(i, f"k{i}", i * 1.5) for i in range(N)]


def many_sqlite():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE s(id INTEGER PRIMARY KEY, k TEXT, v REAL)")
    t0 = time.perf_counter()
    con.executemany("INSERT INTO s VALUES (?, ?, ?)", rows)
    con.commit()
    return (time.perf_counter() - t0) * 1000


def many_duckdb():
    con = duckdb.connect()
    con.execute("CREATE TABLE s(id INTEGER PRIMARY KEY, k TEXT, v DOUBLE)")
    t0 = time.perf_counter()
    con.executemany("INSERT INTO s VALUES (?, ?, ?)", rows)
    return (time.perf_counter() - t0) * 1000


ms, md = many_sqlite(), many_duckdb()
print(f"\nexecutemany inserts:")
print(f"        sqlite {ms:8.1f} ms | duckdb {md:8.1f} ms")
print(f"  speedup vs one-at-a-time:  sqlite {si/ms:5.1f}x | duckdb {di/md:5.1f}x")
print(f"  duckdb still slower than sqlite by: {md/ms:,.0f}x")
