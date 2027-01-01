# Spec report: `mvp-confirmed`

2026-12-21 · Between Phase 3 and v1 · **Signed off by the owner on 2026-12-21** (task 2.3): "Sign both off", with
AT-5 read from the collection log after the European fixtures page's next weekly read

A page the schedule keeps reading no longer drops out of answers when it stays the same for two weeks.

## What happened

Found while checking `mvp-leagues` online. The collector stored a page's facts only when they changed since the page's
last stored read inside an answer's 14-day window; an unchanged page was confirmed and nothing was stored. Once that
stored read was 14 days old, answers stopped seeing the facts, and the collector stored the page again only at its
next read. Meanwhile no answer could read it on demand, since the confirmation counted towards its 24-hour interval.
On 21 December the penalty takers, stored on 7 December and confirmed 12 times since, were missing from every answer
from 12:07 UTC until the day's read; an answer in between asked Claude to read the page.

## What the spec delivered

- **`RESTORE_AFTER`**, half the answers' window, 7 days, beside `FACTS_WINDOW`.
- **The collector compares a page with its last stored read from `RESTORE_AFTER` back**, not the whole window: an
  unchanged page whose last stored read is more than a week old is stored again, with the same facts and the new
  read's time. A page read at least weekly, which is every page that carries a lasting fact, always has a stored read
  inside the window.
- Nothing else changed: the answers' window, the cadences and the on-demand intervals are as they were.

## Acceptance tests

| Test | Result |
|---|---|
| AT-1 unchanged after 6 days: confirmed; after 8 days: stored again, with the same facts | Pass |
| AT-2 the takers read daily for three weeks never drop out of the window (on the old code: day 14, as online) | Pass |
| AT-3 P1: reads at most a week apart never leave the window without a stored read; every always-read cadence within a week | Pass |
| AT-4 every answer on a fresh copy of the owner's Mac home, main against the fix | Pass: 154 of 154 identical |
| AT-5 online: the European fixtures page stored again before 29 December | Pass: all four pages stored again on 24 December, after 9 days, and on 31 December |

## The gate

`make check`: **19 of 19 checks, 2,275 tests passed**, coverage 96.7 % of lines and 92.9 % of branches. CI was
green on pull requests #256 and #257. No new dependency, AWS resource or service.

## The deploy, 2026-12-21

The owner approved the plan, `Plan: 1 to add, 2 to change, 1 to destroy`: the new code package, and both Lambdas
pointed at it. `Apply complete! Resources: 1 added, 2 changed, 1 destroyed`; the smoke test passed.
The day's read then stored the takers again, at 16:16 UTC with 60 rows: the gap ran from 12:07 to 16:16.

## Decisions for the owner

1. **Sign `mvp-confirmed` off now, with AT-5 checked at the European fixtures page's next read?** Recommendation: yes.
   AT-1 and AT-2 show the change on the collector itself; AT-5 is the same change seen online, and the agent reads it
   from the collection log after about 24 December.
