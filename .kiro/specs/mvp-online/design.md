# Design Document: `mvp-online` (Phase 3, fourth spec)

Status: **Approved by the owner, 2026-12-14** ("do all tasks and check at the end of slice") · From the approved
[requirements](requirements.md) (2026-12-14, with all three recommendations)

## Overview

Two Lambdas, one bucket, one schedule and one topic, in the account gamegusto already uses, deployed by the owner:

```text
player's Claude app ──HTTPS + Authorization: Bearer <key>──▶ fantadamus-mcp (Lambda, function URL)
                                                              │ the key's hash → the player (SSM, /fantadamus/keys/)
                                                              │ private files: S3Files on the bucket
                                                              │ the lake: a copy in /tmp, refreshed when it changed
                                                              └─ facts stale? ──invoke──▶ fantadamus-collect
EventBridge Scheduler, every 15 min ──invoke──▶ fantadamus-collect (Lambda, one at a time)
                                                 reads due pages (ADR-0004's rules), stores them in the lake on S3,
                                                 checks alerts ──▶ SNS topic fantadamus-alerts ──e-mail──▶ each player
```

The application is `mvp-app`'s, unchanged: the same `build_app`, the same tools, the same answers. What this spec adds
is everything around it:

- `Files` on S3;
- the lake copied to the Lambda's disk;
- an HTTP entry point with a key check;
- a collection entry point;
- the Terraform for the bootstrap and the stack, with its offline checks;
- the owner's commands to apply, deploy, add a key and probe.

Nothing reaches AWS until the owner applies the bootstrap and deploys the stack.

## What it builds on

- **`mvp-app`:** `Files` (read, write, append, list), every store from one home, `build_app(stores, config, clock,
  ...)`, and each tool asking `app.advisor(user_of(ctx))`. The local server's `user_of` returns its `--user`; the
  endpoint's returns the player its key names.
- **The MCP SDK in `uv.lock`** (`mcp` 2.3.0): `MCPServer`'s Streamable HTTP app (`stateless_http`, `json_response`),
  and `ServerRequestContext.request`, the HTTP request a tool's context carries. `uvicorn` serves it.
- **`mvp-store`:** a lake table out of step with bronze is rebuilt from it, so a lake copied whole is consistent.
- **`mvp-alerts`:** the alert check and its log. **`mvp-next-round`:** `collect --due` and its cadences.
- **gamegusto's `infra/bootstrap/`:** the boundary, the deny-first deploy role, the assume-only user and
  `verify_policy.py`, a deny-wins IAM evaluator. gamegusto has no budget; this bootstrap adds one.

## Components

### C1. The ADRs (R1)

Written in task 1, each with its options, costs and sources, approved by the owner before the code that needs it.

- **ADR-0002, infrastructure as code: Terraform ≥ 1.11.** It reuses gamegusto's reviewed bootstrap, deploy role,
  boundary and evaluator in the same account. The offline toolchain:
  - `terraform fmt`, `validate`, and `terraform test` with `mock_provider`;
  - `tflint` and `checkov`;
  - a normalised plan snapshot.

  The ADR records a spike showing the policy templates render and plan with no credentials. CDK's Python tests and
  cdk-nag are the alternative considered.
- **ADR-0003, account, region, deploy identity and platform.**
  - **Account:** gamegusto's (2026-10-17). **Region:** `eu-north-1`, where gamegusto runs. Every service below is
    offered there; the ADR records the check.
  - **Identity chain:** the bootstrap, then the assume-only user `fantadamus-terraform`, then the role
    `fantadamus-deploy`, with sessions of at most one hour.
  - **Platform:** `tech.md`'s, with this design's choices. The Lambdas run on arm64 from a zip. The endpoint uses the
    AWS Lambda Web Adapter layer, so the same `uvicorn` app runs on the Mac and in the Lambda. Keys are hashes in SSM
    Parameter Store.
- **ADR-0009, signing in: a key per player** in the `Authorization` header (the owner, 2026-12-14). It records:
  - the options found: none, a request-header key, and OAuth with CIMD, dynamic registration or the player's own
    client;
  - what OAuth would need: RFC 9728 metadata, an authorization server, PKCE S256, and Claude's callback URL;
  - why a key fits two players, and when to move to OAuth: more players, or a key passed around.
