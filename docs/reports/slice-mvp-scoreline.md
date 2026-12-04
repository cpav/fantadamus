# Slice report: `mvp-scoreline`

2026-12-01 · After Phase 2, before Phase 3 · **Signed off by the owner on 2026-12-04** (task 6.6)

A defender's expected rating now follows his match's expected goals, measured from his club's usual, and in the
simulation his rating follows the drawn score, with his club's other defenders. The values were fitted on 2,844 rated
starters across rounds 1 to 13: a defender's rating falls about 0.31 for each goal his team concedes and rises about
0.11 for each it scores, about ±0.6 between a heavy defeat and a clean win, where ±0.15 had been assumed. The owner
approved the defenders' values only, landing for round 14. Midfielders and forwards keep the fixture term, whose values
failed their checks before kickoff, and `KEEPER_BETA` stays 0.35. Player names and the owner's league aren't
reproduced here: the real-data numbers are counts and averages.

## What the slice delivered

| Task | What | Pull request |
|---|---|---|
| 1 | Each role's values per goal, all at 0, and the expected vote measured from his club's usual; with the values at 0 every number is today's | #182 |
| 3 | Each match's score and each player's goals from the ratings page; rounds 1 to 13 read again once from the owner's checkout | #183 |
| 2 | The simulation's votes follow the drawn score, each spread kept | #184 |
| 5 | The answers: the fixture's part of a rating, the club's usual goals, the card's defence line | #185 |
| — | The owner's amendment: each role on its own, the defenders' values only, landing for round 14 | #186 |
| 4 | The fit within each player's own matches, the checks held out and before kickoff, and the proposal | #187 |
| 6 | The defenders' values, the fixture term only for a role without values, what they move, the docs and this report | this one |

Tasks 1 to 5 were built in another session on 1 December; task 6 and the amendment in this one.

What building task 6 found, each settled in it:

- **The set fails before kickoff, the defenders pass.** As designed, the outfield values were one set with the fixture
  term going to 0 for everyone. Before kickoff it was better in round 12 and worse in round 13, so it would have been
  turned down whole. Each role on its own: defenders better in both rounds, midfielders in neither, forwards in neither.
  The owner amended the spec (#186): a role is checked and approved on its own, and a role whose values are approved
  drops the fixture term (`outfield.fixture_effect`).
- **Four tests that isolate an earlier change now pin the defenders' values at 0,** as three of them already pinned the
  cameo share: `mvp-recalibrate`'s AT-9 and `mvp-cameos`' AT-7 (what each change moved), `mvp-rules`' AT-7 (the captain
  comes from the five starters with the highest keys, and on the new values a defender outside them brings 0.02 more),
  and `mvp-alerts`' AT-2 (a two-point nudge reorders the synthetic round's near-tied formations). The tests worked out by
  hand take the starting values (`start_values`), which now include the six values at 0.
