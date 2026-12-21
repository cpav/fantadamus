# Design Document: `mvp-confirmed` (between Phase 3 and v1)

Status: **Approved by the owner, 2026-12-21**, with the requirements (decision 3: "Approve, as recommended") · From
the approved [requirements](requirements.md)

## Overview

One comparison changes. When the collector reads a page, it stores the facts that changed since the page's last
stored read, and today it looks back over the whole answers' window for that read (`FACTS_WINDOW`, 14 days). It will
look back half as far. An unchanged page whose last stored read is more than 7 days old is then stored again, with the
same facts, and answers always find a stored read inside their window.

## Components

### C1. The look-back (`domains/freshness.py`, `web/collector.py`; R1.1, R1.2, R1.4)

- `RESTORE_AFTER = FACTS_WINDOW / 2`, beside `FACTS_WINDOW`: how old a page's last stored read may be before an
  unchanged read stores it again.
- `Collector._store` compares with the last stored read from `fetched_at - RESTORE_AFTER` on, instead of
  `fetched_at - FACTS_WINDOW`. Nothing else in it changes: a read stored again is logged as `stored`, with its rows,
  and its facts are those of the read before, with the new read's time.
- The on-demand intervals (`web/cadence.py`) and the answers' window don't change.

### C2. Why half the window is enough (R1.3)

Every page that carries a lasting fact is read at least weekly: daily for the round, statistics, takers and table
pages, weekly for the other competitions', every 12 hours for the injured and suspended pages near a round
(`domains/registry.py`). A page stored at day 0 is next read by day 7, and the first read after day 7 stores it again,
by day 14 at the latest. A property test checks this against the registry: every always-read cadence plus
`RESTORE_AFTER` stays inside the window.

## Error handling

Nothing new: a read stored again goes through the same submit path, with the same checks and the same refusals.

## Correctness properties

- **P1 (R1.3):** for any sequence of reads of a never-changing page at most `RESTORE_AFTER` apart, the newest stored
  read is never older than `FACTS_WINDOW` at any time; and every always-read cadence in the registry is at most
  `RESTORE_AFTER`.

## Testing strategy

- **Integration:** AT-1 and AT-2 on the collector over a fake web and a lake on disk, the clock moved day by day.
- **Property:** P1, pure, over the rule and the registry.
- **Answers:** AT-4 with `mvp-app`'s answers tool on a fresh copy of the owner's home.
- **Online:** AT-5 from the collection log, by counts, after the deploy.

## Cost

An unchanged page is stored about once a week instead of every two: for the takers, 60 rows a week. No AWS resource.

## Build order (input to tasks.md)

1. The look-back, its tests and the answers compared.
2. The deploy, after the owner approves its plan; the online check; the report.
