# Reflection 06a — The report that was never the database's fault

## Take-away

**What do you want to remember? What would be your advice to your past self?**

Run the scripts. The whole afternoon's work was reproducing numbers I could
have read off the module page, and reading them would have taught me nothing —
the two findings I actually care about are both places where my machine
disagreed with the page. Advice to my past self: a portfolio that documents
measurements you did not take is a portfolio you cannot defend, and the gap
shows up the moment someone asks a follow-up question.

## What was good?

**Which measurement, circuit, or explanation worked well — and why?**

The byte count. The timings tell you DuckDB won; they do not tell you why, and
"columnar is faster" is a slogan rather than an explanation. Reading the
per-column compressed sizes out of the Parquet footer turned it into
arithmetic: the query needs four of seven columns, 112.1 kB of a 1,957.2 kB
file, against the 112.69 MB SQLite has to pass over for the same answer. 981×
less data moved explains a 183× time ratio without any appeal to the engine
being clever. The detail that made it click was `job_id` — 1.6 MB on its own,
80% of the file, because two million distinct integers do not compress, and the
query skips it completely. A row store has no way to make that choice.

## What was difficult?

**Where did you struggle? What was the root cause?**

Not the databases — the environment. I had been editing my portfolio through
the GitHub website, so there was no clone on my laptop, no `normalize.db`, and
nothing to run anything against. The root cause was a wrong mental model: I
thought of the repository as the place my work lived, when it is only the place
my work is stored. GitHub cannot run Python. Several confusing failures came
out of that one misconception — pasting a Python file into zsh and getting
`parse error near ')'`, downloading scripts into a folder that looked right but
was not the repository, and running a script before the script it depends on
had produced its output.

## Exploration and show stoppers

**Was there any good or fun "struggling" or exploration? Anything where you should reach out to peers or instructors?**

The monthly result is the one I want to ask about. The module says the monthly
ratio should fall well below the dashboard one, because `strftime` runs once
per row and that per-row work comes to dominate DuckDB's scan. On my machine it
cost 0.2 ms — 11.2 ms against 11.4 ms — so the effect was absent. The
explanation I arrived at is in my own plan output: the per-operator times add up
to about 0.11s inside a 0.0301s query, because they are summed across threads
while the total is wall-clock. Per-row work parallelises, so on an eight-core
machine it nearly disappears. The same script on a two-core machine showed the
predicted drop, from 18.8 ms to 55.0 ms. I have not yet run the `date_trunc`
variant that would test this directly, and I would like to know whether other
pods on Apple-silicon machines also lost the effect — if so, the module's
commentary is really a statement about core count rather than about `strftime`.

## Interaction with peers and instructors

**Who did you work with, what did you learn from them, and what did you give back?**

[Your section — I don't know what happened in the Session 6 studio. Each task in
the module ends with a discussion with the nearest pod, so this is where those
go: who you compared numbers with, whose ratio differed from yours, what the
recap of Module 5 changed. The thread-count question above is worth asking a
neighbour directly.]

## How did you verify AI suggestions?

**What did you ask an AI, and how did you check the answer against a datasheet, a measurement, a packet capture, or a live test? Where was it wrong?**

Three places the answer I was given did not survive my machine.

First, the scripts themselves. The `prepare.py` I was handed pointed at a folder
called `Module05`, while my repository uses `module-05`. It did not crash — it
printed that the database was missing and exited cleanly, which looks
indistinguishable from success if you are not reading the output. The two
scripts after it then failed with errors about a missing CSV and a missing
table, neither of which named the real cause. Nothing caught this except
running it and reading what it actually said.

Second, the module's own reference numbers, which I treated the same way. The
`strftime` penalty did not appear at all. `executemany` was supposed to buy
roughly 3× on the DuckDB inserts; it bought 1.3×. Both are documented with my
numbers rather than quietly replaced by the expected ones.

Third, my own prediction, which was the worst of the three. Asked to guess the
dashboard ratio before running it, I said 2–5×, on the assumption that both
engines read the same bytes and DuckDB just loops faster. The measured answer
was 183×. The assumption was the error, not the arithmetic, and the byte count
is what showed me which assumption it was.

The pattern across all three: the checkable artefact is the output, not the
explanation. Row counts and a matching `SUM(part_price)` of 21,000,000.00 before
timing anything is what made the comparison trustworthy; everything else was
commentary until a number agreed with it.

## Help and extra work

**Who helped you, and was it valuable? Who did you help? Did you present, implement, make a PR, or fix something crucial for the class?**

[Your section. Worth recording here if it applies: I normalised the filenames
across modules 3, 4 and 5 so the README links resolve on GitHub — 239 links
that worked on a case-insensitive Mac were returning 404 on github.com. That is
a fix other people in the class almost certainly need too, and the script that
does it is reusable.]
