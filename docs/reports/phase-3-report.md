# Phase 3 report: online, with nothing to install

2026-12-16 · Specs `mvp-gate`, `mvp-split-ci`, `mvp-app` and `mvp-online` · **Signed off by the owner on 2026-12-16**
("sign off mvp-online and phase 3")

Phase 3 took Fantadamus from the owner's Mac to AWS. Each player adds it to their own Claude app as a custom connector,
with a key of their own, and installs nothing; it works on the web, on a desktop and on a phone. The facts are collected
on AWS every 15 minutes and when an answer needs them, the home lives in a private S3 bucket, and the lineup alerts go
by e-mail. Before the endpoint, three specs made the gate cheaper and faster and turned the code into one application
with thin adapters, so that the server could serve two players from one process. Both players answered from their own
apps on 15 and 16 December 2026, which is the phase's exit gate.

Player figures, names and the owner's league aren't reproduced here: the real-data numbers are counts.

## What Phase 3 delivered

| Spec | What it did | Signed off | Pull requests |
|---|---|---|---|
| [`mvp-gate`](spec-mvp-gate.md) | The review's two gate changes, cheaper through-the-tools tests, the mutation set's two gaps closed, `make mutate` back in two parts | 2026-12-13 | #197 to #204 |
| [`mvp-split-ci`](spec-mvp-split-ci.md) | CI's tests in two jobs that run at once, with coverage added up after them: the median under the 5-minute budget | 2026-12-13 | #207 to #212 |
| [`mvp-app`](spec-mvp-app.md) | One application with thin adapters: every private file behind `Files`, every store from one home, the advice out of `mcp/`, one registry; answers byte-identical at every step | 2026-12-14 | #215 to #221 |
| [`mvp-online`](spec-mvp-online.md) | The endpoint and the collector on AWS, a key per player, the home on S3, the probe, alerts by e-mail, Terraform with its offline checks, and the first deploy | 2026-12-16 | #222 to #245 |

## The exit gate

| Criterion (`quality.md`) | Evidence | Result |
|---|---|---|
| Both users answered from their Claude apps | The decision log online: the owner from 15 December (20:20 UTC), the friend from 16 December (06:22 UTC), each under their own key, with their own league and squad | Met (`mvp-online` AT-9) |
| The first deploy passes its smoke test | 15 December, and after each deploy since: no key refused (401), the tools listed and an answer with the smoke key, the bucket private, encrypted and versioned, the budget in place | Met (AT-7) |
| The phase report: tests, coverage, quality, cost, open risks, a mutation run and the thorough run | This report | Signed off on 2026-12-16 |

## The first days online

