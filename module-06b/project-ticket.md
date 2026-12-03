# Project ticket — three candidates for Session 8

The module asks for a named person and a first query rather than a technology,
and says three candidates are better than one. These are ordered by how well I
think they survive the catalogue's [ten
qualities](https://github.com/iotempire/iotempire-teaching/blob/main/full-classes/hsbi-databases-10d/modules/07-project-catalogue.md#4-does-your-project-pass),
best first, with the weak quality named in each rather than hidden.

I have no `Module01/story-seed.md` to bring forward — Session 1's seed is one of
the things that did not get written — so these are new.

---

## A. Production-line downtime: which station is actually costing the shift?

**The person.** The **shift supervisor** on an assembly line, at 06:10 on a
Monday, holding a maintenance budget that covers one station this month and a
list of eight that all "had a bad week".

**The problem.** Downtime gets written down per *event*, by whoever noticed, and
the decision needs it per *station per shift* — with the unexplained minutes
separated from the attributed ones. Today that reconciliation is done by hand in
a spreadsheet, which means it is done for the station somebody already suspects.
The decision the data changes: **which station gets the maintenance slot**, and
whether a stoppage pattern is the machine or the changeover procedure.

**The first query.**

> *Which station lost the most production minutes in the last seven days, and how
> many of those minutes have no downtime reason attached?*

Returns eight rows today — station, lost minutes, unexplained minutes, share of
the line's total — and the second column is the one that embarrasses the current
spreadsheet.

**The data source.** I already have the generator: the **production-line
simulator I built in Pygame in my first semester** writes exactly this event
stream, and rewriting its logging as a reproducible seeded generator is a few
hours rather than a new project. Eight stations on a 30-second tick over 90 days
is ~2.07M ticks plus a few thousand downtime events, which clears the 10⁵ bar
without a real export. If a real line's export turns up later it drops into the
same schema.

**Why it matters to me.** It is the Industrial Engineering half of my degree
pointed at the database half, and it is the only candidate here where I wrote the
data generator before the course started.

| Quality | Where it stands |
|---|---|
| Named and felt · consequential · computable · grounded | green — role, moment, budget decision, query with a shape, generator in hand |
| Scaled | green — ~2M ticks |
| Shared | green — technician needs the open events, planner needs next week's capacity, plant manager needs the weekly roll-up (and is the honest reason for an analytical copy) |
| Stateful | green — a downtime event moves open → acknowledged → resolved; a work order raised → assigned → closed |
| Risky | green — a duplicated downtime row double-counts the loss and sends the budget to the wrong station |
| Local or justified | green — shop-floor terminal, intermittent network; the manager's roll-up is the declared remote part |
| **Sliceable** | **the weak one** — "lost minutes per station" is tempting to build as the whole thing at once. The week-one slice has to be one station, one shift, one query, one page |

**Closest to Kortmann**, which is a feature and a risk: the course has already
taught me the ingest and the report for this shape, so the project has to add the
*states* rather than redo Modules 1 and 4.

---

## B. Campus makerspace: who has what, and what should we buy next?

Catalogue family 2.1, adapted to HSBI.

**The person.** The **front-desk staffer** at a campus workshop at 16:50, trying
to close up while two items are unreturned and one machine has a damage note
nobody assessed. And behind them the **lab manager**, who has to justify next
year's equipment order.

**The problem.** Certification, reservation, pickup and return live in three
places — a training list, a paper calendar, a signing-out sheet — so nobody can
answer who is holding what, and the purchase decision gets made from how busy a
machine *feels*. The decision the data changes: **which machine to buy, service,
or retire**, and whose access lapses.

**The first query.**

> *Which certified members have an item overdue right now, and which reservation
> is it blocking?*

Returns a short list today — member, item, days overdue, the reservation it
collides with — and it is the query that makes closing-up a two-minute job.

**The data source.** A booking or sign-out export if the workshop keeps one;
otherwise a generated usage log with realistic no-shows, late returns and a
seasonal exam-period dip. 10⁴ rows with joins rather than 10⁵, which the
catalogue allows.

**Why it matters to me.** It is the one candidate where I could put the thing in
front of a real person on campus and watch them not use it, which is the feedback
I actually want.

| Quality | Where it stands |
|---|---|
| Named and felt · consequential · computable | green |
| Shared · stateful | green — borrower, front desk, manager, treasurer; a reservation moves requested → confirmed → picked up → returned, and a damage report opens its own chain |
| Risky | green — a double-booked machine is a wasted trip; a missing return is money |
| Local or justified | green — front-desk laptop, offline by default |
| **Grounded + scaled** | **the weak pair** — I do not have the export, and I have not asked. Until I do, this is a generator project at 10⁴, which is the catalogue's floor rather than its target |

**Action before Session 8:** ask whether an export exists. That one answer moves
this from third place to first.

---

## C. Bielefeld basketball: is Saturday's squad legal and available?

Catalogue family 2.6.

**The person.** The **team manager** of an amateur club side on a Thursday night,
naming a squad for Saturday from a WhatsApp poll, a league eligibility rule, and
a hall slot that may have moved.

**The problem.** Availability, registration and eligibility are three different
facts held in three different places, and naming an ineligible player forfeits the
game. The decision the data changes: **who is on the sheet**, and whether to call
up from the second team.

**The first query.**

> *Which registered players are both eligible and available for the fixture on
> Saturday, and does the resulting squad satisfy the league's roster rules?*

Returns a squad list and a pass/fail today, which is exactly the thing currently
done from memory.

**The data source.** The availability poll plus the published league fixture
list; a seeded generator for a season of fixtures, polls and suspensions
otherwise.

**Why it matters to me.** I am looking for a club in Bielefeld, so this is the
problem I am about to be a data point in.

| Quality | Where it stands |
|---|---|
| Consequential · computable · stateful · risky | green — a forfeit is a hard consequence, and a fixture moves scheduled → polled → squad named → played → filed |
| Shared | green — manager, player, hall coordinator, league contact |
| **Named and felt** | **the weakest of the three candidates** — I cannot name the person, because I am not in a club yet. A role is not a name, and the catalogue is explicit that this is the difference between a project and a topic |
| **Scaled** | red without a generator — one club's season is hundreds of rows, not 10⁵ |

**Honest verdict:** the best *story* of the three and the worst *ticket*, and I
would rather say that than dress it up. It becomes real the week I join a club,
and not before.

---

## Which one I would bring

**A**, with **B** as the fallback if a real export turns up. A is the only
candidate where the data exists today, the stakes are a budget rather than a
feeling, and the 10⁵ bar is cleared by something I already wrote. The thing I
would need the team to hold me to is the slice: one station, one shift, one
query, one page in week one — because the quality A fails is the one that makes
projects not finish.

<!-- TODO (Lyon): two things only you can do before the kickoff.
     1. Candidate A's person is a role, not a name. If you know anyone on a line
        — a werkstudent job, a family contact, an IE lab partner — name them and
        A goes from strong to unarguable.
     2. Ask the campus workshop whether they keep a booking export. One email,
        and B's weak pair is fixed.
     Also worth saying out loud at the kickoff: A overlaps Kortmann, so if the
     team picks it, the new work is the state machines, not the ingest. -->
