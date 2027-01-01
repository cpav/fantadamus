# Spec report: `mvp-submissions`

2027-01-01 · Between Phase 3 and v1 · **Signed off by the owner on 2027-01-01** (task 2.3): "Sign it off"

A fact that a player's Claude submits online is now kept, and counts in both players' answers and alerts.

## What happened

Found on 1 January while fixing the alerts. When Fantadamus can't read a page, the player's Claude reads it and submits
its facts. Online, the endpoint stored such a fact in its own container's copy of the lake and told Claude it was
stored. It never reached S3: the other player, other containers, the alert check and calibration didn't see it, and the
next run that published the same table removed it. How often a submission was lost isn't known.

## What the spec delivered

- **One writer.** The endpoint hands each submission to the collection Lambda, which stores it once, publishes it and
  returns its receipt. The endpoint's own copy holds only what was published.
- **Never lost silently.** While the collector is busy, a submission waits up to 40 seconds, and then the tool says it
  wasn't stored. If the collector took it but hasn't answered 50 seconds after the request began, or failed, the tool
  says it isn't confirmed. The same submission sent again is stored once.
- **Alerts see it.** The check looks back by when news was received, not by when its page was read.
- On the Mac nothing changes. No new AWS resource, permission or dependency.

## Acceptance tests

| Test | Result |
|---|---|
| AT-1 a fact submitted through one endpoint is on S3, and a second endpoint's next answer uses it | Pass |
| AT-2 the endpoint's copy holds what S3 holds, after a run and across the end of a month | Pass |
| AT-3 each refusal has the Mac's reason, and nothing is stored | Pass |
| AT-4 a busy collector is waited for; one that outlasts the wait, or a failed publish, is said so, and a retry stores once | Pass |
| AT-5 P1: for any order of submissions, repeats, failures and runs, each one reported stored is there exactly once | Pass |
| AT-6 without a collector, the submit tools refuse and say why | Pass |
| AT-7 an injury submitted 45 minutes after its page was read is checked at the next scheduled run | Pass |
| AT-8 every answer on a fresh copy of the owner's home unchanged; the stack's plan snapshot unchanged | Pass: 123 of 123 identical |
| AT-9 online, one submission on S3, used by the other key's answer, and the next scheduled run ran | Pass (below) |
| AT-10 the docs say how a submission is stored online | Pass |

`make check`: 19 of 19 checks, 2,328 tests. CI green on pull requests #261 and #263.

## The deploy and the online check, 2027-01-01

- **The review before merging** added two checks against the real S3, read-only, since the copy's conditional fetch had
  only met a simulated one. A whole copy came down complete, and a replaced and a missing file were answered as the code
  expects. The alerts' new look-back agreed with the live one at eight times of the day.
- **The plan**, approved by the owner: `Plan: 1 to add, 2 to change, 1 to destroy`, the new code package and both
  Lambdas pointed at it. Applied at 20:22 UTC; the smoke test passed.
- **AT-9.** The penalty takers' page, read through the endpoint at 21:17 UTC and submitted whole with the owner's key.
  Its 60 rows had first been compared with the collector's own last read, name by name: identical, so no answer's
  numbers could change.
  - The tool returned a receipt for 60 rows after 20.9 seconds. S3 holds the submission once, with the page's address,
    when it was read and received, and the owner's pseudonym.
  - The smoke test's key then asked for a match card: its takers are the ones read at 21:17:35, the submission's time.
  - The next scheduled run, at 21:31, ended without an error after 31.4 seconds and logged its alert check for every
    league.

## What the first submission showed

- **A free collector takes about as long as estimated:** 18.8 seconds for the run and 1.3 for its start, against 21.
- **A collector that was just running may not be quick.** The design counts on 2 seconds for a store that follows
  another run, in a container still warm. This one came 1 minute 49 seconds after a scheduled run ended, and AWS gave it
  a new container all the same. If that happens after a wait for a busy collector too, a submission can end as "not
  confirmed". It's stored by then, or stored once when sent again, so nothing is lost, but the player waits longer. It
  hasn't been seen online.
- **Both get better with `mvp-cold-start`,** the collector's smaller copy, which the owner approved for after round 18.

## Changes to the approved spec

- **Deployed before round 17,** not between rounds (decision 2, the owner: "approve build it and deploy it now before
  round 17").
- **R2.1 and R2.2 made precise while building:** the whole call fits in the endpoint's 60 seconds, its own start
  included; and "not confirmed" is never said as "not stored".

**Going back:** deploy `main` at 7db88d8, the commit before this spec, which also undoes the endpoint's smaller copy
(`mvp-online` task 13). The stored data keeps its format, so the earlier code reads everything.

## Decisions for the owner

1. **Sign `mvp-submissions` off?** Recommendation: yes. AT-1 to AT-10 pass, and the whole path has been seen working
   online. The one case not seen there, a submission that meets a busy collector, is covered by AT-4 and loses nothing.
