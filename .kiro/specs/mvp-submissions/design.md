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
  second, until `BUSY_WAIT` has passed since the submission arrived. Then the tool says: "Fantadamus is busy and didn't
  store this. Submit it again in a minute."
- The whole hand-over has a limit, `HAND_OVER_LIMIT`. Past it, or when the collector fails or answers with neither a
  receipt nor a reason, the tool says: "Fantadamus couldn't confirm that this was stored. Submit it again in a minute: a
  fact sent twice is stored once." The call runs on a thread of its own, so that the limit holds whatever the AWS
  client's own timeouts are.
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
only a player's Claude submits (`submit_probable_lineups`), which the check didn't look at before.

## The time budget (R2.1)

The endpoint has 60 seconds for a request, and a cold start of its own can use some of them. So a submission waits up to
30 seconds for a busy collector, and the hand-over ends after 40 seconds in all, stored or not.

*As measured, 2027-01-01,* on the owner's Mac: each container a new process, the real `boto3` client with S3's usual
waits, and a lake of 2,244 objects with 250,000 rows in its largest month. A Lambda of 1,024 MB has 0.58 of a processor,
so the last column takes the processor's time 2.5 times.

| Step | Mac, processor time | On AWS, estimated |
|---|---|---|
| The endpoint's cold start: its code, the whole copy, the application | 6.3 s | 16 s |
| A cold collector: its code, the whole copy, one submission published | 5.5 s | 14 s |
| A warm collector: one submission published | 0.4 s, 1.3 s with S3's waits | 2 s |
| The same, when the table is rebuilt from 2,160 records | 2.4 s | 6 s |
| The next request's refresh after a submission | 0.1 s, 0.4 s with S3's waits | 1 s |

- **Busy, then stored:** 30 seconds, a pause of one, and at most 6: inside the 40. The collector is warm then, since it
  was just running.
- **Not busy, but cold:** 14 seconds.
- **A cold endpoint around the longest hand-over:** 16 and 40 seconds make 56. The 40 seconds of waiting first approved,
  with 50 in all, would have made 66.

The refresh is the next request's, so it isn't part of this one. A test holds the two limits to these figures and to the
function's own timeout. The collector's log, after the deploy, says whether the estimates hold.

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
