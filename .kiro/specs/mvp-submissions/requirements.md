# Requirements Document: `mvp-submissions` (between Phase 3 and v1)

Status: **Approved by the owner, 2027-01-01** ("approve build it and deploy it now before round 17"): decision 1 as
recommended, decision 2 changed · Workflow: requirements-first · Depends on: `mvp-online` (the endpoint, the
collection Lambda, the lake's one writer), `mvp-store` (how a store adds its rows) · Abbreviation:
`sb` · Research: the code on 1 January 2027, with tests on `moto`; AWS's pages on asynchronous invocation (sources
below)

## Introduction

When Fantadamus can't read a page, a tool returns a refresh plan, and the player's Claude reads the page and submits
its facts (ADR-0005). On the Mac, a submission goes into the lake, and every later answer uses it. Online it doesn't.
The endpoint stores it in its own copy of the lake, on the Lambda's disk, and only the collection Lambda ever
publishes to S3. Claude is told the fact is stored, and nobody else ever sees it.

Tests on `moto`, with two endpoints on one home and the collection Lambda between them, showed on 1 January 2027:

| After a submission through one endpoint | What happens today |
|---|---|
| The home on S3 | Nothing arrives: no bronze record, no row |
| The other endpoint, so the other player, or the same player's next question if another container takes it | The fact isn't there: the same refresh plan comes back |
| The alert check and calibration, which read what S3 holds | They never see it |
| The same container, once a run publishes **other** tables | The fact is still there |
| The same container, once a run publishes the **same** table | The fact is gone from every answer |
| The same container, when the submission was read in one month and the next run stores that table in the next month | The fact is gone, and so are that month's **published** rows, until the container ends |

The last row happens because a submission replaces its month's file in the copy, and a refresh fetches only what changed
on S3: the published file, unchanged there, isn't fetched again, and the table still names it. It needs a submission
around the end of a month.

An answer that used such a fact also logs a content hash that the home doesn't hold, so it can't be traced back to what
it used (`product.md`).

