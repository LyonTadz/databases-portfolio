"""Module 6b, Task 2 — past the plan pair.

`json_bench.py` shows that `json_extract(meta,'$.vendor')` uses the expression
index and `meta ->> 'vendor'` does not. That is where the module stops. It
leaves the actual rule unstated, so this script finds it, and then prices the
JSON column instead of describing it.

  1. matching   — seven spellings of one question; which ones match the index
  2. the cost   — what the missed index is worth in milliseconds
  3. the trap   — the spelling that returns the wrong answer, not a slow one
  4. the price  — storage and join cost against a wide table and a real column
  5. the join   — the query a separate document store would have given up

Run with:  uv run python module-06b/json_deeper.py
"""
import json
import sqlite3
import statistics
import time
from pathlib import Path

HERE = Path(__file__).parent
DB = HERE / "polyglot_deep.db"
N = 50_000
VENDORS = ("Siemens", "Fanuc", "Arburg")


def rule(title):
    print(f"\n{'=' * 72}\n{title}\n{'=' * 72}")


def median_ms(fn, runs=7):
    fn()                                      # warm-up, discarded
    return statistics.median(
        [(lambda t0=time.perf_counter(): (fn(), (time.perf_counter() - t0) * 1000))()[1]
         for _ in range(runs)])


