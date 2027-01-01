# Requirements Document: `mvp-cold-start` (between Phase 3 and v1)

Status: **Draft, for the owner's approval** · Workflow: requirements-first · Depends on: `mvp-online` (the endpoint, the
collection Lambda, the lake's copy), `mvp-submissions` (a submission stored once) · Abbreviation: `cl` · Research: the
code on 1 January 2027, a test of every tool on a copy without `bronze/`, timings on a made-up lake of today's size, and
AWS's page on how a Lambda starts (sources below)

## Introduction

Online, each new Lambda container first copies the whole lake from S3 to its own disk. Nearly all of the lake is
`bronze/`, one small file for every read ever stored, and it grows by about 70 files a day. The endpoint copies those
files and never opens them: its answers come from `silver/`, a few files for each table.

AWS gives a container 10 seconds to start. Past that, it runs the start again inside the player's request, more slowly:
an estimated half of the endpoint's 60 seconds. On 1 January 2027 a start took 8.6 seconds, 9.4 at the longest, and it
grows by about 0.1 a day. So the first starts pass the limit around 7 January, and a typical one around 15 January.

**Who reads bronze,** confirmed in the code:

| Use | Where it runs online |
|---|---|
| Storing a fact, and looking for the same submission stored before | The collector |
| Writing a silver table again from all its records | The collector |
| Checking whether news arrived in the last 30 minutes, by the records' names | The collector |
| Any answer, or any other tool | Nowhere |

`tests/integration/online/test_without_bronze.py`, in this pull request, asks every tool the endpoint serves twice, on a
whole copy and on one without bronze. The answers are the same. Of the submit tools it asks one: they all hand over the
same way.

**What leaving bronze out saves.** The times were measured on the owner's Mac on a made-up lake of 3,444 files, 3,374 of
them bronze, with S3's usual waits:

| A new container | The whole lake | Without bronze |
|---|---|---|
| The endpoint's start, on the Mac | 7.7 s, 3,448 requests to S3 | 2.8 s, 71 requests |
| The endpoint's start, on AWS | 8.6 s (from its logs) | about 3 s (estimated) |
| The collector's run, on AWS | 19.9 s (from its logs) | 2 to 3 s, plus the pages it reads (estimated) |

**The collector's copy also costs money.** AWS's logs show every scheduled run in a new container, and there are 2,880
runs a month. At today's size that's an estimated 9.6 million S3 reads a month, where `mvp-online`'s design expected
100,000. At 0.40 USD a million, it's about 4 USD a month, and it would reach the 10 USD alarm by itself in the second
half of March. The bill hasn't been checked.

**Not in this spec:**

- the lake's layout, its records, and what any answer says;
- the Mac's local server, and the owner's commands on the home on S3, which keep a whole copy;
- how often the schedule runs, and the Lambdas' memory.

## Glossary

| Term | Meaning |
|---|---|
| The lake | The facts on S3: `bronze/`, each read as it was received, and `silver/`, the tables that answers read |
| Record | One file in `bronze/`: one read or one submission, never changed afterwards |
| Copy | The lake's files on a container's own disk, brought up to date when the collector has published |
| Cold | In a new container, which has no copy yet |
| The endpoint | The Lambda the players' Claude apps call |
| The collector | The collection Lambda: the lake's one writer, one run at a time |
| Publish | The collector's last step: it sends S3 what changed in its copy, and deletes from S3 what was in its copy and no longer is |

## Requirements

### Requirement 1: The endpoint copies only what it reads

**User Story:** As a player, I want my first question of the day answered as quickly in May as now.

- **R1.1** WHEN an endpoint container starts or refreshes its copy, THE endpoint SHALL neither list nor fetch the lake's
  `bronze/`.
- **R1.2** Every tool SHALL give the answer it gives on a whole copy.
- **R1.3** After each refresh, its copy SHALL hold the published silver files, byte for byte, also when the collector
  publishes during the refresh (`mvp-submissions` design C4).
- **R1.4** THE number of requests a start makes to S3 SHALL be the same however many records bronze holds.
- **R1.5** On AWS, the endpoint's start SHALL take 5 seconds at most *(start)*.

