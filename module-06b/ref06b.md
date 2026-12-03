# Reflection 06b — The key-value store was SQLite the whole time

## Take-away

**What do you want to remember? What would be your advice to your past self?**

Check what you are actually comparing before you interpret the comparison. The
module hands you a benchmark of a key-value store against SQLite, and on this
machine `shelve` picked `dbm.sqlite3`, so the file it wrote begins with the bytes
`SQLite format 3` and holds a table of two BLOB columns. Both columns of the
benchmark were the same engine. I had already written half a paragraph explaining
why the key-value store lost on writes before I opened the file and found out
there was no key-value store.

The 92× was real and the explanation I was about to give for it was wrong, which
is the more useful shape of being wrong — a correct number with a fabricated
cause is much harder to catch than a bad number. What caught it was a habit from
6a: print the environment before printing the result. Advice to my past self: the
first line of a benchmark's output should say what it is measuring, not how fast
it was.

## What was good?

**Which measurement, circuit, or explanation worked well — and why?**

Taking the lost-update test off the slide and running it in both engines. The
instructor notes say the server serializes writes and does not fix application
logic, and I could have written that sentence down and moved on. Running it gave
me a number — 8 writers, 25 increments each, 200 expected, **31 arrived** — with
every transaction committed and nothing raising an error anywhere.

Then the part I did not see coming. I ran the identical code against a local
SQLite file expecting it to lose more, because SQLite is the one with the famous
limitation. It lost **nothing**. `BEGIN IMMEDIATE` takes the write lock before
the read, so the race is not reachable; the single-writer limit I have heard
described as a weakness since Module 1 is exactly what forbids the bug. Moving to
the server bought concurrency and handed back a class of error to defend against,
and I only know that because I ran the control group I did not think I needed.

The three fixes each come with their own price, which is what made it stick:
`SELECT FOR UPDATE` and an atomic `UPDATE` both give 200, and `SERIALIZABLE` also
gives 200 — at **817 serialization failures** for those 200 commits, roughly 4.1
rejected attempts per increment, every one of them something the application has
to catch and retry. The safest-sounding setting is the one that silently requires
you to have already written a retry loop.

## What was difficult?

**Where did you struggle? What was the root cause?**

Task 1 needs a server, and I did not have the one the task is written for. The
class server is behind a pgweb login and a per-pod password on the LMS, and the
whole point of the exercise is the moment the instructor stops the database
process while the room is connected — which nobody can do alone.

The root cause of the struggle was not access, it was that I nearly solved the
wrong problem. My first instinct was the module's documented fallback: run the
SQLite two-writer comparison, write the three observations from that, done. That
would have been defensible and it would have taught me almost nothing, because
the fallback demonstrates the *local* half of a lesson about the difference
between local and remote. There is no remote in it. So I started a PostgreSQL
16.15 myself, seeded the module's exact `machine` table, and ran the real
sequence — which also meant I could stop the database process, because on my own
box I am the person with shell access.

What that cost me is worth writing down: my client and server were on the same
machine over loopback, so **every latency number I have is a floor**, not a
measurement of a network. 14× per statement with no network in the path at all.
And the class server is PostgreSQL 17 against my 16.15. Neither undermines the
observations, but both belong in the file rather than in my head, and it took a
second pass to put the warnings at the top of each document instead of a footnote
at the bottom.

## Exploration and show stoppers

**Was there any good or fun "struggling" or exploration? Anything where you should reach out to peers or instructors?**

The best hour of the module was refusing to accept the module's framing of Task 2.
It says `->>` loses the index, shows two plans, and stops. That left me unable to
answer the obvious follow-up — *different how?* — so I wrote seven spellings of
the one question and ran them against 50,000 rows.

The rule turns out to be **syntactic**. `JSON_EXTRACT` in capitals hits the index.
`json_extract( meta , '$.vendor' )` with stray whitespace hits the index. And
`json_extract(meta, '$."vendor"')` — the same function, the same argument, the
same 16,667 rows, the path spelled with quotes inside it — **misses**. So the
module's lesson is one instance of something larger: the index matches a parsed
expression, and anything that parses differently misses, operator or not.

Then the one I actually want to show someone. `meta -> '$.vendor' = 'Fanuc'`
returns **0 rows**. Not slowly — wrongly, because `->` yields a JSON value whose
text still carries its quotes, so the comparison matches nothing. No error, no
warning, an empty result set that reads like a true answer: *no devices from that
vendor.* One character between `->` and `->>`. A slow query gets reported for
being slow; an empty one gets believed, and this is the mistake I would actually
expect to reach production unnoticed.