def build():
    """One site table, one JSON table, one wide table — the same facts three ways."""
    DB.unlink(missing_ok=True)
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE site(
        site_id INTEGER PRIMARY KEY,
        name    TEXT NOT NULL
    ) STRICT;

    -- the middle path: the document lives next to the relational row
    CREATE TABLE device(
        device_id INTEGER PRIMARY KEY,
        site_id   INTEGER NOT NULL REFERENCES site(site_id),
        name      TEXT NOT NULL,
        meta      TEXT NOT NULL CHECK (json_valid(meta))
    ) STRICT;

    -- what a migration-per-vendor-field schema looks like
    CREATE TABLE device_wide(
        device_id  INTEGER PRIMARY KEY,
        site_id    INTEGER NOT NULL REFERENCES site(site_id),
        name       TEXT NOT NULL,
        vendor     TEXT,
        firmware   TEXT,
        calibrated TEXT,
        nozzle_mm  REAL,
        coolant    TEXT,
        axis_count INTEGER
    ) STRICT;
    """)
    con.executemany("INSERT INTO site VALUES (?, ?)",
                    [(1, "guetersloh"), (2, "bielefeld"), (3, "paderborn")])

    docs, wide = [], []
    for i in range(1, N + 1):
        vendor = VENDORS[i % 3]
        meta = {"vendor": vendor, "firmware": f"{i % 5}.{i % 10}"}
        calibrated = None
        if i % 4 == 0:                      # only some vendors send this field
            calibrated = f"2026-{(i % 12) + 1:02d}-{(i % 27) + 1:02d}"
            meta["calibrated"] = calibrated
        nozzle = None
        if i % 10 == 0:                     # Arburg's extra field
            nozzle = 2.0 + (i % 5) * 0.5
            meta["nozzle_mm"] = nozzle
        site_id = (i % 3) + 1
        name = f"device-{i:05d}"
        docs.append((i, site_id, name, json.dumps(meta, separators=(",", ":"))))
        wide.append((i, site_id, name, vendor, f"{i % 5}.{i % 10}",
                     calibrated, nozzle, None, None))

    con.executemany("INSERT INTO device VALUES (?, ?, ?, ?)", docs)
    con.executemany("INSERT INTO device_wide VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", wide)
    con.execute("CREATE INDEX ix_device_vendor ON device(json_extract(meta, '$.vendor'))")
    con.execute("CREATE INDEX ix_wide_vendor ON device_wide(vendor)")
    con.commit()
    con.execute("ANALYZE")
    con.commit()
    print(f"  {N:,} devices, three sites, same facts as JSON and as columns")
    return con


# ------------------------------------------------------------- 1. matching
def step_matching(con):
    rule("1. Seven spellings of one question — which match the index")

    variants = [
        ("json_extract(meta, '$.vendor')",
         "json_extract(meta, '$.vendor') = 'Fanuc'"),
        ("meta ->> 'vendor'",
         "meta ->> 'vendor' = 'Fanuc'"),
        ("meta ->> '$.vendor'",
         "meta ->> '$.vendor' = 'Fanuc'"),
        ("meta -> '$.vendor'",
         "meta -> '$.vendor' = 'Fanuc'"),
        ("json_extract(meta, '$.\"vendor\"')",
         "json_extract(meta, '$.\"vendor\"') = 'Fanuc'"),
        ("JSON_EXTRACT(...) upper-case",
         "JSON_EXTRACT(meta, '$.vendor') = 'Fanuc'"),
        ("json_extract( meta , '$.vendor' )",
         "json_extract( meta , '$.vendor' ) = 'Fanuc'"),
    ]

    print(f"  {'spelling':<36}{'rows':>6}  plan")
    print(f"  {'-' * 36}{'-' * 6}  {'-' * 24}")
    rows_by_label = {}
    for label, where in variants:
        plan = con.execute(
            f"EXPLAIN QUERY PLAN SELECT name FROM device WHERE {where}").fetchall()
        n = con.execute(f"SELECT COUNT(*) FROM device WHERE {where}").fetchone()[0]
        rows_by_label[label] = (n, plan[0][3])
        flag = "" if n else "   <-- WRONG ANSWER"
        print(f"  {label:<36}{n:>6}  {plan[0][3]}{flag}")

    print("\n  The rule is syntactic, not semantic. SQLite compares the parsed\n"
          "  expression against the one the index was built on: function-name case\n"
          "  and whitespace are normalised away, so rows 6 and 7 still match. A\n"
          "  different operator (rows 2-4) or a different path literal (row 5) is a\n"
          "  different expression, even when it provably returns the same value.\n"
          "  Row 5 is the sharpest case — same function, same semantics, quoted\n"
          "  path, no index.")
    return rows_by_label


# --------------------------------------------------------------- 2. the cost
def step_cost(con):
    rule("2. What the missed index costs")

    cases = [
        ("json_extract — indexed",
         "SELECT COUNT(*) FROM device WHERE json_extract(meta, '$.vendor') = 'Fanuc'"),
        ("->> — scan",
         "SELECT COUNT(*) FROM device WHERE meta ->> 'vendor' = 'Fanuc'"),
        ("real column — indexed",
         "SELECT COUNT(*) FROM device_wide WHERE vendor = 'Fanuc'"),
    ]
    out = {}
    for label, sql in cases:
        ms = median_ms(lambda s=sql: con.execute(s).fetchone())
        out[label] = ms
        print(f"  {label:<26}{ms:8.2f} ms")

    idx = out["json_extract — indexed"]
    scan = out["->> — scan"]
    col = out["real column — indexed"]
    print(f"\n  the shorthand costs {scan / idx:.0f}x on {N:,} rows "
          f"({scan - idx:.1f} ms absolute)")
    print(f"  the JSON path costs {idx / col:.1f}x against a plain indexed column")
    print("\n  Both indexed queries hit an index, so the gap between them is the\n"
          "  price of parsing JSON to build the key, not a missing index. That is\n"
          "  the real cost of the middle path, and it is small.")
    return out


# ---------------------------------------------------------------- 3. the trap
def step_trap(con):
    rule("3. The spelling that is wrong rather than slow")

    row = con.execute("""
        SELECT json_extract(meta, '$.vendor'),
               meta ->> '$.vendor',
               meta -> '$.vendor',
               typeof(json_extract(meta, '$.vendor')),
               typeof(meta -> '$.vendor')
        FROM device WHERE device_id = 2
    """).fetchone()
    print(f"  json_extract(meta,'$.vendor')  ->  {row[0]!r:<12} typeof {row[3]}")
    print(f"  meta ->> '$.vendor'            ->  {row[1]!r:<12}")
    print(f"  meta ->  '$.vendor'            ->  {row[2]!r:<12} typeof {row[4]}")

    n_scalar = con.execute("SELECT COUNT(*) FROM device "
                           "WHERE meta ->> '$.vendor' = 'Fanuc'").fetchone()[0]
    n_json = con.execute("SELECT COUNT(*) FROM device "
                         "WHERE meta -> '$.vendor' = 'Fanuc'").fetchone()[0]
    n_fixed = con.execute("SELECT COUNT(*) FROM device "
                          "WHERE meta -> '$.vendor' = '\"Fanuc\"'").fetchone()[0]
    print(f"\n  ->> '$.vendor' = 'Fanuc'       ->  {n_scalar:,} rows")
    print(f"  ->  '$.vendor' = 'Fanuc'       ->  {n_json:,} rows")
    print(f"  ->  '$.vendor' = '\"Fanuc\"'     ->  {n_fixed:,} rows")

    print("\n  `->` returns a JSON value, so the text it yields still carries its\n"
          "  quotes; comparing it to a bare string matches nothing. No error, no\n"
          "  warning, an empty result set that looks like a true answer. One\n"
          "  character between the two operators, and a missed index is the lesser\n"
          "  of the two failures.")
    return n_scalar, n_json, n_fixed


# --------------------------------------------------------------- 4. the price
def step_price(con):
    rule("4. The price of the document — storage and typing")

    con.execute("ANALYZE")
    con.commit()
    sizes = dict(con.execute("""
        SELECT name, SUM(pgsize) FROM dbstat
        WHERE name IN ('device','device_wide','ix_device_vendor','ix_wide_vendor')
        GROUP BY name
    """).fetchall())
    doc_total = sizes.get("device", 0) + sizes.get("ix_device_vendor", 0)
    wide_total = sizes.get("device_wide", 0) + sizes.get("ix_wide_vendor", 0)

    print(f"  device       (JSON)  {sizes.get('device', 0):>10,} B  "
          f"+ index {sizes.get('ix_device_vendor', 0):>9,} B  "
          f"= {doc_total:>10,} B")
    print(f"  device_wide  (cols)  {sizes.get('device_wide', 0):>10,} B  "
          f"+ index {sizes.get('ix_wide_vendor', 0):>9,} B  "
          f"= {wide_total:>10,} B")
    print(f"  the document costs {doc_total / wide_total:.2f}x the storage — "
          f"every row repeats every key name")

    nulls = con.execute("""
        SELECT SUM(calibrated IS NULL), SUM(nozzle_mm IS NULL),
               SUM(coolant IS NULL), SUM(axis_count IS NULL), COUNT(*)
        FROM device_wide
    """).fetchone()
    print(f"\n  and what the wide table pays for instead: of {nulls[4]:,} rows, "
          f"calibrated is NULL in {nulls[0]:,},")
    print(f"  nozzle_mm in {nulls[1]:,}, and the two columns added for the next "
          f"vendor are NULL in all {nulls[4]:,}.")

    # Column-level typing: the CHECK guarantees JSON, not the type inside it.
    con.execute("""INSERT INTO device VALUES
        (900001, 1, 'cnc-bad', '{"vendor":"Siemens","firmware":4.2}')""")
    con.commit()
    types = con.execute("""
        SELECT typeof(json_extract(meta, '$.firmware')) AS t, COUNT(*)
        FROM device GROUP BY t ORDER BY 2 DESC
    """).fetchall()
    print(f"\n  firmware types inside the column: {dict(types)}")
    print("  STRICT types the column as TEXT; json_valid() promises it parses.\n"
          "  Neither says anything about the type of a value inside the document,\n"
          "  so one vendor sending 4.2 instead of \"4.2\" is stored without complaint.")

    rejected = None
    try:
        con.execute("INSERT INTO device VALUES (900002, 1, 'cnc-worse', 'not json')")
        con.commit()
    except sqlite3.IntegrityError as e:
        con.rollback()
        rejected = str(e)
    print(f"\n  CHECK (json_valid(meta)) on 'not json' -> IntegrityError: {rejected}")
    print("  That is the Module 4 idea doing the one job it can do here.")

    con.execute("DELETE FROM device WHERE device_id >= 900001")
    con.commit()
    return doc_total, wide_total, nulls


# ---------------------------------------------------------------- 5. the join
def step_join(con):
    rule("5. The query a separate document store would have given up")

    sql = """
        SELECT s.name AS site, COUNT(*) AS due
        FROM device d
        JOIN site s ON s.site_id = d.site_id
        WHERE json_extract(d.meta, '$.calibrated') < '2026-06-01'
        GROUP BY s.name ORDER BY due DESC
    """
    print("  \"which devices at this site are due for calibration?\"\n")
    for site, due in con.execute(sql):
        print(f"    {site:<14}{due:>6}")

    plan = con.execute(f"EXPLAIN QUERY PLAN {sql}").fetchall()
    print("\n  plan:")
    for _, _, _, detail in plan:
        print(f"    {detail}")

    ms = median_ms(lambda: con.execute(sql).fetchall())
    print(f"\n  {ms:.1f} ms — and the filter on a JSON path scans, because the "
          f"index is on\n  '$.vendor', not '$.calibrated'. An expression index is "
          f"per path, so every\n  path worth filtering on is a decision somebody "
          f"has to make and record.")

    # json_each: the shape question you cannot ask a wide table
    keys = con.execute("""
        SELECT j.key, COUNT(*) AS n
        FROM device d, json_each(d.meta) j
        GROUP BY j.key ORDER BY n DESC
    """).fetchall()
    print(f"\n  which keys actually exist, counted across every document:")
    for key, n in keys:
        print(f"    {key:<14}{n:>8,}")
    print("\n  This is the inventory a wide table answers with a column list and a\n"
          "  document store answers only by reading every document. Here it is one\n"
          "  query, and the join to `site` next to it is the thing that would have\n"
          "  cost a round trip and application-side stitching if the documents\n"
          "  lived in their own engine.")
    return ms, keys


def main():
    print(__doc__.split("Run with:")[0].rstrip())
    rule("Building the three-way dataset")
    con = build()
    print(f"  sqlite {sqlite3.sqlite_version}")

    step_matching(con)
    step_cost(con)
    step_trap(con)
    step_price(con)
    step_join(con)

    con.close()
    DB.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
