# ADR-0003: gamegusto's account, `eu-north-1`, a deny-first deploy role, and a small serverless platform

- **Status:** Accepted by the owner, 2026-12-14 (Proposed the same day)
- **Deciders:** the owner
- **Specs affected:** `mvp-online` (Phase 3); `engineering-foundation` (its task 10.2, moved here)

## Context

Phase 3 needs an AWS account, a region, an identity that deploys without admin rights, and a platform sized to the
data: a lake of about 10 MB after three months, two players, a few hundred questions a month. The owner decided the
account on 2026-10-17 (gamegusto's, isolated by name prefix, boundary and tag-scoped budget) and the platform on
2026-11-24 (the review's R14: the MVP's layout on S3, DuckDB in a Lambda, EventBridge Scheduler, SNS; Iceberg, Glue,
Athena, Lake Formation and Step Functions wait for a measurement). `mvp-online`'s design adds the details recorded
here.

## Options

| Option | For | Against |
|---|---|---|
| A. gamegusto's account, `eu-north-1`, two Lambdas (zip, arm64), S3, SSM, Scheduler, SNS | One account and region the owner already runs; each service is offered there; costs under 1 USD a month; the Lambda runs the same `uvicorn` app as the Mac through the Lambda Web Adapter | A shared account needs the prefix, the boundary and the deny statements to hold, which the evaluator tests |
| B. A new account in an AWS Organization | Hard isolation | An organization to set up and pay attention to, for two players |
| C. The lakehouse in `tech.md`'s v1 section (Iceberg, Glue, Athena) | Ready for many users | Athena answers in seconds, not for a chat; cost and machinery a 10 MB lake doesn't need |
| D. A container image on ECR instead of a zip | Larger dependencies fit | ECR is not in the agreed services; the zip fits (DuckDB's library is about 52 MB) |

## Decision

**A.**

- **Account:** gamegusto's (owner decision, 2026-10-17). Every resource is named `fantadamus-*` and tagged
  `Project=fantadamus`, `Environment`, `Spec`, `ManagedBy`.
- **Region:** `eu-north-1` (Stockholm), where gamegusto runs. Lambda with function URLs, S3 (with conditional writes),
  SSM Parameter Store, SNS, CloudWatch Logs and EventBridge Scheduler are all offered there; AWS Budgets is global.
- **Deploy identity:** the bootstrap, applied once by the owner with the admin profile, creates the assume-only user
  `fantadamus-terraform`, whose only right is to assume `fantadamus-deploy` (sessions of at most one hour). That
  role's Allows are scoped to `fantadamus-*`; its Denies stop it changing its own role, policy, boundary or user,
  creating a role without the boundary, or passing a role to anything but Lambda and Scheduler. The owner makes the
  user's access key by hand; Terraform never creates one. `aws sts get-caller-identity` is shown before any apply.
- **Platform:**
  - `fantadamus-mcp`: Python 3.12 on arm64 from a zip, behind a function URL (`AuthType NONE`; the app checks each
    player's key, ADR-0009), with the AWS Lambda Web Adapter layer (`LambdaAdapterLayerArm64`, version 30, published
    by AWS in account 753240598075) running `uvicorn`;
  - `fantadamus-collect`: the same zip, a plain handler, reserved concurrency 1, the lake's one writer;
  - one private bucket for the home, SSM SecureStrings under `/fantadamus/keys/`, one SNS topic, one schedule.
- **Packages:** `boto3` joins the runtime dependencies (S3, SSM, Lambda, SNS); `moto` joins the test dependencies, as
  `tech.md` names it. No other package.

## Consequences

- The web adapter's page names no region list; `make deploy` checks the layer version exists in `eu-north-1`
  (`aws lambda get-layer-version-by-arn`) before it applies, and stops with what to do if it doesn't.
- The zip is built for `aarch64-manylinux_2_28` with `uv pip install --only-binary :all:`, so no compiler is needed.
  *Amended in task 7, 2026-12-14:* `manylinux2014` at first; DuckDB 2.0 has no arm64 wheel that old, and Lambda's
  Python 3.12 runs on Amazon Linux 2023 (glibc 2.34), which `manylinux_2_28` fits.
- The shared account's safety rests on the deploy policy: the evaluator's tests (escalation, `gamegusto-*`, the
  deploy's own job, the size limit) run in CI on every change to it.
- Moving to the v1 lakehouse, or to another account, is a later ADR, when a measurement asks for it.
- *Amended 2026-12-15, the first deploy:* the account's Lambda quota is 10 concurrent executions, which allows no
  reserved concurrency. The owner requested 1,000 and deployed meanwhile without reservations (`[online]
  reserve_concurrency = false`; the design's as-deployed note on C3); both return when AWS raises the quota.

## Sources

- [Amazon EventBridge Scheduler endpoints and quotas](https://docs.aws.amazon.com/general/latest/gr/eventbridgescheduler.html):
  `scheduler.eu-north-1.amazonaws.com`.
- [Amazon S3 conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html) and
  [If-Match for general purpose buckets](https://aws.amazon.com/about-aws/whats-new/2024/11/amazon-s3-functionality-conditional-writes):
  412 for the losing writer.
- [AWS Lambda Web Adapter, zip packages](https://aws.github.io/aws-lambda-web-adapter/getting-started/zip-packages.html):
  the layer ARNs (version 30), `AWS_LAMBDA_EXEC_WRAPPER=/opt/bootstrap`, a startup script as the handler.
- [`tech.md`](../../.kiro/steering/tech.md): the account (2026-10-17), the platform (2026-11-24), the deploy identity.
- [The review before Phase 3](../reports/review-before-phase-3.md), R14.
