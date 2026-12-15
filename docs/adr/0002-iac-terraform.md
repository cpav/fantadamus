# ADR-0002: Infrastructure as code with Terraform, checked offline in CI

- **Status:** Accepted by the owner, 2026-12-14 (Proposed the same day)
- **Deciders:** the owner
- **Specs affected:** `mvp-online` (Phase 3); `engineering-foundation` (its task 10.1, moved here)

## Context

Phase 3 puts Fantadamus on AWS: a bootstrap the owner applies once as admin, and a stack applied by a scoped deploy
role (`mvp-online` design, C2 and C7). The infrastructure must be reviewable as code, planned and policy-checked in CI
with no AWS credentials, and never deployed from CI (`quality.md`'s deploy gate). The owner already runs Terraform in
the same account for gamegusto, with a reviewed bootstrap (state bucket, permissions boundary, deny-first deploy role,
assume-only user) and a deny-wins IAM evaluator (`verify_policy.py`). `tech.md` leans to Terraform ≥ 1.11 for that
reason; this ADR was left open in `engineering-foundation` (task 10.1) and moved to Phase 3.

## Options

| Option | For | Against |
|---|---|---|
| A. Terraform ≥ 1.11 | Reuses gamegusto's reviewed bootstrap, role, boundary and evaluator in the same account; `terraform test` with `mock_provider` plans offline; `tflint` and `checkov` cover lint and policy; plain HCL is easy to review in a pull request | BSL 1.1 licence (fine for our own use; OpenTofu is an MPL-2.0 drop-in); a second language beside Python |
| B. AWS CDK (Python) | The same language as the code; assertion tests in pytest; cdk-nag rule packs | Rebuilds what gamegusto already has; Node.js becomes a build dependency (the CDK CLI); `cdk synth` needs the CDK toolchain in CI |
| C. No IaC: the console or the CLI by hand | Nothing to learn | Nothing reviewable, nothing tested; the deploy gate has no plan to show |

## Decision

**A. Terraform ≥ 1.11**, in `infra/bootstrap/` (local state, applied once by the owner as admin) and `infra/stack/`
(remote state in the bootstrap's bucket, applied as `fantadamus-deploy`). The provider is `hashicorp/aws` `~> 5.70`,
as gamegusto's. CI runs, with no credentials:

- `terraform fmt -check` and `terraform validate`;
- `terraform test` with `mock_provider "aws" {}` for each module;
- `tflint` and `checkov`, each finding fixed or suppressed with a reason and the owner's approval date;
- a normalised plan snapshot of the stack, compared with a fresh plan;
- the deny-wins evaluator on the rendered policies.

Terraform, `tflint` and `checkov` are pinned with their checksums in `tool-versions.toml` and installed by `make setup`.

**The spike** (2026-12-14, Terraform 1.13.1, provider 5.100.0 from a local mirror, no AWS configuration at all): a
scratch module rendered a deploy policy from a `.json.tftpl` template with `templatefile` and `jsonencode`, and
`terraform test` with `mock_provider "aws" {}` planned an `aws_iam_policy` from it. Three assertions passed: S3 scoped
to `fantadamus-*`, a Deny on the deploy role itself, and the `fantadamus-` name. `terraform fmt -check` and `validate`
passed. Result: `1 passed, 0 failed`.

## Consequences

- The bootstrap and its tests are gamegusto's, adapted: the `fantadamus-` prefix, `gamegusto-*` refused by name, and a
  budget, which gamegusto lacks.
- CI downloads the AWS provider from the Terraform registry on `terraform init`; the lock file pins its hashes for
  the platforms used (macOS for the owner, Linux for CI).
- The pull-request gate gains the infrastructure checks; its median must stay under 5 minutes (`mvp-online` R10.3).
- Moving to OpenTofu later is a drop-in if the licence ever matters.

## Amendments

- **2026-12-14, task 2 (the agent's decision, for the owner to confirm at the spec's end):** checkov is left out of
  the gate for now. Added to the lock, its dependencies brought 20 advisories into the dependency audit, some with no
  fix yet (`ecdsa`, `orjson`), which only the owner could allowlist. The checks it would make on this spec's few
  resources (encryption, versioning, public access, TLS only, log retention, the concurrency caps, the URL's
  authentication) are written as `terraform test` assertions instead. It returns when its dependencies are clean.
  Terraform 1.17.3 and tflint 0.66.0 are pinned.
- **2026-12-15, the owner: checkov is in the gate** ("Add it, I'll allowlist"), replacing the amendment above.
  It can't share the project's lock any more: every checkov 3.4 pins `boto3==1.35.49`, and the project's boto3 is
  newer. So it has a lock of its own, `scripts/tools/checkov/` (checkov 3.4.13, the newest older than Dependabot's
  14 days), installed by `make setup` into `bin/checkov`, as ADR-0001's amendment first proposed; the lock and
  audit checks read that lock too, and Dependabot watches it. asteval is raised from checkov's 1.0.6 to 1.0.9,
  which fixes its two advisories. Five others have no fix (ecdsa, and four in orjson through checkov's IAM data):
  they are allowlisted to 2027-03-15, since checkov runs only in the gate, on our own Terraform. `make
  check-infra` runs it once over both modules with no download and no update check, in about 9 s. Its first run
  found 30 findings: one is fixed (the state bucket aborts incomplete uploads), and 29 are skipped where they
  stand, each with its reason; most would add a KMS key, a VPC or a second region, against the stack's cost of
  under 1 USD a month, and two are the public function URL that ADR-0009 chose. The suppression lint now reads
  `#checkov:skip`, and each skip and allowlist entry has a register row for the owner to approve.

## Sources

- [Terraform tests](https://developer.hashicorp.com/terraform/language/tests), and
  [mocks](https://developer.hashicorp.com/terraform/language/tests/mocking): `mock_provider` plans with no credentials.
- [tflint](https://github.com/terraform-linters/tflint) and [checkov](https://www.checkov.io/): lint and policy checks.
- The owner's gamegusto repository, `infra/bootstrap/` and `verify_policy.py` (private): the reused pattern.
- [`tech.md`](../../.kiro/steering/tech.md), "Infrastructure as code" and "Deploy identity".
