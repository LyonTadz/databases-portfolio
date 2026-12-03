# Memo — moving the month-end report off the operational database

**To:** Lea Winter (controlling), Yasmin Kaya (operations)
**From:** Lyon Tadeo
**Re:** Where the two-year report should live
**Evidence:** [`race-output.txt`](./race-output.txt), [`plan-output.txt`](./plan-output.txt), [`column-bytes.txt`](./column-bytes.txt), [`boundary-output.txt`](./boundary-output.txt)

Moving the month-end report to a Parquet copy read by DuckDB makes sense, while
keeping all writes, job and part ingest, plus the operational dashboard reads,
in SQLite. Across 2,000,000 rows of `report_jobpart` history, the dashboard
aggregate drops from 1,515–2,076 ms in SQLite to 11.2–11.3 ms in Parquet (136× to
183× faster), and the monthly revenue report drops from 1,139 ms to 10.8 ms. The
speedup comes down to data movement: the query only needs four of seven columns,
112.1 kB out of a 1,957.2 kB Parquet file, whereas SQLite scans 112.69 MB to get
the same result; roughly 981× more data for the exact same answer. Since the full
analytical copy is just a 2.32 MB file, storing it next to the 112.69 MB database
adds almost no overhead. Before running benchmarks, I verified that both sources
return 2,000,000 rows and an identical `SUM(part_price)` of 21,000,000.00,
confirming they represent the same dataset in two formats.
 
**For the refresh step,** a nightly `COPY` from `history.db` after the last shift
rebuilds the Parquet file through the end of the last full day without contending
with daytime writes. Writing it with zstd compression brings the file down to
1.37 MB from 2.32 MB, 41.1% smaller, and the dashboard query still runs in 9.8 ms
against 10.9 ms, so the smaller file costs nothing until it stops fitting in
memory. The real risk is a silent failure. If the export stops, the report can
quietly serve stale numbers as if they were current. To prevent that, the refresh
should log the exported row count and `SUM(part_price)`, fail loudly on any
mismatch with the source, and have the report print the date of the Parquet copy
it reads. Month-end controlling can live with a day-old figure, but not one of
unknown age.
 
**What I would not move.** Machine ingest stays in SQLite. Single-row writes take
0.8 ms in SQLite versus 312.0 ms in DuckDB, and using executemany only brings
DuckDB down to 240.3 ms. Still 614× slower, and a 1.3× gain rather than the
roughly 3× shown in the module's reference benchmarks. A machine writing every
thirty seconds hits DuckDB's worst case: paying a fixed per-statement overhead
with too little work to amortize it. Reporting is a bulk read, so it moves to
DuckDB; ingest is a trickle of single rows, so it stays in SQLite.