### Requirement 2: A copy without bronze never reaches S3

**User Story:** As the owner, I want it to be impossible for a partial copy to damage the lake.

- **R2.1** IF a copy that leaves bronze out is asked to publish, THEN THE SYSTEM SHALL refuse and change nothing on S3.
- **R2.2** THE collector SHALL stay the lake's one writer, and the endpoint's role SHALL stay denied any write to the
  lake.
- **R2.3** THE lake on S3 SHALL keep its files and layout, so that going back is a deploy of the previous commit.

### Requirement 3: The collector fetches a record only when it needs it

*Only if decision 1 is taken as recommended.*

**User Story:** As the owner, I want the scheduled run to stay short and nearly free as the season's records grow.

- **R3.1** WHEN a collector container starts, it SHALL list bronze and fetch none of its records.
- **R3.2** WHEN a silver table has to be written again, THE collector SHALL first fetch every record listed for it. IF
  one can't be fetched, THEN the run SHALL fail and publish nothing.
- **R3.3** A repeated submission SHALL still be found and stored once (`mvp-submissions` R2.3), by fetching only the
  records with its content hash.
- **R3.4** Publishing SHALL only ever add records to bronze. It SHALL never replace or delete one.
- **R3.5** THE alert check SHALL find the same news as today.

### Requirement 4: Proof, cost and the deploy

- **R4.1** Each change SHALL come with its test written first and seen failing. R1.3 SHALL be a property test, and so
  SHALL R3.2 to R3.4 together.
- **R4.2** On a fresh copy of the owner's home, every answer SHALL stay the same (`mvp-app`'s answers tool).
- **R4.3** THE slice SHALL need no new AWS resource, permission, dependency or service.
- **R4.4** Each deploy SHALL wait for the owner's approval of its plan. The endpoint's SHALL come between rounds 17 and
  18 (decision 2), and the collector's in a deploy of its own, after round 18.
- **R4.5** THE docs SHALL say what each Lambda copies: `mvp-online`'s design C3 and its cost table, and `tech.md`.

## Acceptance tests

| Test | Proves | Requirement |
|---|---|---|
| AT-1 | Every tool the endpoint serves answers the same with and without bronze (in this pull request) | R1.2 |
| AT-2 | On `moto`: a start and a refresh ask S3 for nothing under `bronze/`, and a start makes as many requests with 10 records as with 2,000 | R1.1, R1.4 |
| AT-3 | Property: for any two lakes published in turn, the endpoint's copy holds the silver files of the second; and a refresh that meets a publish half-way still ends with them | R1.3 |
| AT-4 | A copy without bronze refuses to publish, and S3 is unchanged | R2.1 |
| AT-5 | Property: for any order of reads, submissions, repeats, rebuilds, failed publishes and new containers, S3 holds the same lake as with a collector that copies everything | R3.2, R3.3, R3.4 |
| AT-6 | A cold scheduled run with nothing to store fetches no record, and still finds news stored by another run | R3.1, R3.5 |
| AT-7 | Every answer on a fresh copy of the owner's home unchanged; the stack's plan snapshot and the role's policy tests unchanged | R2.2, R4.2, R4.3 |
| AT-8 | Online, after each deploy, from the logs: the endpoint's start, the collector's run time, and an answer for each player | R1.5, R4.4 |
| AT-9 | The docs say what each Lambda copies | R4.5 |

## Review (Analyze-Requirements style)

- **Ambiguity:** "start" is AWS's Init Duration: the imports and the first copy. "Every tool" is every tool the endpoint
  lists; AT-1 fails when a new one isn't asked.
- **Conflict:** `mvp-online`'s property P4 and `mvp-submissions`' AT-2 and P1 say that the endpoint's copy is the whole
  lake. R1.3 narrows that to silver. Five test files compare whole trees or use a bronze file as their example:
  `online/test_lake_copy.py`, `online/test_endpoint.py`, `online/test_on_demand.py`, `submissions/test_submissions.py`
  and `submissions/test_kept.py`. Their endpoint side will compare silver. Nothing they prove about S3 or the collector
  changes.