Fantadamus reads all eleven of its own pages from AWS (ADR-0010's result), so a submission is the fallback, not the
usual way in. How often one has been lost isn't known.

**Not in this spec:**

- which pages Fantadamus reads, their cadences, and when a tool returns a refresh plan;
- the submit tools' names, contracts and rules, and how the Mac's local server stores a submission;
- any value, chance or constant of the method.

## Glossary

| Term | Meaning |
|---|---|
| Submission | One call of a submit tool: a page's facts, its address, and when it was read |
| The endpoint | The Lambda the players' Claude apps call. AWS runs up to four copies of it at once, its *containers*, each with its own disk |
| The collector | The collection Lambda: the lake's one writer, one run at a time |
| The lake | The facts on S3. Each Lambda works on a copy on its own disk, which an endpoint refreshes at each request |
| Busy | The collector is in the middle of a run: AWS refuses a second one |
| Stored | In the lake on S3, where every later request finds it |

## Requirements

### Requirement 1: A submitted fact is kept and shared

**User Story:** As a player, I want what my Claude read for me to count in my next answer, and in the other player's.

- **R1.1** WHEN a submit tool online reports a submission stored, THE fact SHALL be in the lake on S3, and every later
  request SHALL find it, whichever player asks and whichever container answers.
- **R1.2** THE collector SHALL stay the lake's one writer (`mvp-online` design C3). The endpoint SHALL add nothing to
  the lake, on S3 or in its own copy, which SHALL hold only what was published.
- **R1.3** A stored submission SHALL keep the record it has on the Mac: the player who submitted it, by pseudonym, the
  page's address, when it was read, published and received, and its content hash.
- **R1.4** IF a submission breaks a rule (the contract, a site off the allowlist, an unknown club) THEN THE SYSTEM
  SHALL refuse it with the reason it gives on the Mac, and store nothing.

### Requirement 2: Never lost silently

**User Story:** As a player, I want to be told when a fact wasn't stored, so that my Claude can submit it again.

- **R2.1** WHILE the collector is busy, a submission SHALL wait for it, up to 40 seconds *(start)*. THE submit tool
  SHALL answer inside the endpoint's 60 seconds, its own cold start and the store included, and wait less when that
  leaves less. *Made precise while building:* as approved, it said "inside the endpoint's 60".
- **R2.2** IF the collector is still busy then, or the store fails, THEN the submit tool SHALL say that the fact wasn't
  stored and that Claude should submit it again in a minute. It SHALL never report a fact stored that isn't. *Made
  precise while building:* IF the collector took the fact and may still store it, THEN the tool SHALL say that it isn't
  confirmed, never that it wasn't stored.
- **R2.3** WHEN the same submission arrives twice online (the same page, time read and facts), THE SYSTEM SHALL store
  it once, and report it stored both times.
- **R2.4** WHEN several submissions arrive at once, each SHALL be stored or refused as if it had come alone.
- **R2.5** A scheduled run that finds the collector busy with a submission SHALL still run afterwards.
- **R2.6** IF the endpoint has no collector to hand a submission to (`[online] reserve_concurrency = false`, or no site
  read from AWS) THEN the submit tools SHALL say so and store nothing.

### Requirement 3: Alerts see submitted news

**User Story:** As a player, I want an alert when a submitted lineup or injury changes my call, as when Fantadamus reads
it.

- **R3.1** WHEN a submission stores a lineup, an injury or a ban, THE next scheduled run SHALL check it for alerts, as
  it checks an answer's read (`mvp-online` R6.3). The submission itself SHALL return without checking.
- **R3.2** THE check SHALL look back by when the news was stored, not by when Claude says the page was read.

### Requirement 4: Proof, cost and the deploy

- **R4.1** Each change SHALL come with its test written first and seen failing. R1.1, R2.3 and R2.4 together SHALL be a
  property test.
- **R4.2** On a fresh copy of the owner's home, every answer SHALL stay the same (`mvp-app`'s answers tool).
- **R4.3** THE slice SHALL need no new AWS resource, permission, dependency or service.
- **R4.4** THE deploy SHALL wait for the owner's approval of its plan, and SHALL come before round 17's deadline, 2
  January 2027 at 12:30 in Rome (decision 2). *Changed on approval:* the draft put it between rounds 17 and 18.
- **R4.5** THE docs SHALL say how a submission is stored online: `mvp-online`'s design C3 and C5, `tech.md` and the
  setup guide.

## Acceptance tests

| Test | Proves | Requirement |
|---|---|---|
| AT-1 | On `moto`: a fact submitted through one endpoint is on S3 with its record, and a second endpoint's next answer uses it | R1.1, R1.3 |
| AT-2 | The endpoint's copy holds what S3 holds after a submission and a run, on the same table, on another, and across the end of a month | R1.2 |
| AT-3 | Each refusal online has the Mac's reason, and nothing is stored | R1.4 |
| AT-4 | A submission during a run waits and is stored. During one that outlasts the wait, or when publishing fails, the tool says it wasn't stored, and submitting again stores it once | R2.1, R2.2, R2.3 |
| AT-5 | Property: for any order of submissions, repeats and runs, the lake holds each submission reported stored exactly once | R1.1, R2.3, R2.4, R4.1 |
| AT-6 | Without a collector, the submit tools refuse and say why | R2.6 |
| AT-7 | An injury submitted 45 minutes after its page was read is checked at the next scheduled run | R3.1, R3.2 |
| AT-8 | Every answer on a fresh copy of the owner's home unchanged; the stack's plan snapshot is unchanged | R4.2, R4.3 |
| AT-9 | Online, after the deploy: one submission is on S3, the other key's answer uses it, and the next scheduled run ran; read by counts | R1.1, R2.5, R4.4 |
| AT-10 | The docs say how a submission is stored online | R4.5 |

## Review (Analyze-Requirements style)

