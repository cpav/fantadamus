# Spec report: `mvp-online`

2026-12-14 · Phase 3, fourth spec · **Built up to the owner's steps; not yet deployed or signed off**

Fantadamus can now run online, and nothing about it has touched AWS. Each player would add it to their Claude app
as a custom connector, with a key of their own, and install nothing. The home would live in a private S3 bucket. The
round's facts would be collected on AWS on a 15-minute schedule, once a one-off probe shows the sites accept it, and
the alerts would go to each player by e-mail. Everything the agent can build is built, and tested offline: the
AWS account's set-up, the stack, the endpoint, the collector, and the owner's commands that apply, deploy, make
keys and probe. What remains is the owner's: applying, deploying, and both players adding the connector, which is
Phase 3's exit gate.

## What the spec delivered

- **The decisions** (task 1, #224, #225): ADR-0002 (Terraform, checked offline), ADR-0003 (gamegusto's account,
  `eu-north-1`, a deny-first deploy role, two arm64 Lambdas), ADR-0009 (a key per player in a request header),
  ADR-0010 (one probe of the approved pages from AWS), each accepted by the owner on 2026-12-14.
- **The gate** (task 2, #226): Terraform 1.17.3 and tflint 0.66.0 pinned with their checksums; `make check-infra` in
  the quick checks; gamegusto's deny-wins IAM evaluator, typed, with property P3.
- **The bootstrap** (task 3, #227): the state bucket, the boundary, the deploy role, the assume-only user and a
  10 USD budget alarm on `Project=fantadamus`; `make bootstrap` shows the caller and the plan and applies only after
  `yes`. AT-2: 14 escalations refused, `gamegusto-*` refused, the deploy's own job allowed, under IAM's size limit.
- **The home on S3** (task 4, #228): `S3Files` with conditional writes, so two writers never lose a change; the
  lake copied to each Lambda's disk and refreshed only when the collector has written; `--home s3://…` for the
  owner's commands; `make upload-home`.
- **The endpoint** (task 5, #229): the same tools over Streamable HTTP, stateless, behind a key per player (401
  otherwise), the keys' hashes in SSM, replaceable without a deploy. **On fresh copies of the owner's home, 152 of
  152 answers over HTTP behind a key equal stdio's.**
- **Collection and alerts** (task 6, #230): the collection Lambda, the lake's one writer, on the schedule, for an
  answer, and for the probe; nothing requested from AWS until ADR-0010's result names a site; alerts by SNS to
  their player.
- **The stack and the owner's commands** (task 7): the bucket, the Lambdas with bounded roles, the public function
  URL, the schedule, the topic with a filtered subscription per player; `terraform test` against a mock provider,
  and a plan snapshot made offline and compared in CI (AT-6: every resource tagged and prefixed); `make package`,
  `make deploy` (only as `fantadamus-deploy`, after `yes`, then the smoke test), `make key`, `make probe`.
- **The players' guide** (task 8): "Use Fantadamus online" first in the setup guide; the README's commands.

## Acceptance tests

| Test | Result |
|---|---|
| AT-1: the ADRs accepted before the code | Pass |
| AT-2: the bootstrap's policies | Pass |
| AT-3: `Files` on S3, two writers | Pass |
| AT-4: the keys | Pass |
| AT-5: the same answers over HTTP | Pass: 152 of 152 on the owner's home |
| AT-6: the stack's checks, snapshot, tags and prefix | Pass |
| AT-7: the first deploy and its smoke test | **The owner's step** |
| AT-8: the probe's result in ADR-0010 | **The owner's step** |
| AT-9: both players answered from their apps | **The owners' step**, Phase 3's exit gate |
| AT-10: ten CI runs | Pass: median 187 s against the 5-minute budget, none failed |
| AT-11: the docs | Pass |

## The gate

Ten runs, one after another, of [run 49374108174](https://github.com/cpav/fantadamus/actions/runs/49374108174)
(#233's head): its first attempt and nine re-runs, each from its start to the end of its last job. All ten passed.
The median is 187 s (186.5), from 162 to 224 s, under the 5-minute budget (R10.3); `mvp-app` ended at 194 s. The
`static` job now takes about 50 s, twice what it took, because `make check-infra` initialises Terraform and plans
the stack offline for its snapshot. The tests: 2,188 passed and 10 skipped in `make check` on the spec's last branch,
19 of 19 checks.

| Run | Wall | `static` | `tests (1)` | `tests (2)` | `check` |
|---:|---:|---:|---:|---:|---:|
| 1 | 219 s | 49 s | 206 s | 139 s | 10 s |
| 2 | 205 s | 59 s | 184 s | 140 s | 12 s |
| 3 | 164 s | 50 s | 143 s | 121 s | 14 s |
| 4 | 176 s | 46 s | 153 s | 143 s | 15 s |
| 5 | 207 s | 56 s | 187 s | 114 s | 12 s |
| 6 | 181 s | 47 s | 156 s | 139 s | 16 s |
| 7 | 162 s | 48 s | 133 s | 136 s | 17 s |
| 8 | 192 s | 61 s | 158 s | 168 s | 15 s |
| 9 | 178 s | 51 s | 142 s | 147 s | 22 s |
| 10 | 224 s | 51 s | 193 s | 130 s | 23 s |

## The owner's steps, in order

Each shows what it will do and asks before it changes anything. The agent runs none of them.

1. **checkov's rows:** the approval dates in the register (decision 1 below), then `make setup` once, which installs
   checkov into `bin/checkov`.
2. **Private configuration.** Add to `~/.config/fantadamus/private.toml` what `private.example.toml` now lists:
   `[aws]` (the admin and deploy profiles, `eu-north-1`), `[budget]` (10 and your address), `[online]`, `[players]`.
3. **Billing:** activate the `Project` cost-allocation tag, so the budget can count this project's costs.
4. **`make bootstrap`**, with the admin profile: review the plan, type `yes`.
5. **The deploy identity:** make the access key of `fantadamus-terraform` by hand, and a profile that assumes
   `fantadamus-deploy` with it; name that profile as `deploy_profile`.
6. **`make key USER=smoke`**, and put the printed key in `[online] smoke_key`.
7. **`make deploy`:** review the plan, type `yes`. It prints the connector's address and runs the smoke test.
8. **`make key USER=owner`** and **`make key USER=<your friend>`**: hand each key over privately.
9. **`make upload-home`:** your home, once, byte for byte (set `[online] bucket` from step 6 first).
10. **`make probe`:** each approved page read once from AWS. Send the agent the lines it prints (counts by site,
   no content); ADR-0010 gets the result, and the sites that answered go into `[online] read_from_aws`, with one
   more `make deploy`.
11. **Both players add the connector** (the setup guide's first section) and confirm the alerts' e-mail.

## Decisions taken in the spec

- **checkov is in the gate, from a lock of its own** (the owner, 2026-12-15; ADR-0002's second amendment). It pins a
  boto3 the project can't share, so `make setup` installs it into `bin/checkov` from `scripts/tools/checkov/`, and
  the audit reads that lock too. A newer asteval clears two of its advisories; the other five have no fix and are
  allowlisted to 2027-03-15. Of its 30 findings, one is fixed (the state bucket aborts incomplete uploads) and 29
  are skipped in place with a reason: customer KMS keys, a VPC, a second region, X-Ray, code signing and year-long
  logs, each against a stack that costs under 1 USD a month, and the public function URL that ADR-0009 chose. It
  adds about 9 s to the `static` job, which runs beside the longer test jobs.
- **The zip is built for `manylinux_2_28` and deployed from the bucket** (ADR-0003's amendment): DuckDB 2.0 has no
  older arm64 wheel, and at 49.7 MB the zip is at Lambda's limit for a direct upload.
- **What both Lambdas share lives outside `mcp/`** (`web/sites.py`, the lake copy's place in the lake), so
  `mcp/` stays the adapter that mvp-app's AT-3 says it is.

## Tests changed, and why

- `mvp-split-ci`'s AT-7 now checks what its name says, that no check left the gate, so a spec can add one.
- `mvp-app`'s AT-1 names `lake/s3_lake.py`, `mcp/endpoint.py`, `cli/lambda_collect.py` and `web/sites.py`; its
  AT-3 names the HTTP server's modules in `mcp/`; `mvp-gate`'s AT-4 registers P1 and P4 as disk-bound.
- The installer's test of the repository's pins includes Terraform and tflint.

## Cost

Estimated under 1 USD a month at two players (design), against the 10 USD alarm; measured after a month online.

## Open risks

- **Lambda's concurrency quota.** A newer account may allow only 10 concurrent executions, too few to reserve 4
  and 1; `make deploy` would fail at apply, and `endpoint_concurrency` (or a quota increase) fixes it.
- **Between the deploy and the probe's result**, the online facts are those `make upload-home` copied: the probe
  should follow the deploy closely. A site that refuses AWS needs task 7.4, the Mac's inbox, built then.
- **The web adapter's layer in `eu-north-1`:** `make deploy` checks it before applying.

## Decisions for the owner

1. **Approve the register's rows S-016 to S-041** (`docs/quality/suppressions.md`): the five advisories and the
   checkov skips. Until each has its date, the suppression check fails, so the pull request waits on it.
   *Approved by the owner on 2026-12-15: "Approve all 26".*
2. **The deploy is yours, with the steps above, when you're ready.**
3. **After the probe, read from AWS every site that answered?** Recommended: yes, and keep the Mac's schedule only
   for a site that didn't.
