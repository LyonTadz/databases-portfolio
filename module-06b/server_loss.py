"""Module 6b, Task 1 step 3 — lose the server.

The instructor stops the database process while the room is connected. pgweb
stays up; every client fails at once; nothing in anybody's SQL can fix it. This
poller is what I watched while it happened: one query per interval, each attempt
printed with the elapsed time and either the value or the exact error.

Run with:  uv run python module-06b/server_loss.py [seconds] [interval]

It reconnects on every attempt on purpose. A pooled client would hide the
difference between "the server is gone" and "my connection is stale".
"""
import os
import sys
import time
from datetime import datetime

import psycopg2

CONN = dict(
    host=os.environ.get("PGHOST", "127.0.0.1"),
    port=int(os.environ.get("PGPORT", 5432)),
    dbname=os.environ.get("PGDATABASE", "pod01"),
    user=os.environ.get("PGUSER", "pod01"),
    password=os.environ.get("PGPASSWORD", "pod01pw"),
)

DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 24.0
INTERVAL = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0


def attempt():
    """One full client lifecycle: connect, query, close."""
    con = psycopg2.connect(connect_timeout=3, **CONN)
    try:
        with con.cursor() as cur:
            cur.execute("SELECT parts_produced FROM machine WHERE machine_id = 1")
            return cur.fetchone()[0]
    finally:
        con.close()


def main():
    print(f"polling {CONN['user']}@{CONN['host']}:{CONN['port']}/{CONN['dbname']} "
          f"every {INTERVAL:g}s for {DURATION:g}s")
    print(f"{'elapsed':>8}  {'wall':<9}{'ms':>8}  result")
    print("-" * 68)

    t_start = time.perf_counter()
    counts = {"ok": 0, "fail": 0}
    first_fail = last_fail = None

    while (elapsed := time.perf_counter() - t_start) < DURATION:
        t0 = time.perf_counter()
        stamp = datetime.now().strftime("%H:%M:%S")
        try:
            value = attempt()
            ms = (time.perf_counter() - t0) * 1000
            counts["ok"] += 1
            print(f"{elapsed:7.1f}s  {stamp:<9}{ms:8.1f}  parts_produced = {value}")
        except psycopg2.Error as e:
            ms = (time.perf_counter() - t0) * 1000
            counts["fail"] += 1
            first_fail = elapsed if first_fail is None else first_fail
            last_fail = elapsed
            detail = " ".join(str(e).split())[:110]
            print(f"{elapsed:7.1f}s  {stamp:<9}{ms:8.1f}  {type(e).__name__}: {detail}")
        time.sleep(max(0.0, INTERVAL - (time.perf_counter() - t0)))

    print("-" * 68)
    print(f"{counts['ok']} succeeded, {counts['fail']} failed")
    if first_fail is not None:
        print(f"outage visible from {first_fail:.1f}s to {last_fail:.1f}s "
              f"(~{last_fail - first_fail + INTERVAL:.0f}s of this window)")
        print("\nThe client did nothing wrong and had nothing to retry against. An\n"
              "embedded database cannot produce this line: there is no process to\n"
              "stop, and no second party to be unreachable.")
    else:
        print("\nNo failure in this window — the server was up the whole time.")


if __name__ == "__main__":
    main()
