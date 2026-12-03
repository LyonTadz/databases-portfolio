# module-06a/zstd_compare.py — run with:  uv run python module-06a/zstd_compare.py
"""Stretcher S3: does a smaller compression codec cost query time?

Writes a zstd-compressed copy of the Parquet, then runs the same dashboard
aggregate against both files, interleaved, median of RUNS.
"""
import statistics
import time
from pathlib import Path

import duckdb

RUNS = 5
here = Path(__file__).parent
snappy = here / "report_history.parquet"
zstd = here / "report_zstd.parquet"

con = duckdb.connect()
con.execute(f"""
    COPY (SELECT * FROM read_parquet('{snappy}'))
    TO '{zstd}' (FORMAT parquet, COMPRESSION zstd)
""")

DASHBOARD = """SELECT machine_id, site, technician, SUM(part_price) AS cost
FROM read_parquet('{src}') WHERE done_on >= '2026-01-01'
GROUP BY machine_id, site, technician"""


def timed_ms(path):
    t0 = time.perf_counter()
    con.execute(DASHBOARD.format(src=path)).fetchall()
    return (time.perf_counter() - t0) * 1000


timed_ms(snappy)          # warm both files, discard
timed_ms(zstd)

s_times, z_times = [], []
for _ in range(RUNS):
    s_times.append(timed_ms(snappy))
    z_times.append(timed_ms(zstd))

s_size, z_size = snappy.stat().st_size, zstd.stat().st_size
s_med, z_med = statistics.median(s_times), statistics.median(z_times)

print(f"snappy (default)  {s_size:>10,} bytes  ({s_size/1e6:5.2f} MB)   "
      f"{s_med:6.1f} ms  [{min(s_times):.1f}-{max(s_times):.1f}]")
print(f"zstd              {z_size:>10,} bytes  ({z_size/1e6:5.2f} MB)   "
      f"{z_med:6.1f} ms  [{min(z_times):.1f}-{max(z_times):.1f}]")
print(f"\nzstd is {100 * (1 - z_size / s_size):.1f}% smaller "
      f"({(s_size - z_size)/1e6:.2f} MB saved)")
print(f"query time ratio: {z_med / s_med:.2f}x "
      f"({'zstd slower' if z_med > s_med else 'zstd faster or equal'})")

rows_s = con.execute(f"SELECT COUNT(*), ROUND(SUM(part_price),2) FROM read_parquet('{snappy}')").fetchone()
rows_z = con.execute(f"SELECT COUNT(*), ROUND(SUM(part_price),2) FROM read_parquet('{zstd}')").fetchone()
print(f"\nsame data check: snappy {rows_s}  zstd {rows_z}  -> {'MATCH' if rows_s == rows_z else 'MISMATCH'}")
