# Decision record — where each Kortmann workload lives

**Author:** Lyon Tadeo · **Pod:** <!-- TODO (Lyon): pod name/number --> ·
**Date:** <!-- TODO (Lyon): session date -->
**Engines considered:** SQLite 3.53.1 (embedded) · DuckDB 1.5.6 (Parquet) ·
PostgreSQL 16.15 (server) · `shelve`/`dbm.sqlite3` (key-value)

Every cell cites a measurement from this course. Where a number came from
somebody else's machine it says so.

| Workload | Engine | Why | Evidence | Cost accepted | What breaks if stale/missing? |
|---|---|---|---|---|---|
| **Month-end report** over two years | **Parquet + DuckDB** | A 2M-row scan is ~100–180× faster than operational SQLite, and the writer is never blocked | **6a:** dashboard 2,075.9 ms → 11.3 ms (**183×**); monthly 1,139.0 ms → 10.8 ms (**106×**). Parquet **2.32 MB** against a **112.69 MB** database; the query reads 112.1 kB of 1,957.2 kB, 94.3% skipped | A nightly export; one day of staleness; a second copy of the same facts | Rebuild the Parquet. The report must print the date of the copy it read, or it serves stale numbers as current |
| **Sensor/job ingest**, every 30 s, crash must not lose rows | **SQLite** (one file, embedded) | One writer is all the workload has. Commit is transactional, replay is idempotent, and no round trip is paid per row | **M4:** three identical runs of `ingest.py` leave `reading` at exactly **1,000 rows** (1,015 accepted − 15 via `DO UPDATE`). **M1:** 172,800 rows in a 10 MB file. **6a:** single-row insert 0.8 ms SQLite vs **312.0 ms** DuckDB. **6b:** a server costs **14×** per statement on loopback | One writer at a time. And the audit trigger fires on no-op `DO UPDATE`s: **2,030 of 2,045** audit rows record a change that did not happen | Nothing is lost — that is the point. The *audit* is what degrades, proportionally to replays, and a reading corrected across the alarm threshold still never alarms (M4 `triggers.md` §5) |
| **Vendor metadata** that gains fields | **SQLite JSON column** — `CHECK (json_valid(meta))` + one expression index per filtered path | The document sits next to the relational row, so the join to `site`/`machine` stays free, and a new vendor field needs no migration and no maintenance window | **6b:** indexed `json_extract` **0.58 ms** vs a real indexed column **0.47 ms** — only **1.2×**. Unindexed `->>` **18.71 ms** (**32×**). Storage **1.51×** the wide table, which in exchange has `calibrated` NULL in **37,500 of 50,000** rows | No column-level typing: one `"firmware":4.2` was stored silently, leaving `{'text': 50000, 'real': 1}` in one column. One index per path, each a decision | A filter on an *unindexed* path scans (**19.0 ms** for the calibration query). An undocumented key is invisible until `json_each` finds it. `->` instead of `->>` returns **0 rows** with no error |
| **Dashboard session state** | **SQLite** (same file, `session` table) | The key lookup is a tie, so the key-value store's only selling point does not appear; and the second question is a statement instead of a loop | **6b, my numbers, not `reference`:** `shelve` set **2.934 s** / get **0.126 s**; SQLite set **0.032 s** / get **0.094 s** — **92× on writes, a near-tie on reads**. Cross-session `GROUP BY` **5.6 ms** vs **92.7 ms** in Python; **0.184 ms** with an index | A schema instead of a dict. Sessions share the file's single writer | Sessions are reconstructible — a user logs in again. Stale rows need an expiry job, and that is the whole exposure |
| *(optional)* **Concurrent users** on the network | **PostgreSQL**, and only once concurrent *writers* are a stated requirement | It queues the second writer instead of refusing it. Nothing else in these five rows asks for that | **6b:** writer B blocked **1.30 s** then succeeded, where SQLite returns `database is locked` in **both** journal modes. Cost: **14×** per statement on loopback, before any Wi-Fi | Latency, credentials, operations, a single point of failure — and a bug class SQLite forbids: read-modify-write lost **169 of 200** increments (84.5%), fixed only by `FOR UPDATE`, an atomic `UPDATE`, or `SERIALIZABLE` at **817 retries** | Everyone at once. Ten consecutive failed polls over ~10 s when the process stopped, nothing in SQL able to help, and recovery was `systemctl start` — an operations task, not a database one |

