# Design Document: `mvp-submissions` (between Phase 3 and v1)

Status: **Covered by the owner's approval of 2027-01-01** ("approve build it and deploy it now before round 17") · From
the approved [requirements](requirements.md)

## Overview

```text
submit tool (endpoint) ──invoke {"submit": …}, waits──▶ fantadamus-collect ──publishes──▶ the lake on S3
        ▲   busy: asks again every second, up to BUSY_WAIT        │ stores it once, as the player who submitted it
        └── receipt, a refusal with its reason, or "not stored" ◀─┘
the next request, whoever asks: the endpoint refreshes its copy, as it does today, and finds the fact
```

The endpoint stops storing into its own copy. It sends each submission to the collection Lambda, which stores and
publishes it, and answers with the receipt. Nothing changes on the Mac, in the stack or in what an answer says.

## Components

### C1. A submission on its way (`advice/submissions.py`, `advice/app.py`, `mcp/tools/submit.py`; R1.1, R1.3, R1.4)

- `Submitted`: the submit tool's name, the payload as JSON, the page's address, when it was read and published, and the
  player. It's the event's `submit` entry. `Handled` is what comes back: a receipt, or the reason it was refused.
- `App.hand_over`: who stores a submission instead of the application's own lake. None on the Mac, where the tool
  stores as it does today. The tool turns a refusal into the same error as on the Mac, and `NotStoredError` into its
  message.

### C2. The endpoint's side (`mcp/endpoint.py`, `HandOver`; R2.1, R2.2, R2.4, R2.6)

- It invokes the collector and waits for its answer. Refused as busy (`TooManyRequestsException`), it asks again every
  second, for `BUSY_WAIT` at most and until `STORING` seconds before the end. Then the tool says: "Fantadamus is busy
  and didn't store this. Submit it again in a minute." That's true: every try was refused before it ran. The AWS client
  for submissions never tries again by itself, since its second try after a lost connection would find the collector busy
  with the first.
- `RequestTime` gives the request's time left, `ANSWERED_BY` seconds from its beginning. Only a POST begins one: the web
  adapter first asks with a GET whether the app is ready, and that one mustn't use up the container's start. Past that
  time, or when the collector fails or answers with neither a receipt nor a reason, the tool says: "Fantadamus couldn't
  confirm that this was stored. Submit it again in a minute: a fact sent twice is stored once." The call runs on a
  thread of its own, so that the limit holds whatever the AWS client's own timeouts are.
- It doesn't refresh its copy afterwards: each request already does that first (`refreshing`), and the submission's own
  answer needs only the receipt.
- Without a collector, each submit tool says that this installation can't store a submission.

### C3. The collector's side (`cli/lambda_collect.py`, `domains/facts.py`; R1.2, R1.3, R1.4, R2.3)

- `{"submit": …}` refreshes the copy, stores the submission, publishes, and returns `Handled`. It reads no page and
  checks no alert. The payload passes its contract again, then the same checks as on the Mac: the approved sites and the
  clubs. One log line gives the tool and the rows, never a name.
- `facts.submit_once` looks for the submission first: a bronze record with the same address, time read and content hash.
  Found, it returns that record's receipt and stores nothing. Found without its rows in silver, which a publish that
  stopped part-way can leave behind, it rebuilds the table from bronze. Not found, it calls `submit`.
- It always publishes and moves the marker, also after finding the submission: a publish that stopped half-way the first
  time then completes. Without the marker's move, one that had stopped just before it would leave every endpoint's copy
  behind a submission reported stored (found by P1).

### C4. A refresh while the collector publishes (`lake/s3_lake.py`; R1.2, R2.4)

With several submissions at once, one request refreshes its copy while the collector publishes another's. An object
listed a moment ago may then be replaced or gone. Today a missing one fails the request, and a replaced one leaves a
table naming a file the copy doesn't have. Each fetch now asks for the version that was listed (`If-Match`). When it's
no longer there, the refresh keeps what it has fetched, lists again and fetches the rest, up to five times.

### C5. The alerts' look-back (`advice/alerts.py`, `lake/duckdb_store.py`; R3.1, R3.2)

`recent_news` asks for the bronze records of a lineup, an injury or a ban *received* in the last 30 minutes, which the
records' names already say, instead of the rows *captured* then. Everything it caught before is still caught: a record
is received after its page was read. A read that left a page empty now counts as news too, and so does a probable lineup
only a player's Claude submits (`submit_probable_lineups`), which the check didn't look at before. What a run on the Mac
counts as news doesn't change.

