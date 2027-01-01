# Requirements Document: `mvp-confirmed` (between Phase 3 and v1)

Status: **Approved by the owner, 2026-12-21**, with all three recommendations · Workflow: requirements-first · Depends on:
`mvp-collect` (the collector stores what changed), `mvp-store` (an answer reads its window) · Abbreviation: `cf` ·
Research: the online collection log on 21 December 2026, by counts

## Introduction

The scheduled run reads each page on its cadence and stores its facts only when they changed since the page's last
stored read inside an answer's window, the last 14 days (`FACTS_WINDOW`). A page that stays the same is confirmed and
not stored. Answers read the facts captured in their window, so once the last stored read is 14 days old, they no
longer see the page's facts. The collector then stores the page again, but only at its next read.

Until that read, nothing brings the facts back. An answer may read a page on demand only after its interval since
the site last answered, and the confirmation counts: for the penalty takers and the table, that's 24 hours, the same
as their daily cadence. So for up to a day, every answer that needs the facts gets a refresh plan instead, and Claude
reads the page and submits it. Online, that
submission stays in the endpoint's own copy of the lake (corrected 2027-01-01: there is no inbox).

On 21 December the penalty takers' page, last stored on 7 December and confirmed unchanged 12 times since, dropped out
of every answer at 12:07 UTC, until the day's read at about 16:00. The European fixtures page, last stored on 15
December, would drop out on 29 December, and over the winter break any page that stays the same for two weeks would
follow.

**Not in this spec:**

- the answers' window, the pages' cadences and their on-demand intervals;
- how a submission is stored online;
- any value, chance or constant of the method.

## Glossary

| Term | Meaning |
|---|---|
| Stored read | A read whose facts were stored, as a bronze record and its silver rows, with the read's time |
| Confirmed read | A read that found the facts unchanged since the last stored read, and stored nothing |
| The window | The last 14 days, which an answer reads (`FACTS_WINDOW`) |

## Requirements

### Requirement 1: A page read on its cadence never drops out of answers

**User Story:** As a player, I want every answer to find the facts of a page the schedule keeps reading, however long
the page stays the same.

- **R1.1** WHEN the collector reads a page whose facts are unchanged, and their last stored read is older than half
  the window (7 days), THE SYSTEM SHALL store them again, as a new read.
- **R1.2** WHEN the last stored read is younger than that, THE SYSTEM SHALL confirm the facts and store nothing, as
  today.
- **R1.3** WHILE a page is read at least once a week, its facts SHALL always have a stored read inside the window, so
  that no answer finds them missing because they're old.
- **R1.4** A read stored again SHALL be logged as stored, and its rows SHALL hold the same facts as the read before:
  every answer stays as it was.

### Requirement 2: Proof and cost

- **R2.1** Each change SHALL come with its test written first, and R1.3 SHALL be a property test.
- **R2.2** On a fresh copy of the owner's home, every answer SHALL stay the same (`mvp-app`'s answers tool).
- **R2.3** THE slice SHALL need no new AWS resource, dependency or service. An unchanged page SHALL be stored again at
  most once a week.
- **R2.4** THE deploy SHALL wait for the owner's approval of its plan, and SHALL come before 29 December, when the
  European fixtures page would drop out.

## Acceptance tests

| Test | Proves | Requirement |
|---|---|---|
| AT-1 | An unchanged page read 6 days after its stored read is confirmed; read 8 days after, it's stored again, with the same facts | R1.1, R1.2, R1.4 |
| AT-2 | The takers' case on synthetic data: stored once, then read daily and unchanged for three weeks; an answer at any time in between finds the takers | R1.3 |
| AT-3 | Property: for any sequence of reads at most a week apart of a page that never changes, the newest stored read is never older than the window | R1.3, R2.1 |
| AT-4 | Every answer on a fresh copy of the owner's home unchanged; no new dependency or AWS resource | R2.2, R2.3 |
| AT-5 | Online, after the deploy: the European fixtures page stored again before 29 December, read from the collection log by counts | R2.4 |

## Review (Analyze-Requirements style)

- **Ambiguity:** "older than half the window" compares the read's time with the last stored read's `captured_at`.
  "Unchanged" is the collector's existing test: the same content hashes as the last stored read.
- **Why half the window:** a page read at least weekly is then read again between 7 and 14 days after its last
  stored read, and that read stores it. Every page with a lasting fact is read daily or weekly.
- **Alternative, not chosen:** let an answer read a page on demand when its facts are missing, whatever its interval.
  It still leaves a slower answer, and nothing if the site doesn't answer then.
- **Alternative, not chosen:** count a confirmed read as a capture in the answers' window. It changes how every answer
  reads its facts, for the same result.
- **Cost:** a page that never changes is stored about once a week instead of once every two weeks. The takers are 60
  rows.
- **Testability:** every requirement has a test; AT-5 is read online, by counts.
- **Dependencies:** `mvp-collect`'s collector (`web/collector.py`, its `_store`), `mvp-store`'s window.

## Decisions for the owner

All three decided by the owner on 2026-12-21, as recommended ("Approve, as recommended").

1. **Build it now?** Recommendation: yes, before the winter break. It's one comparison in the collector and its
   tests, and stops a gap of up to a day every time a page stays the same for two weeks.
2. **Store an unchanged page again after 7 days?** Recommendation: yes, half the window, so that any page read weekly
   is safe. The alternative, a threshold per page from its own cadence, is more to explain for no gain.
3. **Approve the design and tasks with the requirements?** Recommendation: yes. The design is that one comparison,
   and it lets the fix be deployed before 29 December. Otherwise they follow for approval in turn.