- **ADR-0010, reading the approved pages from AWS.** It extends ADR-0006's route to AWS addresses for one probe
  (C9), under ADR-0004's rules. It is approved before the first deploy. The probe's result is added to it, site by
  site, with what follows (R5.2, R5.3).

### C2. The bootstrap (R2)

`infra/bootstrap/`, adapted from gamegusto's, applied once by the owner with the admin profile; local state,
git-ignored.

- `state.tf`: the state bucket `fantadamus-tfstate-<account>`, encrypted, versioned, TLS-only, with Block Public
  Access.
- `boundary.tf` and `deploy.tf`: rendered from `boundary.json.tftpl` and `deploy.json.tftpl`.
  - Every Allow is on `fantadamus-*` ARNs. The services are S3, Lambda, IAM roles for the Lambdas, SSM under
    `/fantadamus/`, EventBridge Scheduler, SNS, CloudWatch Logs, and Budgets read.
  - The Denies:
    - no change to its own role, policy, boundary or user;
    - no role created without the boundary;
    - `iam:PassRole` only to `lambda.amazonaws.com` and `scheduler.amazonaws.com`;
    - no `ssm:GetParameter` on `*`.
- `terraform_user.tf`: the assume-only user. Terraform creates no access key; the owner makes it by hand (`tech.md`).
- `budget.tf`: an AWS Budgets cost budget filtered on `Project=fantadamus`. The amount (10 USD) and the e-mail come
  from private configuration. It notifies at 50%, 80% and 100% of actual cost, and at 100% forecast.
- `make bootstrap`: shows `aws sts get-caller-identity` and the plan, and applies only after the owner types `yes`.

**The evaluator.** gamegusto's `verify_policy.py` moves to `tests/infra/iam_eval.py`, with its cases and new ones:

- escalation (create a role without the boundary, edit the deploy policy, pass a role to EC2) is refused;
- the blast radius stops at `fantadamus-*`, with `gamegusto-*` refused by name;
- the deploy's own job (create the bucket, the Lambdas, the schedule, the topic, the parameters) is allowed;
- the rendered policy stays under 6,144 characters.

The templates render offline with `terraform console` on mock values.

### C3. The home on S3 (R3)

- **`S3Files`** (`lake/s3_files.py`) implements `Files` on one bucket and prefix, with `boto3`:
  - `read` is a `GetObject` that remembers each object's ETag;
  - `write` is a `PutObject` with `If-Match` on the remembered ETag, or `If-None-Match: *` for a new file;
  - `append` reads, adds the line and writes with `If-Match`;
  - `list` is a `ListObjectsV2`.

  A precondition failure (412) means another writer got there first: `append` reads again and retries, up to five
  times. `write` raises `ConflictError`, and the store that called it reads, merges and writes again. The stores that
  write whole files (rules, squads, fielded lineups) are one player's own, so a conflict needs that player in two
  conversations at once. No change is lost silently (R3.2).