## If Kortmann could run only one engine, which would it be — and what would break first?

**SQLite.** Four of the five rows are already SQLite, and the fifth is a
requirement nobody at Kortmann has actually stated yet. One file carries the
ingest, the metadata and the sessions; `json_valid` and an expression index give
the flexible column a real schema; and every number above that favours a
different engine favours it for *one* workload while costing more on the others —
DuckDB wins the report by 183× and loses the ingest by 614×, in the same
afternoon on the same two engines.

**What breaks first: the month-end report, and it breaks on Lea Winter's
calendar rather than on a benchmark.** Two years of `report_jobpart` is a 40-minute
query against the operational file, and it blocks the single writer for all 40
minutes — so the first thing to go is not correctness but the ingest, every month,
while controlling runs its numbers. That is the one row I would pay a second
engine for, and Parquet is the cheapest possible second engine: a 2.32 MB file and
a nightly `COPY`, with no server, no port and no credentials.

**Second to break: the concurrency ceiling**, if the dashboard ever gets writers
instead of readers. Today the dashboard reads and the machines write, so there is
exactly one writer and SQLite's limit is invisible. Put two people editing job
records at once and `database is locked` becomes a user-facing error with no
queue behind it — and the server that fixes it hands back the lost-update race in
exchange, which the ingest never had to defend against.

---

## Defence preparation

The four questions the listening pod asks, with what I would answer:

**"Which row has no measurement behind it?"**
The optional fifth row is the weakest, and deliberately so: I measured
PostgreSQL's *behaviour* (the wait, the lock, the outage, the lost update) but
the requirement it serves — concurrent writers at Kortmann — is a hypothesis, not
something anybody asked for. The second weakest is the ingest row's "crash must
not lose rows", which rests on SQLite's transactional commit and the Module 4
double-run count rather than on a crash test I ran. I did not pull the power on a
running ingest, and that is the honest gap.

**"Where does your choice duplicate data — and who updates it?"**
The report row, and only the report row. `report_history.parquet` is a second
copy of facts that live in the operational database, and nothing in the file says
how old it is. A nightly `COPY` after the last shift owns the update; the guard is
that the export logs its row count and `SUM(part_price)`, fails loudly on a
mismatch, and the report prints the copy's date. Month-end controlling can live
with a day-old figure and not with one of unknown age.

**"What breaks if two people write at the same time?"**
Today, nothing — there is one writer. If a second appears: SQLite returns
`database is locked` after its timeout rather than queuing, in both journal modes,
so the second writer gets an error and the application has to retry. What I would
*not* do is reach for the server as the fix without reading the lost-update table
first: PostgreSQL queued the writers and still lost 169 of 200 increments, because
serializing writes and making a read-then-write pair atomic are different
promises.

**"Why is this a database and not three spreadsheets?"**
Constraints, and the second question. A spreadsheet cannot refuse
`'not json'` in the metadata column, cannot keep `reading` at 1,000 rows across
three replays of the same file, and cannot answer "how many users filtered by
city" without somebody writing the loop by hand. Every row above has a cell for
what breaks when the data is wrong — that column is the argument.

### One row changed after the defence

<!-- TODO (Lyon): the module gives the defending pod the right to change ONE row
     after the conversation, and says the change is the learning rather than the
     original choice. I cannot fill this in — it needs the other pod in the
     room. After the defence, write here: which row changed, what the other pod
     said that moved it, and what you now think the original cell got wrong.
     If nothing changed, say that and say which question came closest. -->

**Changed row:**
**What the other pod said:**
**What I now think the original cell got wrong:**

---

### ⚠︎ Provenance of the numbers in this record

| Source | Machine |
|---|---|
| Module 1, 4, 5, 6a numbers | my MacBook Air (Apple silicon), SQLite 3.53.1, DuckDB 1.5.6 |
| Module 6b JSON and key-value numbers | Linux, SQLite 3.53.1, Python 3.13.18, `shelve` → `dbm.sqlite3` |
| Module 6b server numbers | **a local PostgreSQL 16.15 I started myself — not the class server.** Client and server on one machine over loopback, so every latency figure is a floor. The class server is PostgreSQL 17 |

Timings are machine-specific; the **ratios**, the **plans** and the **row counts**
are what should travel. See [`observations.md`](./observations.md),
[`json-notes.md`](./json-notes.md) and [`kv-notes.md`](./kv-notes.md) for the full
runs behind every cell.
