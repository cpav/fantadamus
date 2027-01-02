# Implementation Plan: `mvp-online` (Phase 3, fourth spec)

Status: **Approved by the owner, 2026-12-14** ("do all tasks and check at the end of slice") · From the approved
[requirements](requirements.md) and [design](design.md) (2026-12-14)

## How to read and run these tasks

- **One top-level task = one branch = one pull request**, named `<type>/on-<n>-<slug>`. Sub-tasks are the steps inside
  it, each with its own test, written first and seen failing (red → green).
- **Before a task**, run `make task-check TASK=<n> SPEC=mvp-online`. Task 1's branch makes this spec the default.
- **Work in a worktree, never in `~/Documents/fantadamus`:** the owner's schedule runs from that folder on `main`.
- **Tests for this spec** live in an `online/` folder in each test layer they need, and in `tests/infra/` and
  `infra/*/tests/`. No test reaches AWS: `moto` and Terraform's mock providers stand in.
- **Steps marked Owner** are the owner's alone: approving an ADR, applying the bootstrap, deploying, making keys,
  probing, adding a connector. The agent prepares each and stops; it never applies, deploys or reads a page from AWS.
- **Every task that touches the application compares the answers** (`mvp-app`'s answers tool) on a fresh copy of the
  owner's home; the pull request gives the counts.

## Tasks

- [x] 1. The decisions: ADR-0002, ADR-0003, ADR-0009 and ADR-0010
  - Branch: `docs/on-1-adrs` · Depends on: none · ADRs: none
  - [x] 1.1 This spec becomes the current one. ADR-0002 (Terraform ≥ 1.11), with a spike: a scratch module whose policy
    templates render and plan with a mock provider and no credentials, its output recorded.
    - _Requirements: R1.1_
    - _Test: `tests/unit/checks/test_adr_lint.py::test_repo_adrs_pass`; `tests/unit/checks/test_task_check.py`_
  - [x] 1.2 ADR-0003 (the account, `eu-north-1` with each service checked there, the deploy identity, the platform,
    `boto3` and `moto`); ADR-0009 (a key per player); ADR-0010 (the probe's route), status Proposed.
    - _Requirements: R1.1, R1.2, R1.3_
    - _Test: as 1.1_
  - [x] 1.3 **Owner:** approve ADR-0002, ADR-0003 and ADR-0009 (status Accepted), and ADR-0010 for the probe.
    - _Requirements: R1.1, R1.2, R1.3_
    - _Test: **AT-1**: `Status: Accepted` in each; `tests/acceptance/online/test_at1_adrs.py`_
    - 2026-12-14: the owner accepted all four ("Accept all four"), and the tool installs of task 2.

- [x] 2. The toolchain and the infrastructure gate
  - Branch: `chore/on-2-infra-gate` · Depends on: 1 · ADRs: ADR-0002
  - [x] 2.1 Terraform and tflint pinned with checksums in `tool-versions.toml`, installed by `make setup` (checkov
    left out, ADR-0002's amendment);
    `make check-infra` in `make check` and CI's quick job; an empty `infra/` that passes it.
    - _Requirements: R7.2, R10.3_
    - _Test: `tests/unit/checks/test_tool_versions.py`; `tests/unit/checks/test_infra.py` (each module's steps, no
      AWS credentials, a failure named, the make target)_
  - [x] 2.2 The evaluator from gamegusto's `verify_policy.py` as `tests/infra/iam_eval.py`, with its cases.
    - _Requirements: R2.3_
    - _Test: **P3** `tests/property/online/test_iam_eval.py`; `tests/infra/test_iam_eval.py`_
  - [x] 2.3 checkov in `make check-infra` from its own lock, installed by `make setup`; the lock and audit checks
    read that lock; the suppression lint reads `#checkov:skip`; one finding fixed, the others skipped with a reason
    (the owner, 2026-12-15: "Add it, I'll allowlist"). Branch `chore/on-2.3-checkov`.
    - _Requirements: R7.2_
    - _Test: `tests/unit/checks/test_infra.py` (checkov once, offline; a finding named; the setup line);
      `tests/unit/checks/test_suppressions.py` (`#checkov:skip` needs a reason and an approved row);
      `tests/unit/checks/test_audit_allowlist.py` and `test_lockfile.py` (checkov's lock read too)_
  - [x] 2.4 **Owner:** approve the register's rows S-016 to S-041 (the date in each) and the allowlist's five
    entries, then `make setup` once on the Mac.
    - _Requirements: R7.2_
    - _Test: the suppression check passes in `make check` and CI_
    - 2026-12-15: the owner approved all 26 in chat ("Approve all 26"); `make setup` run after the merge.

- [x] 3. The bootstrap, with the budget alarm
  - Branch: `feat/on-3-bootstrap` · Depends on: 2 · ADRs: ADR-0002, ADR-0003
  - [x] 3.1 The state bucket, the boundary and the deploy role from their templates, and the assume-only user;
    `terraform test` with a mock provider.
    - _Requirements: R2.1, R2.2_
    - _Test: `infra/bootstrap/tests/setup.tftest.hcl`; **AT-2**
      `tests/infra/test_deploy_policy.py` (escalation, `gamegusto-*`, its own job, the size limit)_
    - 2026-12-14: `terraform test` 4 passed with a mock provider; the evaluator's AT-2 cases and P3 pass; dropping
      the boundary Deny or widening the home bucket to `*` fails them.
  - [x] 3.2 The budget (amount and e-mail from private configuration, four notifications); `private.example.toml`
    with placeholders only.
    - _Requirements: R2.1, R9.2_
    - _Test: `infra/bootstrap/tests/setup.tftest.hcl` (the budget run); `tests/unit/online/test_private_config.py`_
  - [x] 3.3 `make bootstrap`: shows the caller and the plan, applies only after `yes`.
    - _Requirements: R2.4_
    - _Test: `tests/unit/online/test_apply.py` (stubbed `terraform` and `aws`)_
  - [x] 3.4 **Owner:** activate the `Project` cost-allocation tag; run `make bootstrap` with the admin profile; make the
    access key of `fantadamus-terraform` by hand; configure the `fantadamus-deploy` profile.
    - _Requirements: R2.4_
    - _Test: `terraform output` shows the state bucket, the role and the budget; noted in the report_

- [x] 4. The home on S3
  - Branch: `feat/on-4-s3-home` · Depends on: 1 · ADRs: ADR-0003
  - [x] 4.1 `S3Files` with conditional writes and `ConflictError`; the stores that write whole files merge and retry.
    - _Requirements: R3.1, R3.2_
    - _Test: **P1** `tests/property/online/test_s3_files.py`; **AT-3** `tests/integration/online/test_s3_files.py`_
  - [x] 4.2 The lake copy, refreshed by `lake/_written.json`; `Stores.online`; `--home s3://…` for the owner's commands.
    - _Requirements: R3.3, R3.5_
    - _Test: **P4** `tests/property/online/test_lake_copy.py`; `tests/unit/online/test_home.py`_
  - [x] 4.3 `make upload-home`, which copies the owner's home byte for byte and reports counts.
    - _Requirements: R3.5_
    - _Test: `tests/integration/online/test_upload_home.py` (`moto`)_
    - 2026-12-14: P1 and AT-3 fail when the write's condition is dropped; P4 found that publishing an empty lake
      crashed, fixed. `boto3`, `moto` and the boto3 stubs added; the audit stays clean.

- [x] 5. The endpoint and its keys
  - Branch: `feat/on-5-endpoint` · Depends on: 4 · ADRs: ADR-0009
  - [x] 5.1 The key middleware, the keys from SSM refreshed every five minutes, the endpoint's `user_of`.
    - _Requirements: R4.2, R4.3_
    - _Test: **P2** `tests/property/online/test_keys.py`; **AT-4** `tests/acceptance/online/test_at4_keys.py`_
  - [x] 5.2 `serve --http` with a local keys file; every tool over HTTP; the answers over HTTP equal those over stdio
    on a copy of the owner's home.
    - _Requirements: R4.1, R4.4, R4.6, R8.2_
    - _Test: **AT-5** `tests/integration/online/test_at5_http.py` (in-process), and the counts in the pull request_
    - 2026-12-14: on fresh copies of the owner's home, 152 of 152 answers over HTTP behind a key equal stdio's
      (`answers record --http`).

- [x] 6. Collection and alerts on AWS
  - Branch: `feat/on-6-collector` · Depends on: 4 · ADRs: ADR-0003, ADR-0010
  - [x] 6.1 The collector's handler: `due`, `facts` and `probe`; reads off until ADR-0010 lists a site; the lake
    uploaded and `_written.json` moved after each run.
    - _Requirements: R5.1, R5.2, R5.4_
    - _Test: `tests/integration/online/test_collector.py` (`moto`, a fake fetcher)_
  - [x] 6.2 The endpoint invokes the collector when facts are stale, and answers from what's stored when it's busy.
    - _Requirements: R5.2_
    - _Test: `tests/integration/online/test_on_demand.py`_
  - [x] 6.3 The alerts on SNS, each sent once, per player.
    - _Requirements: R6.1, R6.2_
    - _Test: `tests/integration/online/test_collector.py::test_an_alert_goes_to_its_player_by_sns`_

- [x] 7. The stack, the deploy and the smoke test
  - Branch: `feat/on-7-stack` · Depends on: 3, 5, 6 · ADRs: ADR-0002, ADR-0003
  - [x] 7.1 The bucket, the two Lambdas and their roles, the function URL, the schedule, the topic, the log groups;
    `terraform test`; every resource tagged and prefixed; the plan snapshot.
    - _Requirements: R3.4, R4.5, R7.2, R7.4_
    - _Test: `infra/stack/tests/stack.tftest.hcl`; **AT-6** `tests/infra/test_plan_snapshot.py` (the snapshot, the
      tags, the prefix)_
  - [x] 7.2 `make package`, `make deploy` (the caller checked, the plan, `yes`), `make key`, `make probe`, and the
    smoke test.
    - _Requirements: R4.3, R7.1, R7.3_
    - _Test: `tests/unit/online/test_package.py`, `test_deploy.py`, `test_smoke.py`, `test_serve_http.py` (stubbed
      tools)_
    - 2026-12-14: the real zip, built for `aarch64-manylinux_2_28`: 3,537 files, 118 MB unzipped, 49.7 MB zipped,
      too near Lambda's 50 MB direct upload, so it goes to the bucket under `deploy/`.
  - [x] 7.3 **Owner:** `make deploy`; `make key` for the smoke key and each player; `make probe`. The agent adds the
    probe's result to ADR-0010, and sets the sites read from AWS.
    - _Requirements: R1.3, R5.2, R5.3, R7.1, R7.3_
    - _Test: **AT-7** the smoke test's output; **AT-8** ADR-0010 with the result; both noted in the report_
    - 2026-12-15: the bootstrap applied (14 resources); the first `make deploy` stopped at the reserved concurrency,
      which an account with a Lambda quota of 10 refuses. The owner requested 1,000 and chose to deploy meanwhile
      without reservations: `[online] reserve_concurrency` (`fix/on-7.3-uncapped`; R4.5 amended).
      _Test: `infra/stack/tests/stack.tftest.hcl` (the unreserved run); `tests/unit/online/test_deploy.py`
      (the switch reaches Terraform)_
    - 2026-12-15, the second deploy: applied (8 added, 2 replaced), but both Lambdas stopped at start-up: the zip
      lacked Fantadamus's own metadata, which `web/fetch.py` reads for its version; and `make deploy` read the
      stack's outputs without the deploy profile, so the smoke test had no address. Both fixed
      (`fix/on-7.3-package-metadata`). _Test: `tests/unit/online/test_package.py::test_the_zip_carries_fantadamus_s_own_metadata`;
      `tests/unit/online/test_deploy.py::test_the_outputs_are_read_as_the_deploy_profile`_
    - 2026-12-15, the third deploy: the endpoint never became ready within its 60 seconds: at start-up it copied
      the lake's 2,170 objects one at a time. A refresh now fetches 32 at a time, with an S3 connection for each
      (2,169 files in 6.6 s from the Mac, against about 7 s for every 100 one at a time; `fix/on-7.3-lake-copy`).
      _Test: `tests/unit/online/test_lake_copy_parallel.py`_
    - 2026-12-15: the smoke test passed; the keys made by the owner; `make probe`: 11 of 11 pages answered from AWS,
      and the owner chose to read all three sites from AWS ("Yes, all three"; ADR-0010's result). AT-8:
      `tests/acceptance/online/test_at1_adrs.py::test_at8_the_probes_result_names_each_site_read_from_aws`.
  - [x] 7.4 Only if the probe leaves a site to the Mac: the inbox (`collect --to`), its IAM user, and the collector
    storing it.
    - _Requirements: R5.3_
    - _Test: `tests/integration/online/test_inbox.py` (`moto`)_
    - 2026-12-15: not needed: the probe found every site answering from AWS, so nothing was built.

- [x] 8. Both players online
  - Branch: `docs/on-8-players` · Depends on: 7 · ADRs: none
  - [x] 8.1 The setup guide's "Use Fantadamus online"; the README's commands.
    - _Requirements: R8.1, R10.4_
    - _Test: `tests/unit/test_repo_hygiene.py::test_player_setup_covers_online`_
  - [x] 8.2 **Owner:** `make upload-home`; add the connector; confirm the alerts' e-mail; give the friend their key.
    The friend adds the connector and sets their rules and squad.
    - _Requirements: R3.5, R6.1, R8.3_
    - _Test: **AT-9** both players answered from their own Claude apps, noted in the report_
    - 2026-12-16: both players answered from their own apps, the owner from the 15th, the friend from the 16th.

- [x] 9. The measurements, the docs, the report and the sign-off
  - Branch: `docs/on-9-report` · Depends on: 8 · ADRs: none
  - [x] 9.1 Ten CI runs of the last pull request's head and their median.
    - _Requirements: R10.3_
    - _Test: **AT-10** the times, in the report_
  - [x] 9.2 `tech.md`, `structure.md` (`infra/`, `scripts/smoke/`), the README, `product.md`, and
    `engineering-foundation`'s tasks 10 to 12 and 16 ticked as done here; the cost as measured.
    - _Requirements: R9.1, R10.4_
    - _Test: `tests/acceptance/online/test_at11_docs.py`_
  - [x] 9.3 The report, `docs/reports/spec-mvp-online.md`, and Phase 3's report.
    - _Requirements: R8.3, R9.1, R10.4_
    - _Test: the reports_
  - [x] 9.4 **Owner:** sign the spec and Phase 3 off.
    - _Requirements: all_
    - _Test: the reports_
    - 2026-12-16: signed off by the owner ("sign off mvp-online and phase 3").

- [x] 10. Small follow-ups after the first deploy (the owner, 2026-12-15: "let's close all the small tasks")
  - Branch: `fix/on-10-small-follow-ups` · Depends on: 7 · ADRs: none
  - [x] 10.1 The caps back: AWS raised the Lambda quota to 1,000 the same day, so `[online] reserve_concurrency =
    true` and one `make deploy` restore the endpoint's cap of 4, the collector's one at a time and the on-demand
    collect.
    - _Requirements: R4.5_
    - _Test: `infra/stack/tests/stack.tftest.hcl` (the default runs); the deploy's plan and smoke test_
  - [x] 10.2 The deploy role reads its own functions' logs and metrics and the account's Lambda limits, read-only,
    so that a check after a deploy needs no admin; one `make bootstrap`.
    - _Requirements: R2.2, R2.3_
    - _Test: **AT-2** `tests/infra/test_deploy_policy.py` (its own logs, metrics and limits allowed; gamegusto's
      logs refused; the size limit)_
  - [x] 10.3 An injury the page says ends his season reads "out for the season": the return is next season's first
    month, July, and any return in June or July is said so (`mvp-sources` R3.1's rules, extended).
    - _Requirements: mvp-sources#R3.1_
    - _Test: `tests/unit/sources/test_fcit_unavailable.py::test_the_return_window`;
      `tests/unit/sources/test_news.py::test_when_he_s_back`_
  - [x] 10.4 **Owner's Mac:** its schedule switched off, now that every site is read from AWS (ADR-0010's result).
    - _Requirements: R5.2_
    - _Test: `launchctl print` no longer finds the job_
  - [x] 10.5 The sites named for AWS match the allowlist as the fetcher does: a host under an approved domain counts
    (`www.fantacalcio.it` under `fantacalcio.it`). Found 2026-12-16: `read_from_aws` named the probe's `www.` hosts,
    the gate compared them exactly with the allowlist's domains, and every run since refused both Fantacalcio
    sites. A name that matches no approved site now stops `make deploy`.
    - _Requirements: R5.1, R5.2_
    - _Test: `tests/unit/online/test_sites.py`; `tests/integration/online/test_collector.py::test_a_site_named_is_read_under_the_rules`
      (both forms); `tests/unit/online/test_deploy.py::test_deploy_refuses_a_site_the_allowlist_doesnt_have`_
  - [x] 10.6 A try the allowlist refused is no read: it asked the site nothing, so the page stays due. Found
    2026-12-16, after 10.5: the night's refused tries counted as the pages' reads (`mvp-fixes` C2 counted "not
    allowed" as the collector's own setting), so the schedule found nothing due and the facts stayed a day old.
    - _Requirements: mvp-fixes#R1.2_
    - _Test: `tests/unit/fixes/test_collect_log.py::test_a_try_the_allowlist_refused_is_no_read`_
  - [x] 10.7 P1 and P4 within the thorough run's two minutes: one `moto` S3 for all their examples, each in a folder
    of its own (P1 took 150 s with 500 examples, now 27 s; P4 overran too). Breaking the conditional write still
    fails P1, and a copy that keeps a deleted file still fails P4.
    - _Requirements: R3.1, R3.2, R3.3_
    - _Test: **P1** `tests/property/online/test_s3_files.py` and **P4** `tests/property/online/test_lake_copy.py`
      under `make check-thorough`_

- [x] 11. The alerts miss no news, and a failed check is logged (the owner, 2027-01-01: "Yes, fix both")
  - Branch: `fix/on-11-alert-gaps` · Depends on: 6, 7 · ADRs: none
  - [x] 11.1 Each scheduled run checks the news any run stored in the last 30 minutes, an answer's read included.
    Found 2027-01-01, in round 17's alert window: a player's question stored a new injury list, the next scheduled run
    found the page unchanged, and nothing was checked.
    - _Requirements: R6.3_
    - _Test: `tests/integration/online/test_alert_runs.py::test_news_an_answer_collected_is_checked_at_the_next_scheduled_run`;
      `tests/acceptance/alerts/test_on_demand.py`_
  - [x] 11.2 Each check's result is a line in the run's log, a failed one's error included. `mvp-leagues`' report had
    called this done: AT-4 checked the function's return value, which nothing keeps.
    - _Requirements: mvp-leagues#R4.4_
    - _Test: `tests/integration/online/test_alert_runs.py::test_a_failed_check_is_in_the_runs_log`_

- [x] 12. A request to listen holds no place (the owner, 2027-01-01: "Yes, fix it tonight")
  - Branch: `fix/on-12-listening` · Depends on: 5, 7 · ADRs: none
  - [x] 12.1 A GET is answered 405 at once. Found 2027-01-01 in the endpoint's metrics: since 16 December, 366 requests
    had run to the 60-second limit and 89 had been refused, in moments when all four places were taken. The log doesn't
    give a request's method; on the Mac, a request to listen never ended, while a tool call and a DELETE did at once.
    - _Requirements: R4.7_
    - _Test: `tests/integration/online/test_listening.py`_
  - [x] 12.2 The smoke test asks to listen after each deploy, and fails if the endpoint keeps the connection.
    - _Requirements: R4.7, R7.3_
    - _Test: `tests/unit/online/test_smoke.py::test_an_endpoint_that_keeps_listening_connections_fails_loudly`_

- [x] 13. The endpoint starts on silver alone (the owner, 2027-01-01: "fix the slow start tonight too")
  - Branch: `fix/on-13-silver-only` · Depends on: 4, 5, 7 · ADRs: none
  - [x] 13.1 The endpoint's copy leaves `bronze/` out, and every tool answers as on a whole copy. Found 2027-01-01 in
    the endpoint's log: in 36 hours, 60 of its 78 starts ran past Lambda's 10 seconds, and the first request then ran
    the start again, 14.6 seconds in the one looked at.
    - _Requirements: R3.3, R4.8_
    - _Test: **AT-11** `tests/integration/online/test_silver_only.py`; **P4** `tests/property/online/test_lake_copy.py`_
  - [x] 13.2 A silver-only copy refuses to publish, to open bronze, to store and to rebuild. The collector's copy stays
    whole. A folder with an earlier whole copy's state loses nothing, on disk or on S3.
    - _Requirements: R4.8_
    - _Test: `tests/integration/online/test_partial_copy.py`_
  - [x] 13.3 The start measured without bronze, every answer compared on a fresh copy of the owner's home, and the
    figures in `mvp-submissions`' design corrected.
    - _Requirements: R4.4, R4.8_
    - _Test: the times and the answers' counts, in the pull request; after the deploy, the start in the log_
    - On the owner's Mac: 3.3 seconds instead of 6.1 on a copy of the home of 15 December, 2.8 of them loading Python
      code, and 113 of 113 answers identical. Deployed the same evening: the first start took 3.5 seconds in the log,
      and the smoke test passed (AT-11).

- [x] 14. A failed scoring holds back neither facts nor alerts (the owner, 2027-01-01: "everything you found needs to
  addressed or fixed and deployed before the round tomorrow")
  - Branch: `fix/on-14-scoring` · Depends on: 6, 11 · ADRs: none
  - [x] 14.1 The collector logs a scoring that fails, publishes what it read and checks the alerts. Found by reading the
    code on 2027-01-01; no scoring has failed online so far.
    - _Requirements: R5.5_
    - _Test: `tests/integration/online/test_scoring_fails.py`_

- [x] 15. A newer client's request to listen holds no place either
  - Branch: `fix/on-15-subscriptions` · Depends on: 12 · ADRs: none
  - [x] 15.1 The server doesn't serve `subscriptions/listen`, and says it has nothing to listen for. Found 2027-01-02 by
    watching the endpoint on round 17's day: three requests stayed open, each until the 60-second limit, and for a
    moment all four places were in use. None was refused. On the Mac, the request never ended.
    - _Requirements: R4.7_
    - _Test: `tests/integration/online/test_listening.py`_
  - [x] 15.2 The smoke test asks both ways after each deploy, and fails if the endpoint keeps either.
    - _Requirements: R4.7, R7.3_
    - _Test: `tests/unit/online/test_smoke.py::test_an_endpoint_that_keeps_listening_connections_fails_loudly`_
  - Deployed 2027-01-02 at 08:53 UTC, before round 17's deadline (the owner: "Yes, deploy it"). Seven minutes earlier,
    with all four places held, one request had been refused. After the deploy, the smoke test was refused at once both
    ways it asked to listen.
