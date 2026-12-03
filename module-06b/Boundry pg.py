"""Module 6b, Task 1 — the boundary: same SQL, same data, different machine.

What changes when the database stops being a file next to the code and becomes
a process on another host? Five things are measured here, in this order:

  1. the dialect   — the DML ports, the DDL does not
  2. two writers   — PostgreSQL makes the second one wait; SQLite refuses it
  3. lost update   — the server serializes writes, it does not fix my logic
  4. isolation     — SERIALIZABLE does catch it, and what that costs
  5. latency       — the per-statement price of a network round trip

Run with:  uv run python module-06b/boundary_pg.py

Connection: override with PGHOST / PGPORT / PGDATABASE / PGUSER / PGPASSWORD.
Against the class server use the credential sheet from the LMS (host and port
from the sheet, database/user podNN, SSL mode disable). The defaults below are
a local PostgreSQL, which is what produced the committed output.
"""
import os
import sqlite3
import statistics
import threading
import time
from pathlib import Path

import psycopg2
import psycopg2.extensions

HERE = Path(__file__).parent

CONN = dict(
    host=os.environ.get("PGHOST", "127.0.0.1"),
    port=int(os.environ.get("PGPORT", 5432)),
    dbname=os.environ.get("PGDATABASE", "pod01"),
    user=os.environ.get("PGUSER", "pod01"),
    password=os.environ.get("PGPASSWORD", "pod01pw"),
)


def connect():
    return psycopg2.connect(connect_timeout=5, **CONN)


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def reset(con, value=0):
    """Put the pre-created row back to a known value. Never re-runs CREATE TABLE."""
    with con.cursor() as cur:
        cur.execute(
            "UPDATE machine SET parts_produced = %s WHERE machine_id = 1", (value,)
        )
    con.commit()


# ---------------------------------------------------------------- 1. dialect
def step_dialect(con):
    rule("1. Connect, inspect, and find out what does not port")

    with con.cursor() as cur:
        cur.execute("SELECT current_database(), current_user, version()")
        db, user, version = cur.fetchone()
        print(f"database : {db}\nuser     : {user}\nserver   : {version.split(' on ')[0]}")

        # The pre-created table. Read it, do not create it.
        cur.execute("""
            SELECT column_name, data_type, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_name = 'machine' ORDER BY ordinal_position
        """)
        print("\nmachine (pre-created by the instructor):")
        for name, dtype, nullable, default in cur.fetchall():
            print(f"  {name:<16}{dtype:<10}null={nullable:<4}default={default}")

        cur.execute("SELECT * FROM machine ORDER BY machine_id")
        print(f"\nSELECT * FROM machine  ->  {cur.fetchall()}")

    # An explicit machine_id is required: INTEGER PRIMARY KEY is not a sequence.
    with con.cursor() as cur:
        cur.execute("DELETE FROM machine WHERE machine_id = 2")
        con.commit()
        cur.execute("INSERT INTO machine VALUES (2, 'bielefeld', 0)")
        con.commit()
        print("INSERT with an explicit machine_id       -> ok")

    try:
        with con.cursor() as cur:
            cur.execute("INSERT INTO machine(site, parts_produced) VALUES ('x', 0)")
        con.commit()
        print("INSERT without machine_id                -> ok (unexpected)")
    except psycopg2.Error as e:
        con.rollback()
        print(f"INSERT without machine_id                -> {e.pgcode} "
              f"{str(e).splitlines()[0]}")

    # The DDL that worked in every previous module.
    for label, ddl in [
        ("STRICT (Module 4 DDL)", "CREATE TABLE t_strict(a INTEGER) STRICT"),
        ("PRAGMA", "PRAGMA foreign_keys = ON"),
        ("AUTOINCREMENT", "CREATE TABLE t_ai(a INTEGER PRIMARY KEY AUTOINCREMENT)"),
    ]:
        try:
            with con.cursor() as cur:
                cur.execute(ddl)
            con.rollback()
            print(f"{label:<41}-> accepted (unexpected)")
        except psycopg2.Error as e:
            con.rollback()
            print(f"{label:<41}-> {str(e).splitlines()[0]}")

    with con.cursor() as cur:
        cur.execute("DELETE FROM machine WHERE machine_id = 2")
    con.commit()