- **`make mutate` doesn't run.** Today's dependency update (#177) brought pytest 9.2, whose test items no longer have
  the `_nodeid` that `mutmut` 3.7 reads, so every run stops while collecting its stats. See decision 3.
- **A docstring had slipped off its field:** the card's clean-sheet line sat under `defence_scoreline`. Put back.

## The proposal and the approved values

`fantadamus recalibrate` on a copy of the lake, rounds 1 to 13, from stored facts only (2026-12-01): 2,844 rated
starters whose match's score is known, against a minimum of 1,500.

| Values | Fitted (90% interval) | Held out, rounds 1 to 13 | Before kickoff, rounds 12 and 13 (today → fitted) | Result |
|---|---|---|---|---|
| Defenders, per goal conceded / scored | 0.310 (0.289–0.331) / 0.112 (0.089–0.136) | better in 13 of 13 | 0.561 → 0.514, 0.384 → 0.340 | **Approved** |
| Midfielders | 0.178 / 0.178 | better in 13 of 13 | 0.371 → 0.383, 0.386 → 0.387 | Not proposed |
| Forwards | 0.073 / 0.196 | worse in rounds 3 and 12 | 0.874 → 0.893, 0.728 → 0.747 | Not proposed |
| `KEEPER_BETA` (0.35) | 0.133 (0.082–0.184) | worse in rounds 5, 10 and 13 | — | Stays 0.35 |

Squared errors of the league's rating. The owner approved the defenders' values on 2026-12-01 ("Defenders only") and
asked for them for round 14 ("Now, for round 14"), so round 14 is answered with both the cameo share and these values.
They missed round 14's alert window, which opened on Thursday 3 December at 20:45, because the session building them
ended first; on 4 December the owner chose to land them anyway, that morning ("Now, for tonight"), and to ask for the
lineup again so that the alerts compare with it. The calibration log has the entry.

## Real data

- **The scores** (task 3.3, from the owner's checkout on 2026-12-01): rounds 1 to 13's ratings pages read once each, 13
  requests; all 130 matches have their score, and 2,844 starters with the league's rating have one.
- **With the values at 0** (task 5, on a copy recorded with `main`'s code): of 78 answers, 29 identical, 36 differing
  only in new fields at 0, and 41 in this slice's new fields alone (the club's usual goals, the keepers' terms).
- **What the approved values move,** on round 13's stored facts a minute before its lock, from a copy of the lake:
  - your lineup keeps its formation, captain and vice; one of the eleven and 5 of the 12 bench places change; the
    expected score stays about 70.6, and each threshold's chance moves by 0.6 points at most;
  - of 308 players on the ten cards, no chance of starting moves, and 126 values do, all defenders', by 0.07 on
    average and 0.22 at most; each side's defence line runs from −0.37 to +0.33.

## Numbers

| Measure | Value |
|---|---|
| Tests | 1,837, 10 of them skipped without the private data, as in CI (1,760 at the end of `mvp-cameos`) |
| Coverage | 98.7% of lines and 95.8% of branches; the floor is 90% |
| `make check` (19 checks) | 9.2 minutes on the owner's Mac, the test suite most of it |
| CI per pull request | 223 to 389 s over the last ten; **median 327 s against the 300 s budget** |
| Code | 18,491 lines of product code, 36,910 of tests |
| Agent prompt | unchanged; the two tools' descriptions say how to show the fixture's part |
| Dependencies | none added |

## Mutation testing

`make mutate` stops before its first mutant on pytest 9.2 (above), so task 6's changed functions were broken by hand,
one fault at a time, as the slices did before `mutmut`:

- **10 faults** in `fixture_effect`, `expected_vote`, the model's call to it, the per-role check before kickoff and its
  fit. Six were caught at first. The four that survived each got a test: the model passing the rule on, keepers kept
  out of the check before kickoff, the fitted vote dropping the fixture term, and the check never fitted on the round
  it scores. **All 10 are caught.**
- The pure scoreline tests are now in the mutation set (`pyproject.toml`), for the run once `mutmut` works again.

## Acceptance tests

| Test | Proves | Result |
|---|---|---|
| AT-1 | The expected vote by hand; with the values at 0, today's number | Passed (task 1) |
| AT-2 | Each role's values; a forward's own goals left out; a keeper's as `KEEPER_BETA` | Passed (task 1) |
| AT-3 | The simulation follows the drawn score, each spread kept, the budgets held | Passed (task 2) |
| AT-4 | The ratings page's score and goals, from synthetic pages | Passed (task 3) |
| AT-5 | The rounds played read once each, politely | Passed (task 3), and run for real (3.3) |
| AT-6 | The fit by hand, held out by round and before kickoff, each role on its own | Passed (tasks 4 and 6) |
| AT-7 | The proposal changes nothing; the owner's approval; the log entry; what the values move | Passed; approved 2026-12-01 |
| AT-8 | The answers: the fixture's part, the flip, the card within 15 KB, the prompt unchanged | Passed (task 5) |
| AT-9 | The owner's lake the same with the values at 0; no new dependency; the docs | Passed (tasks 5 and 6) |

P1 to P6 hold.

## Cost

$0: no paid service, no account, no new dependency. Task 3.3 read 13 pages from the approved ratings route, once.

## Open risks

- **Two rounds before kickoff.** The defenders' values beat the fixture term before kickoff in rounds 12 and 13, the
  only rounds with odds held then. Each round from 14 adds one; `fantadamus recalibrate` lists them.
- **Round 14 shows both changes at once.** The cameo share (2026-11-25) never had a round of its own, since Claude
  Desktop's servers ran the old share in round 13; round 14 now brings both. The review after it can't tell them apart.
- **Landed inside round 14's alert window.** Until the owner asks for the lineup again, the schedule's checks compare
  with a call made without the values, so one alert may come from the values themselves, saying "Your call changed".
  Claude Desktop must be restarted for its answers to use them; the schedule starts a fresh process each run.
- **The gate is over its time.** CI's median is 327 s against 300; Phase 3 starts with the gate (`product.md`).
- **`make mutate` is broken** until pytest and `mutmut` agree again (decision 3).

## Decisions for the owner

1. **Sign off this slice?** Signed off on 2026-12-04 ("Sign it off"). Every acceptance test passes, the defenders' values are in with their
   log entry, and what they move on round 13 is small and where it should be.
2. **Restart Claude Desktop (⌘Q, then open it), then ask for your lineup again,** before tonight's 20:45 lock, so
   that round 14's answers use the defenders' values and the alerts compare with them. Only you can.
3. **Fix `make mutate` first in Phase 3's gate work.** Recommendation: yes. Pin pytest below 9.2 in the mutation group,
   or move to a `mutmut` that reads `nodeid`, whichever the lockfile allows on the Intel Mac.

## Next

Phase 3, starting with the gate: the review's two gate changes, its cheaper through-the-tools tests, the mutation set's
gaps and `make mutate` itself. Then the remote endpoint on the platform in `tech.md`.
