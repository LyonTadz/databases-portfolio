# Task 1 — three observations from the boundary

**Evidence:** [`boundary-pg-output.txt`](./boundary-pg-output.txt) ·
[`boundary-sqlite-output.txt`](./boundary-sqlite-output.txt) ·
[`server-loss-output.txt`](./server-loss-output.txt)

> ⚠︎ **Which server produced these numbers.** Not the class server. The pgweb
> URL at `hsbi-dbs.ulno.net` needs the LMS credential sheet and a pod database,
> so I ran the same sequence against **PostgreSQL 16.15 that I started myself**,
> with a `pod01` role and database and the instructor's `machine` table seeded
> exactly as the module specifies — one row, `(1, 'guetersloh', 0)`. Being
> `root` on the box is why I could do step 3 at all: stopping the database
> process is the instructor's job in class, and here I could stop it myself.
>
> Two consequences for reading the numbers. The client and the server were on
> the same machine over loopback, so **every latency figure here is a floor** —
> campus Wi-Fi only adds to it. And the class server is PostgreSQL **17**, one
> major version ahead of what I ran; nothing I measured depends on a 17-only
> behaviour, but I have not checked it there.

---

## 1. What got easier

**Two people can write at the same time and both writes land.** Writer A held
the row for 1.50 s; writer B issued the identical `UPDATE`, blocked for 1.30 s,
and then succeeded on its own with no error and no retry code. `parts_produced`
ended at 2, which is both increments.

SQLite will not do this. The same two-writer sequence against a local file ends
with `OperationalError: database is locked` for the second writer, after it has
spent its full one-second timeout retrying — and in **both** journal modes, so
WAL does not buy a second writer, it only buys concurrent *readers*. The two
engines serialize the same conflict and then disagree about what to do with the
loser: PostgreSQL queues it, SQLite refuses it. Queuing is the thing I did not
have before, and it is the whole argument for a server.

## 2. What got harder

**Correctness now depends on a transaction boundary I have to choose, and the
default choice is wrong.** Eight writers, 25 increments each, 200 expected:

| How the increment was written | Result | Lost |
|---|---|---|
| `SELECT` then `UPDATE … = value + 1` | **31** | 169 (84.5%) |
| `SELECT … FOR UPDATE` then `UPDATE` | 200 | 0 |
| `UPDATE … = parts_produced + 1` | 200 | 0 |
| read-modify-write at `SERIALIZABLE` | 200 | 0, after **817** retries |

Every transaction in row 1 committed. Nothing raised. 169 increments are gone
anyway, because each one read a number that another transaction had already
replaced by the time it was written back. **The server serialized the writes and
did not make my read-then-write pair atomic** — those are different promises, and
I had been reading "ACID" as if it were the second one.

What makes this a *harder* rather than merely new: the identical application bug
is **not reachable** in SQLite. Row 1 against a local file loses nothing
([`boundary-sqlite-output.txt`](./boundary-sqlite-output.txt), step 2), because
`BEGIN IMMEDIATE` takes the write lock before the read, and the single-writer
limit I have spent six sessions hearing about as a weakness is what forbids the
race. Moving to the server bought me concurrency and handed back a class of bug
to defend against.

Rows 2–4 are the three ways to ask for the guarantee explicitly, and each has a
price. `FOR UPDATE` is the one that matches what SQLite does for free.
`SERIALIZABLE` is the one that looks safest and costs the most: 817 serialization
failures for 200 successful commits, roughly 4.1 rejected attempts per increment,
every one of them something the application has to catch and retry. Correct
output, and only because the retry loop was already written.

## 3. The failure mode an embedded database does not have

**The database can be gone while my code is fine.** I polled one query per second
and stopped the server process at 7 s
([`server-loss-output.txt`](./server-loss-output.txt)):

```
    6.0s  parts_produced = 7
    7.0s  OperationalError: connection to server at "127.0.0.1", port 5432 failed:
          FATAL: the database system is shutting down
    8.0s  OperationalError: ... Connection refused  Is the server running on that host a
   ...    (ten consecutive failures)
   17.0s  parts_produced = 7
```

14 attempts succeeded, 10 failed, and the ten failures are one continuous outage
of about 10 s. There was nothing wrong with the query, the credentials, or the
client; there was nothing in SQL that could have helped; and the outage hit every
client in the room simultaneously, because there is only one database process and
it was not running.

An embedded database cannot produce that line. There is no process to stop and no
second party to be unreachable. Its failure modes are a file that is missing,
locked by another process, or on a full disk — and all three take down exactly one
user, the one holding the file. I checked the nearest equivalent
([`boundary-sqlite-output.txt`](./boundary-sqlite-output.txt), step 3): with the
database file renamed out from under a live connection, the **open handle keeps
reading** and only a *new* connection fails with `unable to open database file`.
A server outage is the opposite shape — every existing connection dies at once and
new ones are refused until somebody with shell access fixes it.