- **The dangerous part is publishing.** It compares the folder with what was listed, and deletes from S3 what's missing.
  A copy that listed bronze and didn't fetch it would delete every record. One that never listed it would delete none,
  but could publish a table written from no records. The endpoint never publishes, and its role is denied writes to the
  lake. R2.1 adds a check in the code, and the bucket keeps deleted and replaced files for 30 days.
- **Can the collector's copy shrink?** Yes, but it isn't the same change. The collector needs bronze for four things:

  | It needs bronze to | What's enough |
  |---|---|
  | find a repeated submission | the names, which hold the start of the content hash, then the few records that match |
  | check for recent news | the names, which hold the time received |
  | write a table again | every record of that table: after a store that stopped half-way, a change to a table's rows, or a record out of order |
  | publish | what was listed, so that a record not fetched isn't taken for a deleted one |

  The risk is a table written again from only some of its records: answers would lose facts without an error. R3.2 and
  AT-5 are there for that. Bronze on S3 stays whole in any case (R3.4), so such a table could be written again.
- **When the collector's copy becomes a problem:** not this month. A submission to a cold collector takes an estimated 21
  seconds, 0.4 more each day, and passes its limit in the first half of March. The cost is there already.
- **What still grows:** listing bronze, one request for every 1,000 records, for the collector only; and silver's files,
  which get bigger through the season, with only one more a month for each table.
- **Testability:** everything but R1.5 and AT-8 is tested offline. The times on AWS are estimates until then.
- **Dependencies:** `mvp-submissions` is merged. Its deploy comes first, before round 17.

## Decisions taken here

- **The endpoint leaves bronze out altogether,** instead of fetching it later or in the background: nothing there reads
  it.
- **The owner's commands on the home on S3 keep a whole copy.** They run on the Mac, where the copy stays between runs.
- **Not chosen:**
  - more memory for the Lambdas, which shortens the copy for a while and changes the stack;
  - containers kept warm, which AWS charges for all the time they're kept;
  - old records packed into bigger files, which changes the lake's layout and its rule that a record is never rewritten.

## Decisions for the owner

1. **Should the collector's copy shrink too?**
   - **Recommendation: yes, as this spec's second task, deployed on its own after round 18.** Runs drop from about 20
     seconds to 2 or 3, and the estimated 4 USD a month, which grows, to well under 1. It changes the lake's one writer,
     so it gets its own property test and its own deploy.
   - **Alternative: the endpoint only.** It's the smaller change and the urgent one. The collector then needs a spec of
     its own before March.
2. **When is the endpoint's part built and deployed?**
   - **Recommendation: build it now, and deploy it between rounds 17 and 18,** after round 17's last match and more than
     a day before round 18's deadline. The first starts are expected to pass the limit around 7 January.
   - **Alternative: after round 18.** Nothing changes online during the trial rounds, but by then some first answers
     may take half a minute longer.
3. **Does this approval cover the design and the tasks?**
   - **Recommendation: yes,** as for `mvp-confirmed`. They follow in the build's pull request, and the time is short.
   - **Alternative: each comes for approval in turn,** which makes a deploy before round 18 unlikely.

## Sources

- AWS Lambda Developer Guide, [Understanding the Lambda execution environment lifecycle](https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtime-environment.html),
  read 2027-01-01: the start is limited to 10 seconds, and is tried again at the first request, within the function's
  timeout.
- The price of S3 reads: 0.0004 USD per 1,000, from a third party's [S3 calculator](https://costgoat.com/pricing/amazon-s3),
  read 2027-01-01. AWS's own price for Stockholm wasn't confirmed.
- [`mvp-submissions`' design](../mvp-submissions/design.md), "The time budget": AWS's figures of 1 January 2027, the
  lake's growth, and how the Mac's times compare with AWS's.
- The code, by file: `lake/s3_lake.py`, `lake/duckdb_store.py`, `domains/facts.py`, `advice/alerts.py`,
  `mcp/endpoint.py`, `cli/lambda_collect.py`.
