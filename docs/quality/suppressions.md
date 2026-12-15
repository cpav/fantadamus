# Suppression register

Every suppression in the repository has exactly one row here: a `# noqa`, a `# type: ignore`, a skipped
or `xfail` test, a ruff per-file ignore, a gitleaks allowlist entry, or a dependency-audit exception
(requirements R6.1–R6.7). The suppression lint (`scripts/checks/suppressions.py`) fails on a suppression
without a row, and on a row whose approval date is blank.

**Agents may propose a row but leave "Approved" blank. Only the owner fills it in.**

| ID | Path | Rule | Reason | Approved |
|---|---|---|---|---|
| S-001 | `scripts/checks/_common.py` | ruff `S603` | The shared check runner executes fixed argument lists built by the checks, never shell strings | 2026-10-24 |
| S-002 | `scripts/tools/install.py` | ruff `S310` | Downloads only HTTPS URLs from `tool-versions.toml`, and verifies each against its pinned SHA-256 before use | 2026-10-24 |
| S-005 | `tests/**` | ruff `S101` | Plain `assert` is how pytest tests assert; configured in `pyproject.toml` per-file-ignores | 2026-10-24 |
| S-009 | `scripts/checks/run_all.py` | ruff `S603` | `make check` runs the fixed commands defined in this module | 2026-10-25 |
| S-010 | `config/audit-allowlist.toml` | audit `PYSEC-2026-3552` | cryptography 48.0.1 on the Intel Mac only; PKCS#7 decryption, unused by Fantadamus; risk accepted by the owner (option B); renewed every three months, now to 2027-01-26 | 2026-10-26 |
| S-011 | `config/audit-allowlist.toml` | audit `PYSEC-2026-3553` | cryptography 48.0.1 on the Intel Mac only; X.509 path building, unused by Fantadamus; risk accepted by the owner (option B); renewed every three months, now to 2027-01-26 | 2026-10-26 |
| S-012 | `config/audit-allowlist.toml` | audit `PYSEC-2026-3554` | cryptography 48.0.1 on the Intel Mac only; X.509 name constraints, unused by Fantadamus; risk accepted by the owner (option B); renewed every three months, now to 2027-01-26 | 2026-10-26 |
| S-013 | `tests/contract/test_real_pages.py` | pytest `skip` | Real pages can't be committed to the public repository (`structure.md`), so the check runs only where the owner has saved them under the git-ignored `data/private/pages/`, and is skipped elsewhere, CI included (mvp-collect task 3.3) | 2026-10-31 |
| S-014 | `src/fantadamus/engine/simulate.py` | ruff `S311` | The simulation needs a seeded generator so that the same facts give the same lineup (`mvp-lineup` R4.6); nothing it draws is a secret, and the standard library's is the only one without a new dependency | 2026-11-04 |
| S-015 | `src/fantadamus/cli/notify.py` | ruff `S603` | An alert is shown through macOS's own `/usr/bin/osascript`: a fixed command at an absolute path, with the alert's text passed as arguments to a fixed script, never as code (`mvp-alerts` C6, decision 1, approved in chat) | 2026-11-15 |
| S-016 | `config/audit-allowlist.toml` | audit `PYSEC-2026-1325` | ecdsa 0.19.2, through checkov: a timing attack on signing; checkov only verifies external checks' signatures and loads none. No fix released; checkov runs only in the gate, on our own Terraform; to 2027-03-15 | 2026-12-15 |
| S-017 | `config/audit-allowlist.toml` | audit `PYSEC-2026-4403` | orjson 3.13.0, through checkov's IAM data (policy_sentry): colliding keys in untrusted JSON; it reads only its bundled data. No fix released; checkov runs only in the gate, on our own Terraform; to 2027-03-15 | 2026-12-15 |
| S-018 | `config/audit-allowlist.toml` | audit `PYSEC-2026-4404` | orjson 3.13.0, through checkov's IAM data: overflow on serialising untrusted lists; it handles none. No fix released; checkov runs only in the gate, on our own Terraform; to 2027-03-15 | 2026-12-15 |
| S-019 | `config/audit-allowlist.toml` | audit `PYSEC-2026-4405` | orjson 3.13.0, through checkov's IAM data: a released memoryview passed to `loads`; it passes none. No fix released; checkov runs only in the gate, on our own Terraform; to 2027-03-15 | 2026-12-15 |
| S-020 | `config/audit-allowlist.toml` | audit `PYSEC-2026-4406` | orjson 3.13.0, through checkov's IAM data: overflow on serialising untrusted nested arrays; it handles none. No fix released; checkov runs only in the gate, on our own Terraform; to 2027-03-15 | 2026-12-15 |
| S-021 | `infra/bootstrap/roles.tf` | checkov `CKV_AWS_273` | Tech.md's deploy identity: an assume-only user whose key the owner makes by hand; SSO would be a new service for two players | 2026-12-15 |
| S-022 | `infra/bootstrap/roles.tf` | checkov `CKV_AWS_40` | Its one statement allows only sts:AssumeRole on the deploy role; a group would be one more IAM resource to guard | 2026-12-15 |
| S-023 | `infra/bootstrap/state.tf` | checkov `CKV2_AWS_62` | Nothing acts on a change to the state: Terraform reads it on each run | 2026-12-15 |
| S-024 | `infra/bootstrap/state.tf` | checkov `CKV_AWS_18` | Only Terraform reads it, and versioning keeps every state; access logs would need a bucket of their own | 2026-12-15 |
| S-025 | `infra/bootstrap/state.tf` | checkov `CKV_AWS_144` | One region: the state is versioned, and the stack can be imported again | 2026-12-15 |
| S-026 | `infra/bootstrap/state.tf` | checkov `CKV_AWS_145` | SSE-S3 encrypts it at rest; a customer key costs 1 USD a month, and the roles and the boundary would need KMS rights | 2026-12-15 |
| S-027 | `infra/stack/alerts.tf` | checkov `CKV_AWS_26` | An alert says only that a call changed, no secret; a KMS key would need KMS rights in the collector's role and the boundary | 2026-12-15 |
| S-028 | `infra/stack/bucket.tf` | checkov `CKV2_AWS_62` | Nothing acts on a change to the home: the endpoint reads the collector's marker | 2026-12-15 |
| S-029 | `infra/stack/bucket.tf` | checkov `CKV_AWS_18` | Versioning keeps 30 days of old versions; access logs would need a bucket of their own | 2026-12-15 |
| S-030 | `infra/stack/bucket.tf` | checkov `CKV_AWS_144` | One region: the home is versioned, and the round's facts can be collected again | 2026-12-15 |
| S-031 | `infra/stack/bucket.tf` | checkov `CKV_AWS_145` | SSE-S3 encrypts it at rest; a customer key costs 1 USD a month, and the roles and the boundary would need KMS rights | 2026-12-15 |
| S-032 | `infra/stack/functions.tf` | checkov `CKV_AWS_338` | 14 days by design: enough to look into a round, without keeping who asked what for a year | 2026-12-15 |
| S-033 | `infra/stack/functions.tf` | checkov `CKV_AWS_158` | CloudWatch encrypts logs at rest by default; a customer key costs 1 USD a month | 2026-12-15 |
| S-034 | `infra/stack/functions.tf` | checkov `CKV_AWS_50` | One function per request, nothing to trace across; tracing would need X-Ray rights in the role and the boundary | 2026-12-15 |
| S-035 | `infra/stack/functions.tf` | checkov `CKV_AWS_117` | No private resource to reach; inside a VPC it would need a NAT gateway, about 35 USD a month, to reach AWS and the sites | 2026-12-15 |
| S-036 | `infra/stack/functions.tf` | checkov `CKV_AWS_173` | Its variables hold names and addresses, no secret (the keys' hashes are in SSM); Lambda encrypts them at rest with its own key | 2026-12-15 |
| S-037 | `infra/stack/functions.tf` | checkov `CKV_AWS_272` | Only the owner's `make deploy` uploads the zip, built from the lock; signing would need AWS Signer | 2026-12-15 |
| S-038 | `infra/stack/functions.tf` | checkov `CKV_AWS_116` | `mcp` is called synchronously through its URL: a failure goes back to the caller, never to a queue; `collect` is called by the schedule every 15 minutes, with no retry: the next run reads what's due anyway | 2026-12-15 |
| S-039 | `infra/stack/functions.tf` | checkov `CKV_AWS_258` | Claude's custom connectors can't sign AWS requests: each request carries a player's key, which the function checks (ADR-0009) | 2026-12-15 |
| S-040 | `infra/stack/functions.tf` | checkov `CKV_AWS_301` | The function URL is public by design; every request needs a player's key (ADR-0009) | 2026-12-15 |
| S-041 | `infra/stack/schedule.tf` | checkov `CKV_AWS_297` | Its input is a fixed {due = true}, no secret; a customer key costs 1 USD a month | 2026-12-15 |