# ----------------------------------------------------------- 2. two writers
def step_two_writers():
    rule("2. Two writers, one row — who waits, and for how long")

    held = 1.5
    started = threading.Event()
    result = {}

    def writer_a():
        con = connect()
        with con.cursor() as cur:
            cur.execute("BEGIN")
            cur.execute("UPDATE machine SET parts_produced = parts_produced + 1 "
                        "WHERE machine_id = 1")
            started.set()
            time.sleep(held)          # hold the lock, as in the projected psql demo
            con.commit()
        result["a_committed"] = time.perf_counter()
        con.close()

    def writer_b():
        con = connect()
        started.wait()
        time.sleep(0.2)               # make sure A really is holding the row
        t0 = time.perf_counter()
        with con.cursor() as cur:
            cur.execute("UPDATE machine SET parts_produced = parts_produced + 1 "
                        "WHERE machine_id = 1")
            result["b_waited"] = time.perf_counter() - t0
            con.commit()
        con.close()

    con = connect()
    reset(con, 0)

    ta, tb = threading.Thread(target=writer_a), threading.Thread(target=writer_b)
    t0 = time.perf_counter()
    ta.start(), tb.start()
    ta.join(), tb.join()
    wall = time.perf_counter() - t0

    with con.cursor() as cur:
        cur.execute("SELECT parts_produced FROM machine WHERE machine_id = 1")
        final = cur.fetchone()[0]

    print(f"writer A held the row for      {held:.2f} s")
    print(f"writer B blocked for           {result['b_waited']:.2f} s, then succeeded")
    print(f"wall clock for both            {wall:.2f} s")
    print(f"parts_produced after two +1    {final}   (expected 2)")
    print("\nPostgreSQL serialized the two writers by making the second one WAIT.")
    con.close()
    return result["b_waited"], final


# ----------------------------------------------------------- 3. lost update
def step_lost_update(workers=8, rounds=25):
    rule("3. The lost update — the server does not fix application logic")

    con = connect()
    expected = workers * rounds
    out = {}

    def run(mode):
        reset(con, 0)
        barrier = threading.Barrier(workers)

        def work():
            c = connect()
            barrier.wait()
            for _ in range(rounds):
                with c.cursor() as cur:
                    if mode == "read-modify-write":
                        # What an application does when it thinks in objects:
                        # read the value, add one in Python, write it back.
                        cur.execute("SELECT parts_produced FROM machine "
                                    "WHERE machine_id = 1")
                        value = cur.fetchone()[0]
                        cur.execute("UPDATE machine SET parts_produced = %s "
                                    "WHERE machine_id = 1", (value + 1,))
                    elif mode == "SELECT FOR UPDATE":
                        # The same read-then-write, but the read takes the row
                        # lock. This is PostgreSQL's equivalent of SQLite's
                        # BEGIN IMMEDIATE: serialize at read time, not at write.
                        cur.execute("SELECT parts_produced FROM machine "
                                    "WHERE machine_id = 1 FOR UPDATE")
                        value = cur.fetchone()[0]
                        cur.execute("UPDATE machine SET parts_produced = %s "
                                    "WHERE machine_id = 1", (value + 1,))
                    else:
                        # One statement; the server re-reads the row under its lock.
                        cur.execute("UPDATE machine SET parts_produced = "
                                    "parts_produced + 1 WHERE machine_id = 1")
                c.commit()
            c.close()

        threads = [threading.Thread(target=work) for _ in range(workers)]
        t0 = time.perf_counter()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        elapsed = time.perf_counter() - t0

        with con.cursor() as cur:
            cur.execute("SELECT parts_produced FROM machine WHERE machine_id = 1")
            final = cur.fetchone()[0]
        return final, elapsed

    print(f"{workers} writers x {rounds} increments, expected {expected}\n")
    for mode in ("read-modify-write", "SELECT FOR UPDATE", "atomic UPDATE"):
        final, elapsed = run(mode)
        lost = expected - final
        print(f"  {mode:<20} -> {final:>4}  lost {lost:>3}  "
              f"({lost / expected:5.1%})  in {elapsed:5.2f} s")
        out[mode] = (final, lost, elapsed)
    print("\nRow 1: both transactions committed, nothing errored, and the increments\n"
          "are gone anyway — each one read a value that was already stale by the\n"
          "time it was written back. Row locking makes writes take turns; it does\n"
          "not make a read-then-write pair atomic.\n"
          "Rows 2 and 3: two ways to ask for atomicity explicitly. FOR UPDATE takes\n"
          "the row lock at read time, which is what SQLite's BEGIN IMMEDIATE does by\n"
          "default; the single statement never splits the pair in the first place.")
    con.close()
    return out, expected


