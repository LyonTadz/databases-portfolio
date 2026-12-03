# Homework — the key-value benchmark

**Evidence:** [`kv-compare-output.txt`](./kv-compare-output.txt) ·
[`kv-deeper-output.txt`](./kv-deeper-output.txt) ·
scripts [`kv_compare.py`](./kv_compare.py) (the module's, unmodified) ·
[`kv_deeper.py`](./kv_deeper.py) (mine)

## The four numbers

20,000 sessions, set then get, as the module's script reports them:

```
shelve  set=   2.934s get=   0.126s
sqlite  set=   0.032s get=   0.094s
```

| | set | get |
|---|---|---|
| `shelve` | **2.934 s** | **0.126 s** |
| SQLite | **0.032 s** | **0.094 s** |
| ratio | shelve **92×** slower | shelve 1.34× slower |

Writes lose badly, reads are a near-tie — which is what the instructor notes
predict, and the reason I am asked to report orders of magnitude rather than
decimals. The order of magnitude is **two** on writes and **zero** on reads: an
earlier run of the same script gave 0.101 s against 0.094 s on the read, so the
read gap is run-to-run noise in a way the write gap is not.

## The reason is not the one the module expects

The module warns that `shelve`'s backend differs between platforms. On this
machine that warning is the whole story, so I checked which backend it picked
before interpreting anything ([`kv_deeper.py`](./kv_deeper.py), step 1):

```
python                3.13.18
dbm backends present  dbm.sqlite3, dbm.dumb
shelve chose          dbm.sqlite3

file                  sessions_deep
first 16 bytes        b'SQLite format 3\x00'
schema                CREATE TABLE Dict ( key BLOB UNIQUE NOT NULL, value BLOB NOT NULL )
stored value          b'\x80\x04\x95\x18...\x8c\x14user-0:filter=city:0\x94.'
unpickled             'user-0:filter=city:0'
```

**The key-value store is a SQLite database.** `dbm.gnu` and `dbm.ndbm` are not
built into this Python, so `shelve` fell through to `dbm.sqlite3`, which is a
table of two `BLOB` columns with a `UNIQUE` index holding pickled Python objects.
Both columns of the benchmark are the same engine, so whatever the 92× is
measuring, it is not a storage engine.

So I decomposed it (step 2):

Median of three interleaved runs, with the spread, because the per-commit arms
move by a few percent between runs:

| 20,000 writes | median | writes/s | range |
|---|---|---|---|
| `shelve` (WAL, one commit per key) | 3.098 s | 6,455 | 3.035–3.173 |
| SQLite, one commit per row, `journal_mode=delete` | **16.982 s** | 1,178 | 16.679–17.443 |
| SQLite, one commit per row, `journal_mode=wal` | 2.928 s | 6,831 | 2.738–2.945 |
| SQLite, one transaction | **0.034 s** | 593,815 | 0.033–0.069 |

- rollback-journal vs WAL, per-row: **5.8×**
- `shelve` vs SQLite at the **same** journal mode and commit boundary: **1.06×**
- per-row WAL vs one transaction: **87×**

Two variables, neither of them the engine. `dbm.sqlite3` sets
`PRAGMA journal_mode = wal`, which is why naive per-row SQLite is the *slowest*
line on the board — slower than `shelve` by 5.5×, writing a journal file per
commit. Matched on journal mode, the two land within 6% of each other, because
they are the same code. What is left is the commit boundary, and that is the 87×:
**`shelve` has no transaction API, so a dict assignment is a commit, and 20,000
of them cannot be batched.** The 92× headline is an API limit, not a storage one.

Serialisation is not the story either (step 3): pickling 20,000 values takes
12.3 ms and unpickling 4.2 ms, against seconds in the table above. What the
pickle buys is `db[k] = anything_picklable`; what it costs is that the value is
opaque to the database, which is the next section.

## Which would I ship for dashboard sessions, and why?

**SQLite.** The key lookup is a near-tie — and the direction it misses in is
`shelve`'s, not SQLite's — so the key-value store's one selling point does not
show up in the measurement. The write path is two orders of magnitude
faster at the same durability, and I do not have to add an engine, a file format,
or a backup path to the system.

The honest version of the case *for* `shelve` is simplicity — a dict is less to
learn than a schema — and that case got weaker the moment I read the file header,
because the simplicity is a Python API over the database I already have. Measured
on this machine, choosing `shelve` means choosing SQLite with no `WHERE`, no
`GROUP BY`, no index, no transaction, and a value only Python can read, in
exchange for not typing `CREATE TABLE`. The session table sits next to `machine`
and `device` in a file I am already backing up.

One caveat I cannot measure away: on a machine where `dbm.gnu` *is* built in,
`shelve` is a real GDBM file and this comparison is between two engines rather
than one. The numbers would change; the argument would not, because it rests on
the second question below rather than on speed.

## Name one thing SQLite can do that `shelve` cannot

> "How many users filtered by city last week?"

```sql
SELECT substr(v, instr(v, 'city:') + 5) AS city, COUNT(*) AS n
FROM session GROUP BY city ORDER BY city
```

Both routes agree — `[('0', 5000), ('1', 5000), ('2', 5000), ('3', 5000)]` — and
that is the point, because only one of them is a query (step 4):

| | time |
|---|---|
| one SQL statement | **5.6 ms** |
| every key, unpickled and counted in Python | **92.7 ms** (16×) |
| one city, once an expression index exists | **0.184 ms** |
| one session by key | **0.004 ms** |

`shelve` *can* answer it, but only by reading all 20,000 values and doing the work
in application code: no `WHERE` to push the filter down, no `GROUP BY`, no index
to build, and no way to ask without touching every record. The 16× is the part
that shows up in a benchmark; the 0.184 ms line is the part that matters, because
**an index is a thing SQLite can be told to build for a question nobody
anticipated, and `shelve` has nowhere to put one.**

That is the whole asymmetry. Both stores do the lookup Yasmin asked for equally
well. The relational engine also answers the question she has not asked yet, and
the key-value store makes that question a Python script and a full scan forever.

## On disk, and the `.gitignore` trap

| | bytes |
|---|---|
| `shelve` file(s) | 1,605,632 |
| SQLite | 1,302,528 |

1.23×, from the pickle framing (718,000 B of pickles against 418,000 B of the
same text — **1.72×** on the values alone, diluted by the keys and the index). Worth noting for the commit: on this machine `shelve` wrote **one**
file with no extension, so `*.db` in my `.gitignore` does not catch it, and on a
platform that picks `dbm.dumb` it would have written `sessions.bak`,
`sessions.dat` and `sessions.dir` instead — three more misses. The module's
warning is right for a reason it does not give: the filenames depend on a backend
choice made at runtime. `module-06b/sessions*` is the line that covers all of
them, and it is in the repository `.gitignore`.

---

### ⚠︎ Which engine produced these numbers

Python **3.13.18**, SQLite **3.53.1**, `shelve` backed by **`dbm.sqlite3`**, on
Linux. The backend is the single most important fact about this benchmark and it
is printed at the top of [`kv-deeper-output.txt`](./kv-deeper-output.txt) for
exactly that reason.

<!-- TODO (Lyon): re-run both scripts on the Mac and check the backend line
     first. If your Python also reports dbm.sqlite3, these numbers should
     reproduce in shape. If it reports dbm.ndbm — which macOS does ship —
     then your shelve is a real key-value store, the set/get numbers will
     look different, and that is a better result than mine: you would be
     comparing two engines rather than one. Either way, replace the four
     numbers in the decision record's session-state row with yours and note
     which backend produced them. -->