- **Ambiguity:** "stored" means published on S3, not accepted. "The same submission" means the same address, time read
  and content hash; the same facts read later are a new read, as today.
- **Conflict:** `mvp-online`'s design C3 says the endpoint never writes the lake, but its submit tools write the copy.
  R1.2 settles it. Its C5 describes an inbox on S3 for pages read on the owner's Mac; the probe found no such page,
  and it was never built.
- **What the tests found beyond the gap itself:**
  - A repeated submission is stored twice today, and both copies count as the page's newest read. A hand-over whose
    reply is lost makes repeats likelier, hence R2.3.
  - The alert check looks 30 minutes back by the time the page was read, which Claude gives. An injury submitted 45
    minutes after its page was read isn't seen, even once it's in the lake, hence R3.2.
  - A busy collector refuses at once: the endpoint's AWS client tries three times in under a second. R2.1's wait has to
    be built.
- **How often the collector is busy:** the run measured on 1 January, with its alert checks, took 30 seconds. One
  such run every 15 minutes is about 3% of the time. A run may take up to 5 minutes, and then R2.2 applies. The design
  sets the wait from what it measures.
- **The scheduled run (R2.5):** the schedule invokes the collector asynchronously, and AWS keeps a refused event and
  tries it again for up to 6 hours. An answer's read already relies on this.
- **Cost:** each submission is one short run of the collector, within the free tier.
- **Testability:** everything but R2.5 and AT-9 is tested offline, on `moto`. R2.5 is AWS's own behaviour: AT-9 reads
  online that the schedule kept running.
- **Dependencies:** the endpoint's role may already invoke the collector, and is denied writes to the lake; both stay.

## Decisions taken here

- **The endpoint hands each submission to the collector and waits,** as it does for an answer's read, then refreshes its
  copy. It keeps one writer, and a submission counts from the next request.
- **The endpoint doesn't write the lake itself,** even with S3's conditional writes: a store changes several files at
  once, and two writers could each publish a table without the other's rows.
- **The design, the tasks and the build follow in one pull request:** the owner's "build it" covers them.
- **The failing tests aren't in this pull request:** `main` stays green, and an expected failure would be a suppression.
  They open task 1.

## Decisions for the owner

Decided by the owner on 2027-01-01 ("approve build it and deploy it now before round 17"): the first as recommended; the
second changed, to be built now and deployed before round 17's deadline.

1. **What does a submission do while the collector is busy?**
   - **Recommendation: wait up to 40 seconds, then say it wasn't stored.** That covers a run with its alert
     checks (30 seconds when measured), and Claude submits again after a longer one. No new storage to look after.
   - **Alternative: leave it in an inbox on S3,** which the next run stores. Nobody waits, but the fact counts only
     after that run, up to 15 minutes later, so the player's next question gets the same refresh plan back. It's also
     a second way into the lake to build and test.
2. **When is it built and deployed?**
   - **Recommendation: build it now, and deploy it between rounds 17 and 18,** after round 17's last match and more than
     a day before round 18's deadline, when its alerts start. Nothing online changes before round 17.
   - **Alternative: wait until round 18 is played,** and build it just before v1's requirements. Nothing changes online
     during the trial rounds, but a submission made in them stays in one container, as now.

## Sources

- AWS Lambda Developer Guide, [How Lambda handles errors and retries with asynchronous invocation](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html)
  and [Invoke a Lambda function on a schedule](https://docs.aws.amazon.com/lambda/latest/dg/with-eventbridge-scheduler.html),
  read 2027-01-01.
- [ADR-0005](../../../docs/adr/0005-mvp-claude-collects-tools-decide.md), and
  [ADR-0010](../../../docs/adr/0010-reading-approved-pages-from-aws.md)'s result: all eleven pages Fantadamus
  reads answer from AWS.
- The code, by file: `mcp/tools/submit.py`, `mcp/endpoint.py`, `lake/s3_lake.py`, `cli/lambda_collect.py`,
  `advice/alerts.py`.