- **The lake.** DuckDB reads a local folder; the endpoint keeps a copy of the lake in `/tmp/home/lake`.
  - After each run, the collector writes `lake/_written.json`, holding a counter and the run's time.
  - Each request reads that object first: one `GetObject`. When the counter has moved, the endpoint copies the
    objects whose ETags changed, 32 at a time (*as deployed, 2026-12-15:* one at a time, a cold copy of the lake's
    2,170 objects outlasted the endpoint's 60 seconds).
  - Nothing else is downloaded at run time: no DuckDB extension, no `httpfs` (R3.3).

  The lake is about 10 MB; the Lambda's `/tmp` holds 512 MB by default.

  *Amended 2027-01-01 (R4.8, task 13):* the endpoint copies `silver/` only, 45 of the lake's 3,478 files that night. It
  never read the rest, `bronze/`, one file for every read ever stored, and copying them had made its start outlast
  Lambda's 10 seconds: in the 36 hours before, 60 of 78 starts did, and each ran again inside a player's request.
  - `LakeCopy(..., silver_only=True)` lists and fetches `silver/` alone, and keeps its own state file. A folder where a
    whole copy was made before is no trouble: that copy's state and its bronze files stay as they are, unread.
  - Publishing deletes from S3 what a copy lacks, so a silver-only copy refuses to publish. Its `LakeStore` refuses to
    open bronze, and to take the lake's lock, which every store and every rebuild takes first: a table rebuilt without
    its records would be empty. `Stores.online` takes the copy itself, so the two can't disagree.
  - The collector's copy stays whole: it stores, rebuilds and publishes. So does the owner's commands' (`--home s3://…`).
- **One writer of the lake: the collector,** with reserved concurrency 1. The endpoint never writes the lake. When an
  answer needs fresher facts, it invokes the collector and waits, as the local server collects inside the answer
  today. A throttled invoke, because the schedule's run is in progress, answers from what's stored, with the refresh
  plan.

  *As deployed, 2026-12-15:* the account's Lambda quota is 10, and AWS keeps 10 unreserved, so it refuses any
  reservation; the first `make deploy` stopped there. The owner requested a quota of 1,000 and chose to deploy
  meanwhile with `[online] reserve_concurrency = false`: both functions run unreserved, the account's limit
  bounds a flood (R4.5, amended), and the endpoint gets no `FANTADAMUS_COLLECTOR`, so it never invokes the
  collector. Only the schedule runs it, and a run's 5-minute timeout can't reach the next run 15 minutes later:
  the lake keeps one writer. An answer then uses facts up to 15 minutes old. Once AWS raises the quota, `true`
  and one more `make deploy` restore the reservations and the on-demand collect.

  *Amended 2027-01-01 (`mvp-submissions`):* the submit tools stored a fact in the endpoint's own copy, where one container
  alone saw it until the next refresh. The endpoint now hands each submission to the collector, waits up to 40 seconds
  while it's busy, and says a fact is stored only once it's published. Its copy holds only what was published.
- **`Stores.online(bucket, prefix, lake_copy)`** beside `Stores.at(home)` builds every store on `S3Files`, and the
  lake on the copy. The command line gains `--home s3://<bucket>/<prefix>` for the owner's commands, which use the
  same constructor.
- **Moving the owner's home:** `make upload-home` copies `data/local/` to the bucket's `home/` prefix, file by file,
  keeping bytes. It skips the copy of the lake from before `mvp-app` and reports the count, as `mvp-app`'s move did.
  The friend's rules and squads are set again through the tools, from their league profile, as `product.md` allows.

### C4. The endpoint and its keys (R4)

- **The ASGI app** (`mcp/http.py`): `MCPServer` with `stateless_http=True` and `json_response=True`, wrapped in one
  middleware that checks the key before MCP sees the request.
  - It reads `Authorization: Bearer <key>`, hashes the key with SHA-256, and compares the hash with the known ones
    using `hmac.compare_digest`.
  - On a match, it puts the player's user on the request's state. Without one, it answers 401 with
    `WWW-Authenticate: Bearer`, and no tool runs (R4.2).
  - The endpoint's `user_of(ctx)` reads the user from `ctx.request_context.request.state`.
  - *Amended 2027-01-01 (R4.7, task 12):* a GET, with which a client asks to listen, is answered 405 at once, after the
    key check. The SDK keeps it open, even stateless, for messages this server never sends, and the function URL,
    which buffers, could only deliver them at the end. Each held one of the four places for the function's 60 seconds.
  - *Amended 2027-01-02 (R4.7, task 15):* a client on MCP's version of 2026-07-28 asks with a POST, `subscriptions/listen`,
    which the SDK answers with a stream even with `json_response=True`. `AdvisorServer` turns the SDK's subscriptions off:
    its capabilities say `listChanged: false`, so a client has no reason to ask, and one that does gets 404 at once.
- **Keys** (`mcp/keys.py`): each player's key hash is a SecureString parameter, `/fantadamus/keys/<user>`.
  - The endpoint reads the path when it starts and again at most every five minutes, so a replaced or withdrawn key
    takes effect within five minutes, with no deploy (R4.3).
  - `make key USER=<user>` makes a key with `secrets.token_urlsafe(32)` (256 bits), stores its hash, and prints the
    key once, for the owner to hand over.
  - No key or hash is logged; the decision log names the user, as it does on the Mac.
- **Locally**, `fantadamus serve --http --port 8787` runs the same app under `uvicorn`, with the keys from a git-ignored
  file. It is for development, and for AT-5's comparison over HTTP. `fantadamus serve` on stdio is unchanged (R4.6).
- **The Lambda** `fantadamus-mcp`:
  - arm64 Python 3.12, 1,024 MB, a 60-second timeout, and reserved concurrency 4 (R4.5);
  - the Lambda Web Adapter layer runs `uvicorn` on the same app;
  - a function URL with `AuthType NONE`: the app does the authentication, since Claude can't sign a request with AWS
    credentials;
  - CloudWatch logs kept 14 days, holding the request's path, status and duration, never its body or headers.

- *As built in task 5, 2026-12-14:* the key check is ASGI middleware in front of the SDK's app, and the endpoint's
  `user_of` maps the same `Authorization` header to its player through the same `Keys`, so nothing passes between
  them. `mcp/endpoint.py` builds the Lambda's app from its environment (`FANTADAMUS_BUCKET`, `FANTADAMUS_ROOT` for
  the zip's `config/` and `docs/`). Until ADR-0010's result, that app has no collector and no page reader, so
  `collect` and `read_page` aren't served (R5.1); calibration is the collector's. `scripts/tools/keys.py` makes a
  key into a local file or SSM; `serve --http` listens on 127.0.0.1 only.

### C5. Collection on AWS (R5)

- **The collector** `fantadamus-collect` (`cli/lambda_collect.py`): a plain handler, with reserved concurrency 1.
  - It copies the lake to `/tmp` (*amended 2027-01-01, `mvp-cold-start`:* all but `bronze/`, whose records it lists and
    fetches only when it opens them), runs what `collect --due` runs, uploads the files it wrote, writes
    `lake/_written.json`, and then runs the alert check (C6).
  - The endpoint invokes it with `{"facts": [...]}` for an answer; the schedule invokes it with `{"due": true}`.
  - It runs for at most five minutes, at 1,024 MB.
  - *Amended 2027-01-01 (R5.5, task 14):* a scoring that fails is logged and the run goes on. Before, its error ended the
    run between reading and publishing: the pages counted as read, their facts were lost until they were due again, and
    no run checked an alert until the scoring worked.
- **The schedule:** EventBridge Scheduler, `rate(15 minutes)`, invoking the collector. `collect --due` decides which
  pages are due, at `mvp-next-round`'s cadences, as on the Mac.
- **The robots cache, the collection log and the reading list** live in the home on S3, as on the Mac. The reading
  list's pages are the approved ones; the user agent and the one-request-a-second limit are unchanged (R5.4).
- **Before the probe's result (R5.1),** the collector's reads are off: `FANTADAMUS_READ_FROM_AWS=0` in its
  environment. The endpoint then answers from what the owner's Mac has uploaded, naming in its refresh plan the facts
  a page would give. After the probe, the variable lists the sites ADR-0010 allows.
- **A site that doesn't answer from AWS (R5.3)** stays on the owner's Mac. The Mac's schedule runs
  `collect --due --fact <fact> --to s3://<bucket>/home/inbox/`, which reads the page as today and writes each
  submission's payload, with its envelope, into the inbox. The collector stores the inbox through the same submit
  path at its next run, then deletes what it stored, so the lake keeps one writer. The Mac writes with its own
  credentials: an IAM user allowed only `s3:PutObject` on the inbox prefix, whose access key the owner makes by hand.
  This part is built only if the probe finds such a site.

- *As built in task 6, 2026-12-14:* the gate on reading is the fetcher's allowlist itself: in the Lambda it is the
  approved hosts that `FANTADAMUS_READ_FROM_AWS` names, so a page outside it is refused before any request,
  whoever asks. The endpoint's collector is `RemoteCollector`, behind a `Collects` protocol (`reads`, `collect`)
  that the advisor now takes; it is built, with `read_page` on the same named sites, only once a site is named.
  `LakeCopy.publish` leaves the marker where it was when nothing changed, so a quiet run costs the readers nothing.
- *Amended 2027-01-01 (`mvp-submissions`):* the endpoint also invokes the collector with `{"submit": {…}}`, one fact a
  player's Claude read. The collector stores it once, publishes it and returns its receipt. The inbox above was never
  built: the probe found no site that needed it.
- *Amended 2027-01-01 (`mvp-cold-start`): a smaller copy for the collector too.* A cold run copied all of the lake's 3,478
  files: most of its 20 seconds, 0.4 more each day, and about 10 million S3 reads a month where the cost table below
  expected 100,000, an estimated 4 USD a month. Now it lists `bronze/`, and fetches a record only to check a repeated
  submission or to write a table again. Publishing refuses to delete or replace a record. How it stays safe, what it
  takes and what a rebuild still costs are in that spec's [design](../mvp-cold-start/design.md).

### C6. Alerts by e-mail (R6)

- **The topic** `fantadamus-alerts`, with one e-mail subscription per player. Each subscription has a filter policy on
  the message attribute `user`, and each address comes from private configuration.
- After each scheduled run, the collector runs the alert check for each player with a squad, as `fantadamus alerts`
  does on the Mac. It publishes each new alert once, with `user` set, and records it in the alert log, which keeps it
  from being sent twice (`mvp-alerts`).
- *Amended 2027-01-01 (R6.3, task 11):* an answer's read returns at once and checks nothing, so that the player
  waiting isn't kept longer. Each scheduled run checks when the lake holds a lineup, an injury or a ban captured in
  the last 30 minutes (`NEWS_LOOK_BACK`), whichever run stored it: news an answer read is checked within 15 minutes,
  and a run that was missed or failed is made up by the next. Checking twice sends once: the alert log keeps the call.
  The run logs one line with each league's result, a failed check's error included (`mvp-leagues` R4.4); before, the
  results were only the function's return value, which the schedule discards.
- A subscription needs its player to click the confirmation e-mail once; the setup guide says so.
- The owner's Mac notification keeps working while the Mac's schedule runs (R6.2). Once the owner unloads the Mac's
  job, the e-mail is the alert.

### C7. The stack and the deploy gate (R7)

`infra/stack/`, applied as `fantadamus-deploy`, with its state in the bootstrap's bucket (partial backend, from
private configuration). It holds:

- **the bucket** `fantadamus-home-<account>`: private, SSE-S3, versioned (noncurrent versions expire after 30 days),
  TLS-only, with Block Public Access;
- **the two Lambdas and their roles:**
  - each role is bounded, and reads and writes only its own prefixes;
  - the endpoint may read `home/` and write `home/` but not `home/lake/` (`home/lake/_written.json` is read-only to
    it), and may invoke the collector;
  - the collector may read and write `home/`, and publish to the topic;
- **the function URL**, the schedule, the topic and its subscriptions, the key parameters' path (the values come from
  `make key`, not from Terraform), and the log groups.

The gate:

- **Offline in CI** (`make check-infra`, part of the quick checks): `terraform fmt -check`, `validate`, `tflint`,
  `checkov`, and `terraform test` with `mock_provider` (`infra/*/tests/*.tftest.hcl`). Also the evaluator's tests, the
  plan snapshot `infra/stack/plan.snapshot.json` (normalised: no account, no times) compared with a fresh plan, and a
  check that every resource is tagged and prefixed (R7.4).

  *As built in task 2, 2026-12-14:* checkov is left out for now (ADR-0002's amendment): its dependencies brought
  advisories with no fix into the audit. Its checks on these resources are `terraform test` assertions.
  *Changed 2026-12-15 by the owner* (ADR-0002's second amendment): checkov runs once over both modules, from a lock
  of its own (`scripts/tools/checkov/`, installed into `bin/checkov`), since it pins a boto3 the project can't
  share; the lock and audit checks read that lock too. Its advisories with no fix are allowlisted, and its findings
  are fixed or skipped in place with a reason (`#checkov:skip=CHECK:reason`, read by the suppression lint), each
  with a register row for the owner.

  Terraform, tflint and checkov are pinned with their checksums in `tool-versions.toml`, installed by `make setup`
  into `bin/`. checkov's findings are fixed; any that must stay is a suppression with a reason and a blank approval
  date for the owner.
- **The deploy:** `make deploy` checks that the caller is `fantadamus-deploy`, then builds the zips (`make package`,
  with `uv pip install --python-platform aarch64-manylinux2014 --only-binary :all:` into a folder). It shows the plan,
  applies after `yes`, and runs the smoke test. Nothing in CI holds AWS credentials (R7.1).
- **The smoke test** (`scripts/smoke/online.py`):
  - it calls the function URL with no key (expecting 401), then with the smoke key from private configuration: it
    lists the tools and asks `round_overview`;
  - it checks the bucket's encryption, versioning and public access block, and that the budget exists;
  - a failure prints what failed and what to do.

- *As built in task 7, 2026-12-14:* the zip goes to the home's bucket under `deploy/` (by its hash; kept 30 days)
  and both functions read it from there: built for `aarch64-manylinux_2_28` (DuckDB 2.0 has no older arm64
  wheel), it is 49.7 MB zipped, at Lambda's 50 MB limit for a direct upload. The plan snapshot is a real
  `terraform plan` of a copy of the module with a local backend, offline (`offline = true`: no credentials
  validated, no account looked up); `terraform test` checks the stack against a mock provider. The public URL
  carries both permissions AWS asks of one now, `InvokeFunctionUrl` and `InvokeFunction` with
  `invoked_via_function_url`. The players' e-mails reach Terraform through `TF_VAR_alert_emails`.

### C8. A player installs nothing (R8)

- **`docs/player-setup.md`** gains "Use Fantadamus online", the default from now on:
  1. In Claude: Settings, Connectors, Add custom connector.
  2. The function URL, and under request headers `Authorization` = `Bearer <your key>`.
  3. Confirm the alerts' e-mail.

  It also says what the Free plan's one connector means, and keeps the Mac install as the alternative.
- **The agent prompt** reaches a remote player as the server's instructions, as on stdio. Its size is unchanged
  (R8.2).
- **The owner's own switch:** the owner adds the connector, removes the local server from Claude Desktop's
  configuration, and later unloads the Mac's schedule once the collector reads every site (or keeps it for the sites
  ADR-0010 leaves on the Mac).

### C9. The probe (R1.3, R5)

After ADR-0010 is approved and the stack is deployed, `make probe` invokes the collector with `{"probe": true}`. The
collector then reads each approved page once, with robots.txt honoured, one request a second, and the user agent. It
stores nothing and returns, for each page:

- the status, the bytes, and how long it took;
- whether the reader recognised the page (its title check) and found what it carries.

The owner reads the report, and ADR-0010 gets it with the sites to read from AWS. A site that answered with a block, a
challenge or nothing is marked for the Mac.

## Error handling

| Case | Behaviour |
|---|---|
| No key, a wrong key, or a withdrawn key | 401, no tool runs, nothing logged but the status |
| The SSM path unreadable at start | The endpoint answers 503 to every request and logs why; the smoke test fails with the cause |
| A write loses the race (412) | `append` retries up to five times; `write` raises `ConflictError`, and the store reads, merges and writes again |
| The collector busy when an answer needs it | The answer uses what's stored, with a refresh plan, as when a page can't be read today |
| The lake copy can't be refreshed | The answer uses the copy it has, and its sources say when the facts were read, as they do today |
| A site refuses AWS after the probe | Its read fails as a page that gets no answer (`mvp-fixes`); the collection log shows it; ADR-0010 is revisited |
| An alert can't be published | The alert log keeps it unsent; the next run tries again |
| The budget's 50% notification | An e-mail to the owner; nothing stops by itself |

## Correctness properties

| ID | Property | Requirements |
|---|---|---|
| P1 | For any sequence of reads, writes and appends from two `S3Files` on one bucket (`moto`), every append is kept, and every write either lands or raises `ConflictError`, never silently overwriting a newer version | R3.1, R3.2 |
| P2 | For any header (missing, malformed, an unknown key, a known one), the app runs a tool only for a known key, and only as that key's player | R4.2 |
| P3 | For any rendered deploy policy, the evaluator refuses every action on a resource outside `fantadamus-*` | R2.2, R2.3 |
| P4 | For any lake on S3, a whole copy after a refresh has the same files, byte for byte, and the endpoint's has the same silver files and nothing else | R3.3, R4.8 |

## Testing strategy

- **Unit and property:** `S3Files` and the lake copy on `moto` (P1, P4); the key middleware and the keys' cache with a
  fake SSM (P2); the evaluator (P3); the collector's handler with a fake fetcher.
- **Integration:** the HTTP app in-process with `httpx`'s ASGI transport. AT-5 records the read tools' answers over
  HTTP on a copy of the owner's home, and compares them with `mvp-app`'s recording over stdio.
- **Infrastructure:** `terraform test` with mock providers, `tflint`, `checkov`, the plan snapshot and the evaluator,
  in `make check-infra`. No test reaches AWS.
- **The owner's steps** (AT-7 to AT-9): the bootstrap, the deploy with its smoke test, the probe, and both players'
  first answers, recorded in the report with counts and statuses only.
- **New test-only packages:** `moto` (named in `tech.md`). **New runtime package:** `boto3`, for S3, SSM, Lambda and SNS.
  Both are confirmed in ADR-0003.

## Cost

Prices for `eu-north-1` as inputs, for two players, about 4 rounds a month, and about 200 tool calls a round:

| Item | Use a month | Cost |
|---|---|---|
| Lambda, the endpoint | ~800 calls × ~3 s × 1 GB ≈ 2,400 GB-s | within the always-free 400,000 GB-s |
| Lambda, the collector | 2,880 scheduled runs × ~5 s × 1 GB ≈ 14,400 GB-s; on-demand runs extra | within the free tier |
| EventBridge Scheduler | 2,880 invocations | within the free 14 million |
| S3 | ~50 MB stored; ~100,000 GET and 10,000 PUT/LIST (*measured 2027-01-01:* about 10 million GET while each run copied every record; about 220,000 since `mvp-cold-start`) | about 0.05 USD; since `mvp-cold-start`, about 0.15 |
| SNS e-mail | under 100 alerts | within the free 1,000 |
| SSM Parameter Store | a few standard parameters | free |
| CloudWatch Logs | under 100 MB, kept 14 days | about 0.05 USD |
| AWS Budgets | one budget | free |
| **Total** | | **under 1 USD a month**, against the 10 USD alarm |

Free tiers that last twelve months may be spent already in gamegusto's account; without them the total stays under 1
USD. The function URL costs nothing. The concurrency caps (4 and 1) bound what a flood of requests can cost.

## Build order (input to tasks.md)

1. The ADRs (0002, 0003, 0009, 0010 proposed); the owner approves.
2. The toolchain and the gate: Terraform, tflint and checkov pinned; `make check-infra`; the evaluator in
   `tests/infra/`.
3. The bootstrap module, its tests and `make bootstrap`. Then the owner's step: activate the cost-allocation tag,
   apply the bootstrap, make the access key, configure the profile.
4. `S3Files`, the lake copy and `Stores.online`, on `moto`.
5. The HTTP app, the keys and `serve --http`; AT-5 over HTTP.
6. The collector's handler, the inbox, the alerts on SNS.
7. The stack module, `make package`, `make deploy`, the smoke test and `make key`. Then the owner deploys,
   makes the keys, and probes; ADR-0010 gets the result.
8. `make upload-home`, the setup guide and the players' installs: both answered (Phase 3's exit gate).
9. The measurements, the docs and the report.

## Open points for the owner

None beyond the ADRs, which the owner approves in task 1. The budget's amount and the players' e-mail addresses go in
private configuration (`private.example.toml` gains placeholders).
