# Module 6a — The Analytical Engine (DuckDB)

[← Portfolio home](../README.md) · [Module 5](../module-05/README.md) · [Course module](https://github.com/iotempire/iotempire-teaching/blob/main/full-classes/hsbi-databases-10d/modules/06a-duckdb-analytical-engine.md) · [Syllabus](https://github.com/iotempire/iotempire-teaching/blob/main/full-classes/hsbi-databases-10d/syllabus.md)

**Session 6.** The analytical half of the old *Databases within Applications*
chapter: move a reporting workload out of the operational database, prove the
move with numbers, and then find the workload where the same move would be a
mistake.

Module 5 left a 200,000-row denormalized report table covering 90 days. This
module adds the one thing it was missing — time — and asks whether the report
still belongs in SQLite once there are two years of it.

## 🎯 Learning Goals

By the end of this module, I can:

1. Move a table out of SQLite into **Parquet** reproducibly, from a script.
2. Run the **same aggregate** in SQLite and DuckDB and report the difference
   honestly (interleaved runs, median).
3. Read **`EXPLAIN ANALYZE`** and name the operator and row count that dominate.
4. State, with a number, **where DuckDB is the wrong engine**.
5. Recommend **what moves to the analytical copy** and how that copy stays fresh.

### Where each goal is proven

| Goal | Evidence |
|---|---|
| 1 — reproducible move to Parquet | [`prepare.py`](./prepare.py) stretches Module 5's `report_jobpart` to 2,000,000 rows across ten quarters; [`to_parquet.py`](./to_parquet.py) writes `report_history.parquet` from the CSV. Both sides agree on 2,000,000 rows and `SUM(part_price) = 21,000,000.00` — checked before any timing, so the comparison is one dataset in two formats |
| 2 — honest same-aggregate comparison | [`race.py`](./race.py) · [`race-output.txt`](./race-output.txt) — one untimed warm-up per engine, then five interleaved runs, median plus min–max spread. Dashboard **2,075.9 ms → 11.3 ms (183.2×)**, monthly **1,139.0 ms → 10.8 ms (105.8×)**. An earlier run of the same script gave 135.9× and 100.7×, so the range is reported rather than a single number |
| 3 — reading the plan | [`plan.py`](./plan.py) · [`plan-output.txt`](./plan-output.txt) — `HASH_GROUP_BY` dominates at **0.08s** against `TABLE_SCAN`'s 0.03s, consuming 2,000,000 rows and emitting 350. SQLite's plan for the same query is `SCAN report_history` plus `USE TEMP B-TREE FOR GROUP BY`. [`column_bytes.py`](./column_bytes.py) · [`column-bytes.txt`](./column-bytes.txt) quantify why: 4 of 7 columns, **112.1 kB of a 1,957.2 kB file**, 94.3% skipped |
| 4 — where DuckDB is wrong | [`boundary.py`](./boundary.py) · [`boundary-output.txt`](./boundary-output.txt) — 1,000 single-row inserts take **0.8 ms** in SQLite and **312.0 ms** in DuckDB; lookups 0.9 ms against 125.1 ms. `executemany` improves DuckDB to 240.3 ms and leaves it **614× slower** |
| 5 — recommendation and freshness | [`memo.md`](./memo.md) — what moves, what stays, the nightly `COPY` with zstd, the silent-failure guard, and the ingest workload that does not move. [`zstd_compare.py`](./zstd_compare.py) · [`zstd-output.txt`](./zstd-output.txt) price the codec choice |

## The scenario

Yasmin Kaya's denormalized report table from Module 5 did what it promised, and
the operations team stopped complaining. Then controlling asked for the
month-end report: **Lea Winter** needs revenue per machine and technician,
weekly and monthly, over two years of history. It runs against the operational
database and takes 40 minutes, blocking the single writer the whole time. Her
question is not which database is faster. It is whether the report can live
somewhere else without the numbers changing — and how she would know the copy
is still right.

## Contents

| File | What it holds |
|---|---|
| [`prepare.py`](./prepare.py) | Builds `history.db` — ten 91-day copies of Module 5's `report_jobpart`, 2,000,000 rows spanning 2026-01-01 to 2028-06-27, plus the CSV used for the Parquet conversion |
| [`to_parquet.py`](./to_parquet.py) | Writes `report_history.parquet` and prints the row count and `SUM(part_price)` so both sides can be checked against each other |
| [`race.py`](./race.py) · [`race-output.txt`](./race-output.txt) | The race — two queries, two engines, interleaved, median of five with the spread |
| [`plan.py`](./plan.py) · [`plan-output.txt`](./plan-output.txt) | `EXPLAIN ANALYZE` on the DuckDB side: operators, row counts and per-operator times |
| [`column_bytes.py`](./column_bytes.py) · [`column-bytes.txt`](./column-bytes.txt) | Per-column compressed sizes from the Parquet footer — the bytes the query actually reads, reconstructed because DuckDB 1.5.6 prints no `Data Read` line |
| [`boundary.py`](./boundary.py) · [`boundary-output.txt`](./boundary-output.txt) | The reversal — 1,000 single-row inserts and lookups in both engines, with the `executemany` variant |
| [`zstd_compare.py`](./zstd_compare.py) · [`zstd-output.txt`](./zstd-output.txt) | ◇ Stretcher S3 — a zstd copy against the default, sizes and query times, with a same-data check |
| [`memo.md`](./memo.md) | The recommendation to Lea Winter and Yasmin Kaya, with the refresh strategy and the workload that stays put |
| [`../Reflections/ref06a.md`](../Reflections/ref06a.md) | Logbook entry for this block |

## Rebuilding and reproducing

Everything here rebuilds from Module 5's `setup.sql` and the four scripts. The
databases, the CSV and both Parquet files are gitignored on purpose — a
reviewer regenerates them. The data is generated from recursive counters with
no randomness, so the rebuild is byte-identical.

```sh
sqlite3 module-05/normalize.db ".read module-05/setup.sql"   # 200,000 rows
uv run python module-06a/prepare.py                          # 2,000,000 rows
uv run python module-06a/to_parquet.py                       # 2.32 MB Parquet
uv run python module-06a/race.py
uv run python module-06a/plan.py
uv run python module-06a/column_bytes.py
uv run python module-06a/boundary.py
uv run python module-06a/zstd_compare.py
```

### ⚠︎ Which engines produced these numbers

**SQLite 3.53.1 under Python's `sqlite3` module, DuckDB 1.5.6, Python 3.14.8,
on an Apple-silicon MacBook Air.** Two consequences worth stating. DuckDB 1.5.6
has no `Data Read` line in `EXPLAIN ANALYZE`, which is why
[`column_bytes.py`](./column_bytes.py) exists. And the per-operator times in
[`plan-output.txt`](./plan-output.txt) sum to roughly 0.11s inside a 0.0301s
query, because they are summed across threads while the total is wall-clock —
this matters for reading the monthly result below.

Timings are machine-specific. What should travel to another machine are the
**ratios**, the **plans**, and the **byte counts**: the Parquet column sizes
here agree with a run on different hardware under DuckDB 2.0.1 to within 0.2%,
and two columns were byte-identical.

## Headline findings

- **The report moves, and the margin is not close.** 183.2× on the dashboard
  aggregate and 105.8× on the monthly report, over 2,000,000 rows, against a
  Parquet file 48× smaller than the database it was copied from.
- **The speedup is bytes, not cleverness.** The aggregate needs four of seven
  columns — 112.1 kB of a 1,957.2 kB file, with 94.3% never touched — against
  112.69 MB that SQLite must pass over to reach the same values. Roughly 981×
  less data moved for an identical answer. `job_id` alone is 1.6 MB of that
  file, 80% of it, because two million distinct integers do not compress; the
  query skips it entirely, which a row store cannot do.
- **The grouping dominates, not the scan.** `HASH_GROUP_BY` at 0.08s against
  `TABLE_SCAN`'s 0.03s. Once the scan is compressed down to 112 kB, the
  arithmetic is the expensive part — the opposite of what the module's
  commentary predicts.
- **The monthly penalty the module predicts did not appear.** `strftime` runs
  once per row and is supposed to drag the monthly ratio well below the
  dashboard one. Here it cost 0.2 ms (11.2 ms against 11.4 ms). Per-row
  function work parallelises, and the thread-summed operator times in
  [`plan-output.txt`](./plan-output.txt) are the evidence: 0.11s of CPU inside
  0.03s of wall-clock. On a two-core machine the same script showed the
  predicted drop, from 18.8 ms to 55.0 ms.
- **DuckDB loses the other workload by more than it won this one.** Single-row
  inserts: 0.8 ms against 312.0 ms. `executemany` buys 1.3× — not the roughly
  3× the module expects — and leaves it 614× behind. The 183× win and the 614×
  loss are the same afternoon on the same two engines.
- **Compression is free here.** zstd takes the file from 2,322,060 to 1,367,276
  bytes, 41.1% smaller, and the dashboard query runs in 9.8 ms against 10.9 ms —
  no slower. The trade only bites when the file stops fitting in memory.

## Status

Tasks 1–6 complete and reproducible from a clean clone. Core homework complete:
the zstd copy is priced and the refresh paragraph is in the memo.

Not done, and listed rather than hidden: the ◇ intense-track `refresh.py` with
a `--check` flag, stretchers S1 (DuckDB reading JSON) and S2 (row-group
statistics on a sorted copy), and the `date_trunc` variant that would confirm
the `strftime` finding above rather than inferring it from thread times.