The deploy was run step by step on 15 and 16 December. The owner changed the deploy gate first (#235): the agent runs
`make bootstrap` and `make deploy` after the owner approves their plan in chat, and each apply went ahead only if its fresh
plan matched the approved one. The owner made the access key and kept the private configuration; the agent ran the rest.

Six faults came out on the way. Each was fixed with a test that failed first, and deployed with the owner's approval:

| Found | The fault | The fix |
|---|---|---|
| First deploy | The account's Lambda quota was 10, which allows no reserved concurrency | Deployed without reservations for a day (#237); AWS raised the quota to 1,000 the same day, and the caps came back (#242) |
| Second deploy | The zip lacked Fantadamus's own metadata: both Lambdas stopped at start-up | The package writes its `dist-info` (#238) |
| Second deploy | `make deploy` read the stack's outputs without the deploy profile: the smoke test had no address | The outputs are read as the deploy role (#238) |
| Third deploy | The endpoint copied the lake's 2,170 files one at a time at start-up and outlasted its 60 seconds | 32 at a time, with an S3 connection for each: 7 s for the whole lake from the Mac (#239) |
| First morning | The sites named for AWS (`www.fantacalcio.it`) were compared exactly with the allowlist's domains (`fantacalcio.it`): every run refused both Fantacalcio sites | A host under an approved domain counts, as for the fetcher; a name that matches nothing stops `make deploy` (#243) |
| First morning | The night's refused tries counted as the pages' reads, so the schedule found nothing due | A try the allowlist refused is no read (#244) |

Once both fixes of the first morning were live, an answer read the round page at 07:29 UTC on 16 December and the schedule
stored the injuries and the suspensions at 08:31: the online facts have been fresh since. Also on 15 December, at the owner's
request: the `Project` cost tag was found inactive and switched on; the deploy role was given read-only access to its own
functions' logs and metrics (#242); an injury that ends a player's season now reads "out for the season" (#242); the
owner's local connection and the Mac's schedule were switched off; and the docs and presentation pages were brought up to
date (#241).

## Numbers

| Measure | End of Phase 2 | End of Phase 3 |
|---|---|---|
| Tests | 1,724: 1,714 pass, and 10 are skipped without the private data | 2,226: 2,216 pass, and the same 10 are skipped |
| Coverage | 98.8% of lines, 96.1% of branches | 96.7% of lines, 93.1% of branches; the floor is still 90%. The drop is mostly the owner's AWS commands in `scripts/` (the deploy, the keys, the upload, the smoke test), which talk to AWS and are tested through fakes for their logic |
| `make check` | 19 checks, about 9 minutes | 19 checks, the infra check (Terraform, tflint, checkov, the plan snapshot) among them; 5½ to 7 minutes on the owner's Intel Mac |
| CI per pull request | Median 257 s, three runs over the budget | Median 187 s over ten runs (`mvp-online` AT-10), none over it, against the 5-minute budget |
| Code | 17,660 lines of product code, 2,506 of checks and hooks, 33,917 of tests | 19,926 of product code, 3,917 of scripts, 42,655 of tests, 973 of Terraform |
| AWS | Nothing | 39 resources in `eu-north-1`: the bootstrap (14) and the stack (25) |

**Quality.** All 19 checks pass on `main`. No threshold moved in Phase 3, apart from the one rule `mvp-gate` changed with
the owner's approval (a disk-bound property test runs 100 examples in the gate and 500 in the thorough run). Suppressions
added: the five dependency advisories that come with checkov, which runs from a lock of its own, and its 21 skips with
their reasons, all approved by the owner on 2026-12-15 (S-016 to S-041).

## Mutation testing

`make mutate`, both parts, on `main` on 16 December. The engine's part took 8 minutes. The rest took 39 minutes against its
10, because a deploy was building on the same Mac at the time; on a quiet Mac it fits.

| | `mvp-gate`, 12 December | 16 December |
|---|---:|---:|
| Mutants made | 6,370 | 6,327 |
| Caught, of those the fast tests reach | 6,070 of 6,208 (97.8%) | **6,027 of 6,165 (97.8%)** |
| Survived | 138 | 138 |
| Not reached by any fast test: the cadence's parts that read the lake | 162 | 162 |

The survivors are as many as at `mvp-gate`'s full run, where each one in changed code was read and recorded (#202). Since
then the files they're in changed only in `mvp-app`'s moves, with answers byte-identical, and in today's fix to the
collection log, whose mutants are all caught. They weren't read one by one again for this report.

## The thorough run

`make check-thorough` (every property test with 500 examples, and Phase 0's proof that the tools block a bad file) found
two property tests of `mvp-online` over the two-minute limit: P1 (no change lost on S3) and P4 (the lake's copy). Both
started a `moto` S3 for each example. With one S3 for all and a folder for each example, both pass, P1 in 27 s instead of
150, and each still fails when its code is broken on purpose (#244, and this report's branch). The whole run then passed:
151 tests.

## Cost

**$0.014 so far**, by the budget's own count of the costs tagged `Project=fantadamus` since the tag was switched on, on 15
December. The stack is expected to cost under 1 USD a month at two players (`mvp-online`'s design), against the 10 USD
alarm. The questions use each player's own Claude plan, as before. No paid service was added; AWS's quota increase is free.

## Decisions taken in Phase 3

The owner's, besides each spec's requirements, design, tasks and sign-off:

- The gate first, then the split CI, then all five of the review's application changes before the endpoint (2026-11-24 and
  2026-12-13).
- The endpoint as a custom connector with a key per player, a probe before reading from AWS, and alerts by e-mail
  (2026-12-14); ADR-0002, ADR-0003, ADR-0009 and ADR-0010 accepted.
- checkov in the gate, its advisories allowlisted (2026-12-15).
- The agent may run `make bootstrap` and `make deploy` after the owner approves their plan in chat (2026-12-15, #235).
- Deploy without reserved concurrency until AWS raised the quota, then with it (2026-12-15).
- Read all three sites from AWS (2026-12-15, ADR-0010's result).
- Keep the outlets' plain mean for the chance of starting: weighting them like Fantacalcio-Online's page forecast starts
  worse on rounds 10 to 15; re-measure after a few rounds (2026-12-15).

## Open risks

- **The online collector is the only one now.** If a site starts refusing AWS, its reads fail and the collection log shows
  it; a check of the log after each round catches it, and the Mac's schedule can be switched back on.
- **The alerts by e-mail haven't fired for real yet.** Both subscriptions are confirmed. The first chance is round 16's last
  day, before Friday 18 December at 18:30.
- **Calibration and the review on AWS** run for the first time after round 16: worth a look next week.
- **The Mac's copy of the home is no longer kept up to date.** It's a backup as of 15 December; using the Mac install again
  would start from it.
- **The mutation run's second part** needs a quiet Mac to stay inside its 10 minutes.

## Decisions for the owner

1. **Sign off `mvp-online` and Phase 3?** Recommended: yes. The exit gate is met, and the first days' faults are fixed and
   live. *Signed off by the owner on 2026-12-16: "sign off mvp-online and phase 3".*
2. **When to start Phase 4 (v1)?** `product.md` says after the MVP has been used for real rounds. Recommended: play rounds
   16 to 18 online first, then specify v1 with what they show. *The owner, 2026-12-16: "Yes, play first".*

## Next

Rounds 16 to 18 online, a look at the collection log and the first online calibration after each, then v1's requirements.