## The time budget (R2.1)

A hand-over ends 50 seconds after its request began, inside the endpoint's 60. A container's first request counts the
container's own start too, because Lambda runs a start again inside the request when it takes more than 10 seconds. A
submission waits up to 40 seconds, and stops 10 seconds before that end, so that the store after the wait still fits.

*The figures, 2027-01-01.* On AWS, from the logs: a scheduled run of the collector takes 20 seconds, always in a new
container, the longest 33. The endpoint's start outlasted Lambda's 10 seconds in 60 of its 78 starts in 36 hours; the
other 18 took 8.2 to 9.4 (*corrected the same day:* only those 18 had been counted). In the one looked at, the start that
then ran again inside the request took 14.6 seconds. AWS has no run in a container already warm to read. So the collector ran on the owner's Mac too, on a copy of the home of 15 December, through the real
`boto3` client with S3's usual waits. A cold scheduled run took 4.3 seconds of processor there, and 13.3 on AWS that
day: 3.1 times as much. The last column uses that.

| One submission, stored and published | Mac, processor time | On AWS, estimated |
|---|---|---|
| By a cold collector, the lake of 15 December (2,170 files) | 4.8 s | 14 s |
| The same, today's lake | | 21 s |
| By a collector that was just running | 0.4 s | 2 s |
| The same, when it rebuilds the largest table: 1,456 records then, more today | 2.8 s | 9 s then, 14 s today |

- **The collector is free:** 21 of the 50 seconds.
- **It's busy:** at most 40 seconds, then 2: inside the 50. Its container is warm then, since it was just running. A
  rebuild, needed only after a store that stopped half-way, could end as not confirmed after the longest wait.
- **The endpoint itself was cold:** the start that ran again inside the request leaves about 35 seconds, so it waits at
  most 25.

*When it stops fitting (estimated; corrected 2027-01-01).* A cold collector copies the whole lake, which grows every
day: 21 seconds now, about 0.4 more a day. It passes the limit in the first half of March. With the endpoint cold too,
its start running again and the cold collector took about 36 of the 50 seconds, and both grew. This spec's first figures
missed that most starts already ran again, and put that one to two weeks ahead.

The endpoint's half is cured by `mvp-online` task 13, the same night: it no longer copies bronze, which it never read.
Its start takes 3.3 seconds on the owner's Mac, 2.8 of them loading Python code, and 3.5 on AWS, in the
first start after the deploy. That's well inside Lambda's 10 seconds, so it takes nothing from the request.

The collector's half is cured by `mvp-cold-start`: a cold collector fetches only the records it opens. One submission takes
it about 4 seconds on AWS, its start included (estimated), instead of 21, and hardly more as the lake grows. So the store
after a 40-second wait fits even when the container isn't warm, which one wasn't 1 minute 49 seconds after a run that
night. Only a table written again still needs every record: about 30 seconds for the largest, estimated, which fits when
the collector is free.

## Error handling

| Case | What the player's Claude is told |
|---|---|
| The collector busy for the whole wait | Busy, not stored: submit again in a minute |
| The collector fails, or doesn't answer in time | Not confirmed: submit again in a minute |
| A rule broken | The Mac's reason; nothing is stored |
| The new endpoint meets the old collector during a deploy | Not confirmed: the old one doesn't know a submission and does a scheduled run |
| The receipt is lost on its way | Claude submits again, and it's stored once |

## Correctness properties

- **P1 (R1.1, R2.3, R2.4):** for any order of submissions, repeats, failed publishes, new collector containers and
  scheduled runs, the lake on S3 holds each submission reported stored exactly once, and no endpoint's copy differs from
  it after a refresh.

## Testing strategy

Tests first, on `moto`: the real endpoint, the real collector behind a stand-in for the Lambda client, and the player's
call over HTTP. P1 is a disk-bound property test on S3 kept in memory, which a test holds to `moto`'s answers: on `moto`
itself, the thorough run's 500 examples took 111 of the two minutes a test may take, and now take 56. The answers tool
compares every answer on a fresh copy of the home.

## Going back

The lake's layout and its records don't change, so the code before this spec reads everything it stored. Going back is a
deploy of the previous commit of `main`.
