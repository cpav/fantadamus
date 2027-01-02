# Spec report: `mvp-cold-start`

2027-01-02 · Between Phase 3 and v1 · **Signed off by the owner on 2027-01-02** (task 2): "Sign it off"

The collector no longer copies every record before each run. A quiet run takes 3.5 seconds instead of 21, and keeps
that pace as the season's records grow.

## What happened

Online, each run of a Lambda in a new container first copied the whole lake: one file for every read ever stored, 3,482
by 1 January. Most of the endpoint's starts ran past Lambda's 10 seconds because of it. The endpoint's part was fixed
the same evening (`mvp-online` task 13). This spec is the collector's.

## What the spec delivered

- **A record is fetched only when something opens it:** a table written again, or a submission that may be a repeat.
  Otherwise the collector works from the list of their names.
- **Bronze only grows.** A publish works out everything it would do before its first write, and refuses if that would
  delete or replace a record. A table is written again from every record S3 lists, or not at all.
- What's stored, what's published and every answer stay the same. No new AWS resource, permission or dependency.

## Acceptance tests

| Test | Result |
|---|---|
| AT-1 to AT-4 the endpoint's copy without bronze | Pass, with `mvp-online` task 13 |
| AT-5 for any order of reads, submissions, repeats, failures and new containers, S3 holds the same lake as with a collector that copies everything | Pass |
| AT-6 a quiet run fetches no record, and still finds news another run stored | Pass |
| AT-7 every answer on a fresh copy of the owner's home unchanged; the stack's plan snapshot unchanged | Pass: 113 of 113 identical |
| AT-8 online, from the logs: the endpoint's start, the collector's run time, an answer for each player | Pass but for one part, open at the sign-off: the second player hasn't asked since the deploy. The collector's own answers for both their leagues are below |
| AT-9 the docs say what each Lambda copies | Pass |

`make check`: 19 of 19 checks, 2,414 tests. CI green on pull request #268.

## The review before merging

On a private copy of the real home, deleted afterwards:

- **The same ten jobs by the former version and by this one** left the same records and the same rows.
- **234 jobs with S3 failing at random:** no record deleted or replaced, every confirmed submission there exactly
  once, and no row without its record.
- **The real S3, read-only:** the list, the silver files and a record fetched on demand came down whole.

## The deploy and the online check

The plan was the one the owner had approved in advance: `Plan: 1 to add, 2 to change, 1 to destroy`, the new code
package and both Lambdas pointed at it. Applied on 2027-01-01 at 22:46 UTC; the smoke test passed.

| | Before | After |
|---|---|---|
| A quiet run, in a new container | 20.5 to 21 s | 2.8 to 4.0 s (30 runs) |
| A run that checks the alerts for every league | | 10 to 18 s (7 runs) |
| A submission sent again, in a new container | 18.8 s | 2.9 s |
| The endpoint's start | 3.5 s | 3.6 s |

Until 08:01 UTC on 2027-01-02, at the sign-off:

- **All 37 scheduled runs ran,** with no error and none refused for lack of a place.
- **Records only grew,** from 3,482 to 3,582. S3 keeps every version of a file: no record has a second one, and none was
  deleted.
- **The night's own reads are complete.** The bans, the odds and the probable lineups read between 00:00 and 00:16 UTC
  added 51 records, and each has its rows in its table.
- **An answer with the owner's key** used the lineups read at 00:15 UTC.
- **Alerts work on it.** At 06:46 UTC a run read new facts, priced every league, and sent the second player an alert
  about a change on their bench.

## What stays as it is

None of these loses a record, and none is new with this spec.

- **A run that breaks between sending a record and its table,** in a container AWS then replaces, leaves that reading
  without rows. The review did the same to both versions, with the same result. The next reading brings the facts.
- **Writing the largest table again needs every one of its records:** about 30 seconds, estimated. It's rare. From around
  the end of January, a submission that has to do it may end as "not confirmed". It's stored all the same, and sending
  it again finds it.
- **A publish that's refused,** because the container's disk was damaged, drops what that run had read. Its pages are
  read again when they're next due.
- **A request without a key** makes the endpoint ask S3 whether anything changed before it's refused: one small read,
  and no data is shown.
- **The collector's role may still delete records.** The code refuses to, and the bucket keeps deleted files for 30
  days. Denying it in AWS too changes the stack's plan, so it's a line for v1's requirements.

**Going back:** deploy `main` at 60780fd, the commit before this spec. The stored data keeps its format.

## Changes to the approved spec

- **Deployed before round 17,** not after round 18 (the owner, 2027-01-01).

## Decisions for the owner

1. **Sign `mvp-cold-start` off?** Signed off on 2027-01-02, with the second player's first answer still to be seen. v1's
   requirements come next.
