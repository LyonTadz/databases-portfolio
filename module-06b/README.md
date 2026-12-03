# Module 6b — Polyglot Persistence & the Decision

[← Portfolio home](../README.md) · [Module 6a](../module-06a/README.md) · [Course module](https://github.com/iotempire/iotempire-teaching/blob/main/full-classes/hsbi-databases-10d/modules/06b-polyglot-persistence.md) · [Syllabus](https://github.com/iotempire/iotempire-teaching/blob/main/full-classes/hsbi-databases-10d/syllabus.md)

**Session 7.** The second half of the old *NoSQL / ACID vs. BASE / CAP* chapter,
taught as a decision rather than a tour. Module 6a moved the report to Parquet
and made it ~180× faster; this studio tests the boundary of the local-first
default, picks a shape for the two workloads that are "not a table", and writes
the one page that says which engine gets which job.

The arc is **boundary → shape → decision**, and the decision record is the spine:
[`decision-record.md`](./decision-record.md) is the deliverable, and everything
else in this folder is a cell in it.

## 🎯 Learning Goals

By the end of this module, I can:

1. Store **semi-structured data (JSON)** in SQLite and query it with
   `json_extract`/`json_each` and an **expression index**.
2. Implement and evaluate a **key-value access pattern** against SQLite.
3. Explain **ACID vs. BASE** and the **CAP theorem** in terms of the systems I
   actually ran.
4. Choose an engine per workload and **defend the choice with a measurement**.
5. Say what changes — and what gets harder — when the same data lives on a
   **server**.

### Where each goal is proven

| Goal | Evidence |
|---|---|
| 1 — JSON, `json_each`, expression index | [`json_bench.py`](./json_bench.py) · [`json-bench-output.txt`](./json-bench-output.txt) give the required plan pair: `SEARCH device USING INDEX ix_device_vendor` against `SCAN device`. [`json_deeper.py`](./json_deeper.py) · [`json-deeper-output.txt`](./json-deeper-output.txt) establish *why* across seven spellings at 50,000 rows — the match is **syntactic**, so a quoted path (`'$."vendor"'`) misses the index with the same function and the same meaning. Write-up in [`json-notes.md`](./json-notes.md) |
| 2 — key-value access pattern | [`kv_compare.py`](./kv_compare.py) · [`kv-compare-output.txt`](./kv-compare-output.txt) — the four numbers: `shelve` set **2.934 s** / get **0.126 s**, SQLite set **0.032 s** / get **0.094 s**. [`kv_deeper.py`](./kv_deeper.py) · [`kv-deeper-output.txt`](./kv-deeper-output.txt) decompose the 92× into journal mode and commit boundary after proving `shelve`'s backend here *is* SQLite. Write-up in [`kv-notes.md`](./kv-notes.md) |
| 3 — ACID, BASE, CAP as run | [`observations.md`](./observations.md) §*ACID, BASE and CAP in the systems I actually ran* — each guarantee against my own output: atomicity held while 169 increments vanished, isolation was the one that changed, durability survived a real process stop, and neither engine ever faced CAP because neither was distributed |
| 4 — engine per workload, defended | [`decision-record.md`](./decision-record.md) — five rows, every cell carrying a measurement from Modules 1, 4, 5, 6a or 6b, plus the "only one engine" line and prepared answers to the four defence questions |
| 5 — what a server changes | [`observations.md`](./observations.md) — the three observations, from [`boundary_pg.py`](./boundary_pg.py) · [`boundary-pg-output.txt`](./boundary-pg-output.txt) (a server I started myself), [`boundary_sqlite.py`](./boundary_sqlite.py) · [`boundary-sqlite-output.txt`](./boundary-sqlite-output.txt) (the embedded control), and [`server_loss.py`](./server_loss.py) · [`server-loss-output.txt`](./server-loss-output.txt) (a captured 10-second outage) |

## The scenario

6a solved the month-end report for **Lea Winter**. The rest of the plant is still
local, still relational, and still undecided, and two people want something that
is "not a table":

**Anke Reuter** maintains the machine records. Every vendor update brings a field
she did not know about — a calibration date here, a firmware string there — and
every new field has meant a schema migration and a maintenance window. *"I don't
need a schema for fields I don't know yet."*

**Yasmin Kaya** has the other end. The dashboard remembers who logged in and
which filter they used last: one key in, one value out, nothing else. *"Do we
really run that through a relational engine?"*

Both say "not a table", and the module's question is whether that makes them the
same problem. It does not — one is a document with paths worth indexing and a
join worth keeping, the other is a pure key lookup that stops being one the first
time somebody asks a question across all of them.

And under both of those, the question the whole local-first course has been
deferring: **what actually changes when the database stops being a file and
becomes a process on another machine?**

## Contents

| File | What it holds |
|---|---|
| [`decision-record.md`](./decision-record.md) | **The deliverable.** Five workloads, five engines, a measurement in every cell, the "only one engine" answer, and the defence preparation |
| [`observations.md`](./observations.md) | Task 1 — the three observations (easier, harder, the failure mode an embedded database does not have), the ACID/BASE/CAP walk-through, the per-statement latency cost, and the dialect notes |
| [`boundary_pg.py`](./boundary_pg.py) · [`boundary-pg-output.txt`](./boundary-pg-output.txt) | Local vs remote against PostgreSQL: dialect, two writers, the lost update in four variants, `SERIALIZABLE`, and 2,000 round trips |
| [`boundary_sqlite.py`](./boundary_sqlite.py) · [`boundary-sqlite-output.txt`](./boundary-sqlite-output.txt) | The embedded control group — the module's two-writer fallback, the same lost-update test with no server, and what "losing the database" means for a file |
| [`server_loss.py`](./server_loss.py) · [`server-loss-output.txt`](./server-loss-output.txt) | Task 1 step 3 — one query per second across a real stop and restart of the database process |
| [`json-notes.md`](./json-notes.md) | Task 2 — the two plans, the one-sentence answer, the seven spellings, the silently-wrong operator, and whether Anke's and Yasmin's problems are the same |
| [`json_bench.py`](./json_bench.py) · [`json-bench-output.txt`](./json-bench-output.txt) | The module's script, unmodified apart from the path in its comment |
| [`json_deeper.py`](./json_deeper.py) · [`json-deeper-output.txt`](./json-deeper-output.txt) | Mine — index matching, the cost of the miss, the `->` trap, storage against a wide table, and the join a document store would have given up |
| [`kv-notes.md`](./kv-notes.md) | Homework — the four numbers, which engine I would ship, and the one thing SQLite can do that `shelve` cannot |
| [`kv_compare.py`](./kv_compare.py) · [`kv-compare-output.txt`](./kv-compare-output.txt) | The module's script, unmodified apart from the path in its comment |
| [`kv_deeper.py`](./kv_deeper.py) · [`kv-deeper-output.txt`](./kv-deeper-output.txt) | Mine — the backend proof, the write gap decomposed, the pickle cost, and the cross-session query both ways |
| [`project-ticket.md`](./project-ticket.md) | Homework — three candidates for Session 8, each with a person, a problem, a first query, a data source, and its weakest quality named |
| [`../Reflections/ref06b.md`](../Reflections/ref06b.md) | Logbook entry for this block |

## Rebuilding and reproducing

Four of the six scripts need nothing but Python:

```sh
uv run python module-06b/json_bench.py      # the module's plan pair
uv run python module-06b/json_deeper.py     # 50,000 rows, seven spellings
uv run python module-06b/kv_compare.py      # the four key-value numbers
uv run python module-06b/kv_deeper.py       # which backend, and why the gap
uv run python module-06b/boundary_sqlite.py # the embedded control group
```

The two PostgreSQL scripts need a server and a `machine` table. Against the class
server, take the host, port, pod database and password from the LMS credential
sheet:

```sh
PGHOST=<from the sheet> PGPORT=5432 PGDATABASE=podNN PGUSER=podNN \
PGPASSWORD=<pod password> uv run python module-06b/boundary_pg.py

PGHOST=<from the sheet> ... uv run python module-06b/server_loss.py 24 1
```

`boundary_pg.py` never runs `CREATE TABLE` — the table is pre-created, and the
script only reads it, inserts `machine_id` 2, and resets `parts_produced` between
steps. Without a reachable server it exits with a message rather than a stack
trace, and points at `boundary_sqlite.py`. `server_loss.py` is only interesting
while somebody with shell access stops the database process; on its own it prints
24 successful polls.

Nothing here depends on Module 5's or 6a's databases, so this folder rebuilds from
a clean clone on its own. Every `.db` file and every `shelve` file is generated
and gitignored.

> **`.gitignore`:** `shelve` picks its backend at runtime, so the filenames it
> writes are not predictable — one extensionless file here, or
> `sessions.bak`/`.dat`/`.dir` on a platform that falls back to `dbm.dumb`. The
> repository `.gitignore` needs `module-06b/sessions*`, because `*.db` catches
> none of them.

### ⚠︎ Which engines produced these numbers

**SQLite 3.53.1 under Python's `sqlite3` module, Python 3.13.18, PostgreSQL
16.15, on Linux.** Three things follow that matter for reading any number here:

**The server was mine, not the class server.** `hsbi-dbs.ulno.net` needs the LMS
credential sheet and a pod database, so I ran the whole Task 1 sequence against a
PostgreSQL 16.15 I started myself, seeded with the module's exact `machine` table
and a `pod01` role. That is also why step 3 exists at all — stopping the database
process is the instructor's job in class, and here I could do it. The class server
is PostgreSQL **17**; nothing I measured depends on a 17-only behaviour, but I
have not checked it there.

**Client and server were on one machine.** Every latency figure is therefore a
**floor**, not an estimate: 14× per statement over loopback, with campus Wi-Fi
still to be added on top.

**`shelve`'s backend here is `dbm.sqlite3`.** `dbm.gnu` and `dbm.ndbm` are not
built into this Python, so the "key-value store" in the module's benchmark is a
SQLite database holding pickled values — proved from the file's own header bytes
in [`kv-deeper-output.txt`](./kv-deeper-output.txt). macOS ships `dbm.ndbm`, so
the same script on my MacBook may well compare two engines instead of one, and
that is a *better* result than mine rather than a contradiction of it.

As in 6a: the timings are machine-specific, and what should travel to another
machine are the **ratios**, the **plans** and the **row counts**. The plan pair
in particular is a planner rule, not a timing, and should be identical anywhere.

## Headline findings

- **The expression index matches text, not meaning.** The module frames the
  lesson as "`->>` loses the index". The rule is broader and worse:
  `json_extract(meta, '$."vendor"')` — same function, same argument, same 16,667
  rows — also misses, while `JSON_EXTRACT` in capitals and with stray whitespace
  both still hit. Function-name case and whitespace are normalised; a different
  operator or a different path *literal* is a different expression.
- **One character turns a slow query into a wrong one.** `meta -> '$.vendor' =
  'Fanuc'` returns **0 rows**, because `->` yields a JSON value that still carries
  its quotes. No error, no warning, an empty result that reads as *no devices from
  this vendor*. A missed index gets reported for being slow; an empty answer gets
  believed.
- **The flexible column is nearly free when indexed, and 32× worse when not.**
  0.58 ms indexed against 0.47 ms for a real indexed column — **1.2×**, and that
  gap is JSON parsing rather than a missing index. Unindexed: 18.71 ms. The
  decision is the index, not the JSON.
- **The key-value benchmark compares SQLite to SQLite.** `shelve` chose
  `dbm.sqlite3`, and the file begins `SQLite format 3`. The 92× write gap
  decomposes cleanly: WAL vs rollback journal is **5.8×**, and matched on journal
  mode the two are within **6%** — because they are the same code. What is left
  is the commit boundary, **87×**, and `shelve` has no transaction API to batch
  with. An API limit, not a storage one.
- **The server queues the writer that SQLite refuses.** Writer B blocked 1.30 s
  and then succeeded with no error and no retry code; SQLite returns `database is
  locked` after its timeout in **both** journal modes, so WAL buys concurrent
  readers and not a second writer.
- **And it hands back a bug SQLite forbids.** Read-modify-write across 8 writers
  lost **169 of 200** increments (84.5%) with every transaction committing and
  nothing raising. The identical code against a local file loses **nothing**,
  because `BEGIN IMMEDIATE` takes the write lock before the read — the
  single-writer limit I have heard described as a weakness for six sessions is
  what makes the race unreachable. `SERIALIZABLE` fixes it at **817** retries for
  200 commits.
- **Losing the server is a failure mode with no embedded equivalent.** Ten
  consecutive failed polls over ~10 s, hitting every client at once, with nothing
  in SQL able to help and recovery by `systemctl start`. The nearest local
  equivalent is the opposite shape: with the file renamed out from under a live
  connection the **open handle keeps reading** and only new connections fail.
- **The report is the only row that justifies a second engine.** 183× on the
  dashboard aggregate in 6a and 614× *against* DuckDB on single-row inserts in the
  same afternoon. Four of the five decision rows are SQLite; the fifth is a
  requirement nobody at Kortmann has stated yet.

## Status

Tasks 1–3 complete and reproducible from a clean clone, with the session-state
row of the decision record carrying **my own numbers rather than `reference`**.
Homework complete: the key-value benchmark is run and decomposed, the project
ticket has three candidates, and the reflection is written.

Not done, and listed rather than hidden:

- **The class server.** Everything in Task 1 ran against a PostgreSQL I started
  myself. The two-browser write, the pgweb connection form, and the instructor's
  projected `psql` lock demo are session work, and
  [`observations.md`](./observations.md) has a marked line waiting for the host,
  the pod database, and whether the wait matched.
- **The peer defence.** [`decision-record.md`](./decision-record.md) has the four
  listening-pod questions answered and the *changed row* section deliberately
  empty — the module gives the defending pod the right to change one row after
  the conversation and says the change is the learning. Filling that in without
  the other pod in the room would be inventing the conversation.
- **A real crash test for the ingest row.** That row's "crash must not lose rows"
  rests on SQLite's transactional commit and the Module 4 double-run count, not
  on a power-cut test I ran. Named as the second-weakest cell in the defence prep.
- **`json_each` over an unindexed path at scale.** The calibration query scans at
  19.0 ms on 50,000 rows; I did not build the second expression index and measure
  what it buys, which is the obvious next measurement and the one that would price
  "one index per path" properly.
