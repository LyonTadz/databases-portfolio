# module-06a/column_bytes.py — run with:  uv run python module-06a/column_bytes.py
"""How many bytes the dashboard query actually has to read off disk.

DuckDB 1.5.6's EXPLAIN ANALYZE has no "Data Read" line, so measure it from the
Parquet footer instead: every column stores its own compressed size, and the
query only touches four of the seven.
"""
import duckdb
from pathlib import Path

here = Path(__file__).parent
pq = here / "report_history.parquet"
db = here / "history.db"
NEEDED = ("machine_id", "site", "technician", "part_price")

con = duckdb.connect()
rows = con.execute(f"""
    SELECT path_in_schema AS column, SUM(total_compressed_size) AS bytes
    FROM parquet_metadata('{pq}')
    GROUP BY path_in_schema
    ORDER BY bytes DESC
""").fetchall()

print("per-column compressed size in the Parquet file:")
for col, nbytes in rows:
    mark = "  <- read" if col in NEEDED else ""
    print(f"  {col:12s} {nbytes:>10,} bytes{mark}")

read = sum(b for c, b in rows if c in NEEDED)
total = sum(b for c, b in rows)
sqlite_bytes = db.stat().st_size

print(f"\n  4 columns the query needs : {read:>12,} bytes ({read/1024:8.1f} kB)")
print(f"  all 7 columns             : {total:>12,} bytes ({total/1024:8.1f} kB)")
print(f"  share of the file skipped : {100 * (1 - read / total):.1f}%")
print(f"\n  SQLite must pass over     : {sqlite_bytes:>12,} bytes ({sqlite_bytes/1e6:8.2f} MB)")
print(f"  ratio of bytes moved      : {sqlite_bytes / read:,.0f}x")