**What I would ask about.** Two things.

Whether anyone's `shelve` picked a real `dbm` rather than `dbm.sqlite3`. macOS
ships `dbm.ndbm`, so a pod on Macs may have genuinely benchmarked two engines
while I benchmarked one twice, and I would like to see those numbers — the write
gap should be a different number for a different reason, and that comparison
across the room is better evidence than either run alone.

And whether the quoted-path miss is stable across versions. It is reasonable
behaviour for a future SQLite to normalise `'$."vendor"'` and `'$.vendor'` to the
same expression, and if it did, the most surprising line in my table would
quietly stop being true.

**Not a show stopper but a gap:** the peer defence in Task 3 needs another pod in
the room. The record is filled and the four questions are answered, and the
"changed row" section is deliberately empty rather than invented, because the
module says the change *is* the learning and a conversation I made up would not
be one.

## How was the interaction with peers and instructors?

<!-- TODO (Lyon): yours to write — I was not there. Worth covering: who you
     paired with for the two-browser write in Task 1 (it needs two devices, so
     somebody lent you one or you lent them yours), which pod you swapped
     decision records with, and whether the TA picked up anything in the JSON
     discussion. The template also asks who you helped: if you explained the
     `->` vs `->>` result to anyone, that counts and is worth naming. -->

## How did you verify AI suggestions?

**What did you ask an AI, and how did you check the answer against a datasheet, a measurement, a packet capture, or a live test? Where was it wrong?**

Four places, and the pattern is the same one as 6a: the checkable artefact was
the output, never the explanation.

**First, the explanation I was about to accept about `shelve`.** The reasoning
offered was the standard one — a key-value store is a simple hash on disk, SQLite
carries B-tree and transaction overhead, hence the write gap. Plausible, matches
the module's framing, and testable in one line: `dbm.whichdb()` reported
`dbm.sqlite3`, and the file's first sixteen bytes are `SQLite format 3\x00`. The
premise was false. The fix was to decompose the gap instead of explaining it:
rollback journal against WAL is 5.8×, and **matched** on journal mode the two are
within 6% of each other, because they are the same code. What is actually left is
the commit boundary — 87× — and `shelve` has no transaction API, so a dict
assignment is a commit and 20,000 of them cannot be batched. An API limit, not a
storage one, and nothing in the original explanation survived.

**Second, a narrative that stopped matching its own numbers.** I had written that
matched commit boundaries put the two engines "within a small factor", and the
run then showed naive per-row SQLite at 17.0 s against `shelve`'s 3.10 s — SQLite
**slower by 5.5×**, the worst line on the board. The sentence was written before
that case existed and had quietly become false. Reading `dbm.sqlite3`'s source
explained it (`PRAGMA journal_mode = wal`), and the honest fix was a fourth
variant, per-row commits *in WAL*, which landed at 2.93 s next to `shelve`'s
3.10 s and made the decomposition airtight. The lesson is that a conclusion
written before the last experiment is a hypothesis wearing a conclusion's
clothes.

**Third, the SQLite lost-update result, which I did not believe.** Zero lost out
of 200 was the opposite of my prediction, and my first assumption was that my
test was broken — that the threads were not actually overlapping. Checking it
meant reading what `BEGIN IMMEDIATE` does rather than trusting the number: it
acquires the write lock at the start of the transaction, so the read happens
inside the lock. The zero is real and it is the whole finding. Worth noting that
the number alone would have been indistinguishable from a bug in my own harness,
and the thing that separated them was a mechanism I could name.

**Fourth, my own prediction about the server, which was the worst of the four.**
Asked beforehand what two writers to one row would do, I said the second would
get an error, by analogy with `database is locked`. It waited 1.30 s and then
succeeded with no error and no retry code. I had generalised from the one engine
I know to engines in general, which is the same mistake as 6a, where I predicted
2–5× for a columnar scan and got 183×. Both times the error was in an assumption
I did not know I was holding, and both times the only thing that surfaced it was
running the control group.

<!-- TODO (Lyon): this reflection is written in first person from the runs in
     module-06b/, which I did on a Linux box rather than your MacBook. Before you
     submit it, read it through and make the voice yours — and in particular,
     the "what I would ask about" items are only honest if you actually intend
     to ask them. The two sections to change after the session are the peers one
     above and anything the defence turns up. -->