# -------------------------------------------------------- 4. serializable
def step_serializable(workers=8, rounds=25):
    rule("4. Asking for the guarantee — SERIALIZABLE, and what it costs")

    con = connect()
    expected = workers * rounds
    reset(con, 0)
    barrier = threading.Barrier(workers)
    retries = {"n": 0}
    lock = threading.Lock()

    def work():
        c = connect()
        c.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_SERIALIZABLE)
        barrier.wait()
        done = 0
        while done < rounds:
            try:
                with c.cursor() as cur:
                    cur.execute("SELECT parts_produced FROM machine WHERE machine_id = 1")
                    value = cur.fetchone()[0]
                    cur.execute("UPDATE machine SET parts_produced = %s "
                                "WHERE machine_id = 1", (value + 1,))
                c.commit()
                done += 1
            except psycopg2.errors.SerializationFailure:
                c.rollback()
                with lock:
                    retries["n"] += 1
        c.close()

    threads = [threading.Thread(target=work) for _ in range(workers)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.perf_counter() - t0

    with con.cursor() as cur:
        cur.execute("SELECT parts_produced FROM machine WHERE machine_id = 1")
        final = cur.fetchone()[0]

    print(f"same read-modify-write, isolation level SERIALIZABLE")
    print(f"  final parts_produced   {final}   (expected {expected})")
    print(f"  lost                   {expected - final}")
    print(f"  serialization failures {retries['n']} — each one retried by the client")
    print(f"  elapsed                {elapsed:.2f} s")
    print("\nThe database refused the conflicting transactions instead of losing\n"
          "them. The count is correct, and the price is that the application must\n"
          "be written to expect failure and retry.")
    con.close()
    return final, retries["n"], elapsed, expected


# -------------------------------------------------------------- 5. latency
def step_latency(n=2000):
    rule("5. The price of the round trip — per-statement latency")

    con = connect()
    reset(con, 0)

    with con.cursor() as cur:
        for _ in range(3):
            cur.execute("SELECT parts_produced FROM machine WHERE machine_id = 1")
            cur.fetchone()

    pg = []
    with con.cursor() as cur:
        for _ in range(n):
            t0 = time.perf_counter()
            cur.execute("SELECT parts_produced FROM machine WHERE machine_id = 1")
            cur.fetchone()
            pg.append((time.perf_counter() - t0) * 1000)
    con.close()

    db = HERE / "boundary_local.db"
    db.unlink(missing_ok=True)
    sq = sqlite3.connect(db)
    sq.execute("CREATE TABLE machine(machine_id INTEGER PRIMARY KEY, "
               "site TEXT NOT NULL, parts_produced INTEGER NOT NULL DEFAULT 0) STRICT")
    sq.execute("INSERT INTO machine VALUES (1, 'guetersloh', 0)")
    sq.commit()

    for _ in range(3):
        sq.execute("SELECT parts_produced FROM machine WHERE machine_id = 1").fetchone()

    lite = []
    for _ in range(n):
        t0 = time.perf_counter()
        sq.execute("SELECT parts_produced FROM machine WHERE machine_id = 1").fetchone()
        lite.append((time.perf_counter() - t0) * 1000)
    sq.close()
    db.unlink(missing_ok=True)

    def line(label, xs):
        print(f"  {label:<24}median {statistics.median(xs):7.4f} ms   "
              f"mean {statistics.fmean(xs):7.4f} ms   "
              f"total {sum(xs) / 1000:6.3f} s")

    print(f"{n} single-row primary-key lookups, same query, same row\n")
    line("PostgreSQL (loopback)", pg)
    line("SQLite (local file)", lite)
    ratio = statistics.median(pg) / statistics.median(lite)
    print(f"\n  PostgreSQL is {ratio:.0f}x slower per statement on this loopback\n"
          f"  connection, with no network between the two processes at all. The\n"
          f"  class server adds campus Wi-Fi on top of this number.")
    return statistics.median(pg), statistics.median(lite), ratio


def main():
    print(__doc__.split("Run with:")[0].rstrip())
    try:
        con = connect()
    except psycopg2.OperationalError as e:
        print(f"\nCannot reach PostgreSQL at {CONN['host']}:{CONN['port']} "
              f"as {CONN['user']}/{CONN['dbname']}.\n{e}\n"
              "Set PGHOST/PGPORT/PGDATABASE/PGUSER/PGPASSWORD, or run\n"
              "boundary_sqlite.py for the embedded-only version of the lesson.")
        raise SystemExit(1)

    step_dialect(con)
    con.close()

    waited, two_final = step_two_writers()
    lost, expected = step_lost_update()
    ser = step_serializable()
    lat = step_latency()

    rule("Summary")
    print(f"second writer blocked          {waited:.2f} s, then succeeded")
    for mode in ("read-modify-write", "SELECT FOR UPDATE", "atomic UPDATE"):
        print(f"{mode:<22} {expected} expected -> {lost[mode][0]} "
              f"({lost[mode][1]} lost) in {lost[mode][2]:.2f} s")
    print(f"SERIALIZABLE, 200 expected       {ser[0]} "
          f"({ser[3] - ser[0]} lost, {ser[1]} retries)")
    print(f"per-statement latency          {lat[0]:.4f} ms pg vs {lat[1]:.4f} ms "
          f"sqlite ({lat[2]:.0f}x)")


if __name__ == "__main__":
    main()
