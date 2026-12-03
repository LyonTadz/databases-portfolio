"""Module 6b, Task 1 — the embedded half of the boundary.

The module's fallback for a day when the shared server is down, run here as the
control group instead: the same three experiments against a local SQLite file,
so the server numbers have something to be compared against.

  1. two writers   — SQLite refuses the second one rather than queuing it
  2. lost update   — the same application bug, on one machine, with no server
  3. the file      — what "losing the database" even means when it is a file

Run with:  uv run python module-06b/boundary_sqlite.py
"""
import sqlite3
import threading
import time
from pathlib import Path

HERE = Path(__file__).parent
DB = HERE / "two.db"


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def fresh(journal="delete"):
    DB.unlink(missing_ok=True)
    for suffix in ("-journal", "-wal", "-shm"):
        Path(str(DB) + suffix).unlink(missing_ok=True)
    con = sqlite3.connect(DB, timeout=1)
    con.execute(f"PRAGMA journal_mode = {journal}")
    con.execute("CREATE TABLE machine(machine_id INTEGER PRIMARY KEY, "
                "site TEXT NOT NULL, parts_produced INTEGER NOT NULL DEFAULT 0) STRICT")
    con.execute("INSERT INTO machine VALUES (1, 'guetersloh', 0)")
    con.commit()
    return con


# ----------------------------------------------------------- 1. two writers
def step_two_writers():
    rule("1. Two writers, one row — the embedded answer")

    for journal in ("delete", "wal"):
        con = fresh(journal)
        mode = con.execute("PRAGMA journal_mode").fetchone()[0]

        a = sqlite3.connect(DB, timeout=1)
        b = sqlite3.connect(DB, timeout=1)

        a.execute("BEGIN IMMEDIATE")
        a.execute("UPDATE machine SET parts_produced = parts_produced + 1 "
                  "WHERE machine_id = 1")

        t0 = time.perf_counter()
        try:
            b.execute("BEGIN IMMEDIATE")
            b.execute("UPDATE machine SET parts_produced = parts_produced + 1 "
                      "WHERE machine_id = 1")
            b.commit()
            outcome = "succeeded"
        except sqlite3.OperationalError as e:
            outcome = f"{type(e).__name__}: {e}"
        waited = time.perf_counter() - t0

        # The first writer can still read its own uncommitted work.
        held = a.execute("SELECT parts_produced FROM machine "
                         "WHERE machine_id = 1").fetchone()[0]
        a.rollback()
        a.close(), b.close(), con.close()

        print(f"  journal_mode = {mode:<7} second writer waited {waited:.2f} s "
              f"-> {outcome}")
        print(f"  {'':<24}first writer saw its own uncommitted value {held}")

    print("\n  The timeout is the whole mechanism: SQLite retries for `timeout`\n"
          "  seconds and then gives up, in both journal modes. PostgreSQL queued\n"
          "  the second writer for as long as the first held the row and returned\n"
          "  no error at all (see boundary-pg-output.txt, step 2). Same\n"
          "  serialization, opposite default — one refuses, the other waits.")


# ----------------------------------------------------------- 2. lost update
def step_lost_update(workers=8, rounds=25):
    rule("2. The same lost update, with no server involved")

    expected = workers * rounds
    results = {}

    for mode in ("read-modify-write", "atomic UPDATE"):
        con = fresh("wal")
        con.close()
        barrier = threading.Barrier(workers)
        errors = {"n": 0}
        lock = threading.Lock()

        def work():
            c = sqlite3.connect(DB, timeout=30)
            barrier.wait()
            for _ in range(rounds):
                try:
                    if mode == "read-modify-write":
                        c.execute("BEGIN IMMEDIATE")
                        value = c.execute("SELECT parts_produced FROM machine "
                                          "WHERE machine_id = 1").fetchone()[0]
                        c.execute("UPDATE machine SET parts_produced = ? "
                                  "WHERE machine_id = 1", (value + 1,))
                    else:
                        c.execute("BEGIN IMMEDIATE")
                        c.execute("UPDATE machine SET parts_produced = "
                                  "parts_produced + 1 WHERE machine_id = 1")
                    c.commit()
                except sqlite3.OperationalError:
                    c.rollback()
                    with lock:
                        errors["n"] += 1
            c.close()

        threads = [threading.Thread(target=work) for _ in range(workers)]
        t0 = time.perf_counter()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        elapsed = time.perf_counter() - t0

        c = sqlite3.connect(DB)
        final = c.execute("SELECT parts_produced FROM machine "
                          "WHERE machine_id = 1").fetchone()[0]
        c.close()
        results[mode] = (final, expected - final, errors["n"], elapsed)
        print(f"  {mode:<20} -> {final:>4}  lost {expected - final:>3}  "
              f"locked-out {errors['n']:>3}  in {elapsed:5.2f} s")

    print(f"\n  Expected {expected} in both rows. With BEGIN IMMEDIATE around the\n"
          "  read and the write, the pair is atomic and nothing is lost — the\n"
          "  single-writer lock that makes SQLite slow here is the same thing that\n"
          "  makes it correct. The bug in the PostgreSQL run was my transaction\n"
          "  boundary, not the engine.")
    return results, expected


# ---------------------------------------------------------------- 3. the file
def step_the_file():
    rule("3. What 'losing the database' means for a file")

    con = fresh("wal")
    con.execute("UPDATE machine SET parts_produced = 41 WHERE machine_id = 1")
    con.commit()
    con.close()

    size = DB.stat().st_size
    print(f"  the entire database is one file:  {DB.name}  {size:,} bytes")

    # Simulate the Task 1 step 3 moment: take the database away mid-session.
    con = sqlite3.connect(DB, timeout=1)
    print(f"  read before          -> parts_produced = "
          f"{con.execute('SELECT parts_produced FROM machine').fetchone()[0]}")

    moved = Path(str(DB) + ".moved")
    DB.rename(moved)
    try:
        value = con.execute("SELECT parts_produced FROM machine").fetchone()[0]
        print(f"  read after unlink    -> parts_produced = {value}  "
              f"(the open handle still works)")
    except sqlite3.Error as e:
        print(f"  read after unlink    -> {type(e).__name__}: {e}")

    try:
        sqlite3.connect(f"file:{DB}?mode=rw", uri=True).execute("SELECT 1")
        print("  new connection       -> ok (unexpected)")
    except sqlite3.OperationalError as e:
        print(f"  new connection       -> {type(e).__name__}: {e}")

    con.close()
    moved.rename(DB)
    con = sqlite3.connect(DB)
    print(f"  file back in place   -> parts_produced = "
          f"{con.execute('SELECT parts_produced FROM machine').fetchone()[0]}")
    con.close()

    print("\n  There is no process to stop, so the embedded failure mode is a file\n"
          "  that is missing, locked by another process, or on a full disk — and it\n"
          "  takes down exactly one user, the one holding the file. The server's\n"
          "  failure mode took down the whole room at once.")


def cleanup():
    for suffix in ("", "-journal", "-wal", "-shm", ".moved"):
        Path(str(DB) + suffix).unlink(missing_ok=True)
    (HERE / "boundary_local.db").unlink(missing_ok=True)


def main():
    print(__doc__.split("Run with:")[0].rstrip())
    step_two_writers()
    step_lost_update()
    step_the_file()
    cleanup()


if __name__ == "__main__":
    main()