The two things worth keeping from the restart: the committed value was still 7
afterwards, which is the durability half of ACID doing its job across a process
crash, and the recovery needed `systemctl start` — an operations task, not a
database task. The new failure mode is not "the data is wrong", it is **"the data
is unreachable, and fixing that is somebody else's shell session."**

---

## What the server cost per statement

2,000 single-row primary-key lookups, the same row, the same query:

| | median | mean | total |
|---|---|---|---|
| PostgreSQL, loopback | **0.0591 ms** | 0.0641 ms | 0.128 s |
| SQLite, local file | **0.0042 ms** | 0.0045 ms | 0.009 s |

**14× per statement with no network in the path at all** — both processes on one
machine, talking over loopback. The class server adds campus Wi-Fi on top of
this, and a round trip there is milliseconds rather than microseconds. For a
dashboard that issues one query this is invisible. For the Module 1 ingest
pattern — a row every 30 seconds per machine, each one its own statement — it is
a per-row tax that buys nothing, since there is only ever one writer.

This is the measurement behind the optional "concurrent users" row of the
decision record, and it points the same way as the rest of the module: the server
is worth its cost exactly when the requirement is *concurrent writers*, and
nothing else in Kortmann's four workloads is asking for that yet.

## ACID, BASE and CAP in the systems I actually ran

The debrief question is *which guarantee changed when the server stopped.* Going
through them against my own output rather than the definitions:

| | What I can point at |
|---|---|
| **Atomicity** | Held in both engines, and it is the one I was quietly misreading. Every transaction in the 169-lost run was atomic — each `SELECT`+`UPDATE` pair committed completely. Atomicity is per transaction, and I had drawn my transaction boundary in the wrong place, so "all or nothing" was true of the wrong unit of work |
| **Consistency** | Held: `machine_id` stayed unique and `NOT NULL` throughout, and the not-null violation on an `INSERT` without a `machine_id` is this guarantee refusing a write. It says nothing about `parts_produced` being *right* — no constraint was declared about that, so 31 is a consistent database with a wrong number in it |
| **Isolation** | This is the one that changed. PostgreSQL's default `READ COMMITTED` let each transaction read a value another had already superseded; `SERIALIZABLE` closed it, at 817 serialization failures for 200 commits. SQLite does not offer the choice — one writer means the strong behaviour is the only behaviour |
| **Durability** | Held across a real process stop. `parts_produced` was 7 before the server went down and 7 after it came back, with no application involvement at all |
| **BASE** | Nothing I ran was BASE, and that is worth stating. PostgreSQL did not answer stale during the outage — it refused to answer, for ten consecutive seconds. That is **CP** behaviour: when it could not serve correctly it served nothing. A BASE system would have answered me something old |
| **CAP** | Neither engine ever faced this choice, because neither was distributed. SQLite is a file, and my PostgreSQL was a single process; a single server is not a partition-tolerant system, it is a **single point of failure**, which is a different and more boring failure. The ten-second outage looked dramatic and was not CAP — it was one process being down |

**One sentence I would now defend:** *ACID is a bank transfer, BASE is a social
feed, CAP is the choice when the network breaks — and the one guarantee I lost
169 increments to was isolation, chosen by a default I had not read.*

## Dialect notes (Task 1 step 1)

The DML ported without a change. The DDL did not:

| | PostgreSQL 16.15 |
|---|---|
| `INSERT` with explicit `machine_id` | ok |
| `INSERT` without `machine_id` | `23502` not-null violation — `INTEGER PRIMARY KEY` is not a sequence |
| `CREATE TABLE … STRICT` (Module 4) | `syntax error at or near "STRICT"` |
| `PRAGMA foreign_keys = ON` | `syntax error at or near "PRAGMA"` |
| `… PRIMARY KEY AUTOINCREMENT` | `syntax error at or near "AUTOINCREMENT"` |

Three of those are things I have typed in every module since Module 1 without
thinking about them. `STRICT` and `PRAGMA` are SQLite's own, and the auto-filling
rowid I had been relying on is SQLite-specific too — PostgreSQL wants
`GENERATED … AS IDENTITY` or a `serial` column, declared up front. The portable
part of what I know is the `SELECT`/`INSERT`/`UPDATE`; the part that describes
the *shape* of the data is where the engines stop agreeing.

<!-- TODO (Lyon): when you run Task 1 on the class server in the session,
     append one line here: the host from the credential sheet, the pod
     database you were given, and whether the two-browser write showed the
     same wait you see in step 2 above. If the server was down and the
     instructor ran the SQLite fallback instead, say that — the three
     observations hold either way, and which one you saw is the honest
     detail. -->
