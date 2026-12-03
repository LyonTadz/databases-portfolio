# Task 2 — the shape: JSON in SQLite

**Evidence:** [`json-bench-output.txt`](./json-bench-output.txt) ·
[`json-deeper-output.txt`](./json-deeper-output.txt) ·
scripts [`json_bench.py`](./json_bench.py) (the module's, unmodified) ·
[`json_deeper.py`](./json_deeper.py) (mine)

## The two plans (Task 2 step 1)

Same question, same 1,000-row table, same 333-row answer:

```
-- index the path you filter on, then prove it
[(3, 0, 61, 'SEARCH device USING INDEX ix_device_vendor (<expr>=?)')]
-- now break it: the shorthand is a different expression
[(2, 0, 216, 'SCAN device')]
```

### Why `->>` loses the index, in one sentence

**SQLite matches an expression index by comparing the parsed expression, not the
value it computes, so `meta ->> 'vendor'` is a different expression from the
`json_extract(meta, '$.vendor')` the index was built on and cannot use it — even
though the two provably return the same 333 rows.**

## What the module leaves out, and what I found instead

The module stops at the plan pair, which left me unable to answer the obvious
follow-up: *different how?* So I ran seven spellings of the one question against
50,000 rows ([`json_deeper.py`](./json_deeper.py), step 1):

| Spelling | Rows | Plan |
|---|---|---|
| `json_extract(meta, '$.vendor')` | 16,667 | `SEARCH … USING INDEX ix_device_vendor` |
| `meta ->> 'vendor'` | 16,667 | `SCAN device` |
| `meta ->> '$.vendor'` | 16,667 | `SCAN device` |
| `meta -> '$.vendor'` | **0** | `SCAN device` |
| `json_extract(meta, '$."vendor"')` | 16,667 | `SCAN device` |
| `JSON_EXTRACT(meta, '$.vendor')` | 16,667 | `SEARCH … USING INDEX ix_device_vendor` |
| `json_extract( meta , '$.vendor' )` | 16,667 | `SEARCH … USING INDEX ix_device_vendor` |

**The rule is syntactic.** Function-name case and whitespace are normalised away,
so rows 6 and 7 still match the index. A different operator (rows 2–4) or a
different *path literal* (row 5) is a different expression. Row 5 is the one that
settles it: same function, same argument, same semantics, the path spelled
`'$."vendor"'` instead of `'$.vendor'` — and the index is gone. So the module's
framing, that the problem is the `->>` shorthand, is one case of a broader rule:
the index matches a piece of *text*, and anything that parses differently misses.

Row 3 is the other half of the correction. `meta ->> '$.vendor'` uses the exact
path string the index was built on and still scans, so it is not the argument
that differs — it is the operator.

## Row 4 is worse than a missed index

`meta -> '$.vendor' = 'Fanuc'` returns **0 rows**. Not slowly — wrongly.

```
json_extract(meta,'$.vendor')  ->  'Arburg'     typeof text
meta ->> '$.vendor'            ->  'Arburg'
meta ->  '$.vendor'            ->  '"Arburg"'   typeof text

->> '$.vendor' = 'Fanuc'       ->  16,667 rows
->  '$.vendor' = 'Fanuc'       ->       0 rows
->  '$.vendor' = '"Fanuc"'     ->  16,667 rows
```

`->` returns a **JSON** value, so the text it yields still carries its quotes, and
comparing it to a bare string matches nothing. No error, no warning, an empty
result set that reads like a true answer: *no devices from this vendor.* One
character between `->` and `->>`, and the missed index is the lesser of the two
failures by a long way. This is the one I would actually expect to ship to
production unnoticed, because a slow query gets reported and an empty one gets
believed.

## What the middle path costs (step 2)

50,000 rows, median of seven runs:

| Query | Median |
|---|---|
| `json_extract(…)`, uses the index | **0.58 ms** |
| `meta ->> 'vendor'`, scans | **18.71 ms** |
| a plain indexed `vendor` column | **0.47 ms** |

The missed index costs **32×**. The JSON path against a real indexed column costs
**1.2×** — and since both of those hit an index, that 0.11 ms gap is the price of
parsing JSON to build the key, not a missing index. **The flexible column is
within a quarter of a real column when it is indexed, and 32× worse when it is
not**, which makes the index the decision and the JSON almost free.

## Storage, typing, and the constraint

| | table | + index | total |
|---|---|---|---|
| `device` (JSON) | 3,428,352 B | 724,992 B | **4,153,344 B** |
| `device_wide` (columns) | 2,023,424 B | 724,992 B | **2,748,416 B** |

**1.51×**, because every row repeats every key name as text. What the wide table
pays instead: of 50,000 rows `calibrated` is `NULL` in 37,500, `nozzle_mm` in
45,000, and the two columns I added for the *next* vendor are `NULL` in all
50,000. That is the trade in one pair of numbers — 1.5× the bytes, or a migration
and a maintenance window every time Anke gets a new field.

The typing hole is real and quieter than I expected. `STRICT` types the column as
`TEXT` and `json_valid()` promises the text parses; neither says anything about a
value *inside* the document. One row inserted with `"firmware":4.2` instead of
`"firmware":"4.2"` is stored without complaint, and `typeof()` across the column
then reports `{'text': 50000, 'real': 1}`. A wide table would have refused it, or
coerced it, and either way I would have known.

The constraint does do its one job: `INSERT … 'not json'` →
`IntegrityError: CHECK constraint failed: json_valid(meta)`. That is Module 4's
idea applied to a column whose shape I do not know yet, and it is the honest
limit of what a constraint can promise here — *this parses*, not *this is right*.

## The query a separate document store would have given up (step 3)

> "which devices at this site are due for calibration?"

```
SELECT s.name AS site, COUNT(*) AS due
FROM device d JOIN site s ON s.site_id = d.site_id
WHERE json_extract(d.meta, '$.calibrated') < '2026-06-01'
GROUP BY s.name ORDER BY due DESC
```

19.0 ms, and the plan is `SCAN d` + `SEARCH s USING INTEGER PRIMARY KEY` —
because the index is on `'$.vendor'`, not `'$.calibrated'`. **An expression index
is per path**, so every path worth filtering on is a decision somebody has to
make and write down, and the flexible column quietly accumulates a list of
indexes that is itself a schema.

`json_each` then answers the question a document store cannot answer without
reading everything, and a wide table answers only by listing columns:

```
vendor          50,000
firmware        50,000
calibrated      12,500
nozzle_mm        5,000
```

That is the key inventory across every document, as one query. The `JOIN site`
sitting next to the JSON filter is the thing I would have paid for if the
documents lived in their own engine: a round trip and application-side
stitching, for a join that costs nothing here.

## Are Anke's metadata and Yasmin's session state the same problem? (step 3)

**No.** Both are labelled "not a table", and that is all they share.

Anke's vendor metadata is a **document with queryable paths**: the fields are
unknown in advance, but they get filtered, grouped and joined to `machine` once
they exist — "which Siemens devices at Gütersloh are due for calibration" is a
real question that needs both the document and the relational row. JSON in SQLite
with `json_valid` and one expression index per filtered path is the shape that
fits, and the 1.2× against a real column is what it costs.

Yasmin's session state is a **pure key lookup**: one key in, one opaque value out,
and the value's contents are the application's business. It has no paths worth
indexing because nothing filters on them — until somebody asks "how many users
filtered by city last week", which is exactly the question that turns it back into
a table. That is the key-value benchmark, and it is in
[`kv-notes.md`](./kv-notes.md).

Same label, different shape: one needs the document *and* the join, the other
needs neither until the day it needs both.

---

### ⚠︎ Which engine produced these numbers

SQLite **3.53.1** under Python's `sqlite3` module, Python 3.13.18, on Linux.
[`json_bench.py`](./json_bench.py) is the module's script unmodified apart from
the path in its comment; the plan pair it prints is the required evidence.
[`json_deeper.py`](./json_deeper.py) is mine and uses 50,000 rows rather than
1,000, which is why its timings are meaningful and the module's are not meant to
be. The instructor notes mention that a 3-row version still picked the index on
SQLite 3.54 "by planner accident" — at 50,000 rows the behaviour was stable
across every run.

<!-- TODO (Lyon): run both scripts on your Mac before the checkpoint. The plan
     pair should be identical — it is a planner rule, not a timing — but the
     32x and the 1.2x are machine-specific, and the row-5 result is the one
     worth re-checking on your SQLite version, since a quoted path matching
     the index would be a reasonable thing for a later release to fix. -->
