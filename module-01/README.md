# Module 1 — Introduction & Local-First Foundations

[← Portfolio home](../README.md) · [Course module](https://github.com/iotempire/iotempire-teaching/blob/main/full-classes/hsbi-databases-10d/modules/01-introduction-and-local-first.md) · [Module index](https://github.com/iotempire/iotempire-teaching/blob/main/full-classes/hsbi-databases-10d/modules/00-index.md) · [Syllabus](https://github.com/iotempire/iotempire-teaching/blob/main/full-classes/hsbi-databases-10d/syllabus.md)

## 🎯 Learning Goals

By the end of this module, I can:

1. Explain how this class works — the CBL/PBL philosophy, the portfolio-based **project work** assessment, and the "moving bar" of a first-time course. [`reflection.md`](./reflection.md)

   *The workbook gives this goal no artifact of its own, so it lands in the logbook: §3 is where my model of "a real database" changed, and §4 is where the course's verify-before-you-trust habit gets its first honest answer.*

2. Set up my personal GitHub portfolio from the course template, with a clean first commit and a `.gitignore` that keeps databases and secrets out of Git. [`../README.md`](../README.md) · [`../.gitignore`](../.gitignore)

   *Created from the template rather than forked — one clean initial commit, no upstream link. The ignore list covers `*.db`, `*.csv`, `*.parquet`, `.env` and `.venv/`, which is why no database file anywhere in this repo is committed and every module rebuilds from a script.*

3. Set up the entire toolchain reproducibly with **`uv`** — one fixed Python plus SQLite, DuckDB, Datasette, and more — and verify it. [`../uv-check.py`](../uv-check.py) · [`uv-check-output.txt`](./uv-check-output.txt)

   *Python 3.14.8 from the project `.venv`, with sqlite 3.53.1, duckdb 1.5.6, datasette 0.65.5, sqlite-utils 4.2.1, pydantic 2.14.1 and sqlalchemy 2.1.4 — printed rather than assumed.*

4. Explain — with a measurement, not a slide — the difference between an **embedded** database and a **client/server** database, and why most local apps should not run a server. [`queries.sql`](./queries.sql) · [`query-results.txt`](./query-results.txt) · [`db-stats.txt`](./db-stats.txt) · [`run-shell-tour.sh`](./run-shell-tour.sh) · [`shell-tour.txt`](./shell-tour.txt) · [`tour.sql`](./tour.sql)

   *172,800 rows out of a 10 MB file in 54 ms, 44 ms and 6 ms — no server, no port, no network hop. `run-shell-tour.sh` exists because `.output` silently drops `.timer`'s line while `tee` catches it, so these timings are captured rather than claimed.*

5. Load real rows into SQLite and query them from Python using **bound parameters**. [`generate_telemetry.py`](./generate_telemetry.py) · [`load_telemetry.py`](./load_telemetry.py) · [`query-results.txt`](./query-results.txt) · [`sql-island.md`](./sql-island.md)

   *`executemany("INSERT INTO readings VALUES (?, ?, ?, ?, ?)")` — parameters bound, never interpolated; 172,800 rows in, and 11,714 over-alarm readings counted back out. `sql-island.md` is where the DQL/DML vocabulary behind those queries was first used.*

6. Take a first LLM-generated query, run it, and begin the habit that defines this course: **verify before you trust**. **Not yet proven** — [`reflection.md`](./reflection.md) §4 · [`../module-03/llm-query.md`](../module-03/llm-query.md)

   *Task 7 (`llm-sql.md` — prompt, generated SQL, `EXPLAIN QUERY PLAN`, verification paragraph) is still outstanding, and the reflection says so rather than hiding it. The habit does appear here, in the `.output`/`.timer` claim tested both ways before being believed; the goal itself is met properly in Module 3.*

## What I plan to explore

A production line simulator was my first real project, and its data lived in
memory and vanished when the game closed. I want to find out what it would have
taken to persist that properly — and whether the "you don't need a server" claim
survives contact with a dataset bigger than a toy.

## Progress

| Task | Deliverable | Status |
|---|---|:---:|
| 1 | Pod, portfolio repo, this page | ✅ done (pod pending) |
| 2 | Commit history + interlinks | interlinks done, pod link pending |
| 3 | `uv` toolchain + `uv-check.py` output | ✅ done |
| 4 | `shell-tour.txt`, `tour.sql` | ✅ done |
| 5 | `sql-island.md` | ✅ done |
| 6 | `generate_telemetry.py`, `load_telemetry.py`, query results | ✅ done |
| 7 | `llm-sql.md` — prompt, SQL, query plan, verification | not started |
| — | `reflection.md` | ✅ done |

## Task 4 — most useful dot-command

I found `.mode column` most useful because the default pipe-separated output
(`cnc-01|1.2`) is unreadable the moment a query returns more than two columns.
And it turns out `.mode column` also switches headers on by itself, so one
command does the work I thought needed two.

## Task 6 - what would this cost in the cloud?

2 GB and two readers means the vendor’s stack is oversized, and then governance is the question of who owns a system that shouldn’t exist at this scale.

## Pod

- Me: [Lyon Andres Dabu Tadeo](../README.md)
- Pod mates: to be confirmed with the instructor
