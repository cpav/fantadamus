# Requirements Document: `mvp-online` (Phase 3, fourth spec)

Status: **Approved by the owner, 2026-12-14**, with all three recommendations ("Approve, as recommended") · Workflow: requirements-first · Depends on: `mvp-app` (signed off
2026-12-14) · Abbreviation: `on` · Research: `tech.md`'s Phase 3 platform (the owner, 2026-11-24, from the review's
R14); the [review before Phase 3](../../../docs/reports/review-before-phase-3.md), section 9; `engineering-foundation`'s
tasks 10 to 12 and 16, moved here by the re-plan of 2026-10-26; Anthropic's pages on custom connectors and their
authentication, and the MCP SDK in `uv.lock`, read on 2026-12-14 (sources below)

## Introduction

Phase 3 does one thing: a player reaches Fantadamus from their Claude app and installs nothing (`product.md`). Its exit
gate is that both players are answered from their Claude apps and the first deploy passes its smoke test
(`quality.md`). Today each player runs the server on their own Mac, with the facts collected on that Mac.

`mvp-app` made the application ready to be served:

- every private file goes through one interface, `Files`, and every store is built from one home;
- each tool asks the application for the user making the call;
- the tests run on the real wiring.

What is still missing is everything outside the code: an AWS account set up for it, a place for the files, a server
reachable over the internet, a way for each player's Claude to say who it is, and a deploy the owner approves.

What the research found:

- **How Claude reaches a remote server.** A player adds it as a *custom connector*, on every plan (Free allows one).
  Claude connects from Anthropic's cloud, not from the player's computer, so the server must be public, on HTTPS. A
  URL signed with AWS credentials can't be used. For a connector a player adds themselves, the sign-in options are:
  - none;
  - a key sent as a request header, such as `Authorization: Bearer …`, typed once when the connector is added;
  - OAuth, with Claude's published client, dynamic registration, or the player's own client ID. The server then needs
    an authorization server, its metadata and PKCE.
- **The MCP SDK in `uv.lock`** (`mcp` 2.3.0) serves the same tools over HTTP. It runs stateless, which suits a
  function that holds nothing between calls, and has a hook that checks a bearer token on each request. Its HTTP
  server (`uvicorn`, `starlette`) is already in the lock.
- **The platform is decided** (`tech.md`, the owner, 2026-11-24): the MVP's layout on S3, DuckDB inside a Lambda,
  EventBridge Scheduler calling one collection Lambda, and SNS for the alerts. Iceberg, Glue, Athena, Lake Formation
  and Step Functions wait for a measurement that asks for them. ADR-0003 records it with the account, the region and
  the deploy identity.
- **Deploy identity.** The account is the one gamegusto already uses (owner decision, 2026-10-17). The deploy identity
  follows gamegusto's tested pattern:
  - a bootstrap the owner applies once, as admin;
  - an assume-only user, and a deploy role scoped to `fantadamus-*` with a permissions boundary;
  - the budget alarm in that first module.
- **What the review said Phase 3 must settle** that the code doesn't yet:
  - whether the approved sites accept collection from AWS addresses (ADR-0006 approved it from the player's Mac);
  - two writers of the same files;
  - the user arriving with each request (done by `mvp-app`);
  - signing in.

In this document "the endpoint" is the server online, and "a key" is a player's secret for it.

## Glossary

| Term | Meaning |
|---|---|
| Endpoint | The MCP server as a Lambda behind an HTTPS address, reached by the players' Claude apps |
| Key | A random secret given to one player, which their Claude sends with every request |
| Home on S3 | The same folders as `data/local/` (the lake, `league/`, the logs), under a private S3 prefix |
| Bootstrap | The Terraform module the owner applies once as admin: state bucket, boundary, deploy role, assume-only user, budget |
| Stack | The Terraform module applied as `fantadamus-deploy`: the bucket, the Lambdas, the address, the schedule, the alerts |
| Probe | One read of each approved page from a Lambda, during the first deploy, to learn whether the sites answer from AWS |

## Requirements

### Requirement 1: Decisions first

**User Story:** As the owner, I want each choice that code will depend on written down and approved first, so that
nothing is built on a guess.

- **R1.1** Before any infrastructure code, THE SYSTEM SHALL have ADR-0002 (Terraform or CDK) and ADR-0003 (the account,
  the region, the deploy identity and the platform), each approved by the owner (research gate, `quality.md`).
- **R1.2** Before the endpoint checks a key, ADR-0009 SHALL record how a player signs in, with the options above and
  their costs, approved by the owner.
- **R1.3** IF the owner approves the probe (decision 2) THEN, before any page is read from AWS, ADR-0010 SHALL extend
  ADR-0006's route to AWS addresses for the probe, and SHALL record the probe's result and what follows from it.

### Requirement 2: The bootstrap, with the budget alarm

**User Story:** As the owner, I want the account set up so that the deploy identity can touch nothing but Fantadamus,
and I hear about spending before it surprises me.

- **R2.1** THE bootstrap SHALL create the state bucket, the permissions boundary, the deploy role, the assume-only user
  and an AWS Budgets alarm filtered on `Project=fantadamus`, with the amount and the e-mail address from private
  configuration.
- **R2.2** THE deploy role's every Allow SHALL be scoped to `fantadamus-*` names. Its Deny statements SHALL stop it
  changing its own role, policy, boundary or user, and creating a role without the boundary. It SHALL pass roles only
  to the services the stack uses.
- **R2.3** THE policies SHALL be checked offline in CI by a deny-wins evaluator adapted from gamegusto's. The checks
  cover escalation, blast radius (including `gamegusto-*`), the size limit, and that the role still does its job.
- **R2.4** THE bootstrap SHALL be applied only by the owner, with the admin profile, after seeing `aws sts
  get-caller-identity` and the plan. The agent SHALL never apply it.

### Requirement 3: The home on S3

**User Story:** As a player, I want my rules, squads and the round's facts kept online, so that my Claude reaches
them from anywhere.

- **R3.1** THE SYSTEM SHALL implement `Files` on S3: read, write, append and list, under one private prefix per home.
- **R3.2** WHEN two writers change the same file at once, THE SYSTEM SHALL keep both changes or refuse one with a
  retry. It SHALL never lose a change silently (S3's conditional writes).
- **R3.3** THE endpoint SHALL read the lake from the home on S3 with DuckDB, with nothing downloaded at run time but
  the home's own files.
- **R3.4** THE bucket SHALL be private, encrypted, versioned and reachable over TLS only, with Block Public Access on.
- **R3.5** THE owner's home SHALL be brought to S3 once, keeping every file's bytes. A player's league rules and squads
  SHALL be brought over once or set again through the tools; the endpoint SHALL keep each player's files apart, as on
  the Mac.

### Requirement 4: The endpoint and its keys

**User Story:** As a player, I want to add Fantadamus to my Claude app with an address and a key, and get the same
answers as on the Mac.

- **R4.1** THE endpoint SHALL serve every tool the local server serves, over MCP's Streamable HTTP, stateless, on
  HTTPS.
- **R4.2** WHEN a request carries a known key, THE endpoint SHALL answer as that key's player. IF a request carries no
  key or an unknown one THEN it SHALL answer 401 and run no tool.
- **R4.3** THE keys SHALL be kept only as hashes, outside the repository. The owner SHALL be able to add, replace or
  withdraw a player's key without a deploy. No key SHALL appear in a log, an answer or the decision log, where a
  player is named by their pseudonymous user.
- **R4.4** On a copy of the owner's home, THE endpoint's answers SHALL equal the local server's, read tool by read tool,
  at fixed as-of times (the answers tool of `mvp-app`).
- **R4.5** THE endpoint's concurrency SHALL be capped, so that a flood of requests costs at most the cap. *Amended 2026-12-15 by the owner:* while the account's Lambda quota is 10, AWS allows no reserved concurrency, so the cap is the account's own limit of 10 until AWS raises the quota (requested the same day); then the reservation returns, with no code change (`[online] reserve_concurrency`). AWS raised it to 1,000 the same day, and the reservations returned (task 10.1).
- **R4.6** `fantadamus serve` on stdio SHALL keep working, for development and as the fallback.
- **R4.7** *(added 2027-01-01, the owner: "Yes, fix it tonight")* WHEN a client asks to listen for the server's own
  messages, THE endpoint SHALL refuse at once, as MCP allows, and hold no connection open. *Made precise 2027-01-02:*
  whichever way the client's version of MCP asks, a GET or a POST of `subscriptions/listen`; and THE endpoint SHALL tell
  clients that it has nothing to listen for.
- **R4.8** *(added 2027-01-01, the owner: "fix the slow start tonight too")* THE endpoint's copy of the lake SHALL hold
  `silver/` only, neither listing nor fetching `bronze/`, and every tool SHALL answer as it does on a whole copy. Such a
  copy SHALL never be published and its tables never stored to or rebuilt. THE collector's copy SHALL stay whole.

### Requirement 5: Where pages are read

**User Story:** As the owner, I want the facts collected from where the sites accept it, and nowhere they haven't been
asked about.

- **R5.1** No page SHALL be read from an AWS address before R1.3 allows it.
- **R5.2** IF the probe shows a site answering from AWS as it does from the Mac THEN that site's pages SHALL be read
  where answers and the schedule run: the endpoint on demand, and the collection Lambda on EventBridge Scheduler at
  the cadences `mvp-next-round` set.
- **R5.3** IF a site doesn't answer from AWS, or the probe isn't approved, THEN its pages SHALL be read on the owner's
  Mac on its schedule, into the home on S3. The endpoint SHALL then name those facts in its refresh plan, as the MVP
  does when a page can't be read.
- **R5.4** Every read SHALL keep ADR-0004's rules: robots.txt honoured, one request a second per host, an identifying
  user agent, and the robots cache in the home.
- **R5.5** *(added 2027-01-01, the owner: "everything you found needs to addressed or fixed")* IF scoring a finished
  round fails during a scheduled run, THEN the run SHALL still publish the facts it read and check the alerts, and its
  log SHALL say that the scoring failed.

### Requirement 6: Alerts to both players

**User Story:** As a player, I want to hear when the official lineup changes my call, wherever the schedule runs.

- **R6.1** IF the owner chooses alerts online (decision 3) THEN WHEN the schedule finds a change that alters a player's
  call, THE SYSTEM SHALL send it to that player by e-mail through SNS. The address SHALL come from private
  configuration, and the alert log SHALL record the sending once.
- **R6.2** THE owner's Mac notification SHALL keep working while the schedule runs there.
- **R6.3** *(added 2027-01-01, the owner: "Yes, fix both")* WHEN a read that an answer asked for stores a lineup, an
  injury or a ban THE SYSTEM SHALL check it for alerts at the next scheduled run, as it checks the schedule's own.

### Requirement 7: The deploy gate and the smoke test

**User Story:** As the owner, I want nothing reaching AWS that I haven't seen, and every deploy checked.

- **R7.1** THE stack SHALL be deployed only by the owner, as `fantadamus-deploy`, after seeing the plan. Nothing SHALL be
  deployed from CI. The agent SHALL never apply.
- **R7.2** THE stack's plan SHALL be checked offline in CI: `terraform fmt`, `validate`, `tflint`, `checkov`, and
  `terraform test` with mock providers. A normalised plan snapshot SHALL be committed and compared.
- **R7.3** AFTER every deploy, a smoke test SHALL list the endpoint's tools with a smoke key, ask one read tool, and
  check the bucket's settings and the budget alarm, failing loudly with what to do.
- **R7.4** Every resource SHALL carry the tags `Project=fantadamus`, `Environment`, `Spec` and `ManagedBy`, and a name
  with the `fantadamus-` prefix.

### Requirement 8: A player installs nothing

**User Story:** As the owner's friend, I want to add Fantadamus to my Claude app in a minute, with no Mac set-up.

- **R8.1** THE setup guide SHALL tell a player how to add the custom connector: its address, and their key as the
  `Authorization` header. It SHALL also say what the Free plan's one-connector limit means for them.
- **R8.2** THE agent prompt SHALL reach the remote player as it reaches the local one (the server's instructions), and
  SHALL keep its size (`mvp-scoreline`'s AT-8).
- **R8.3** Phase 3's exit gate: both players SHALL be answered from their own Claude apps by the endpoint, and say so.

### Requirement 9: Cost

**User Story:** As the owner, I want to know what it costs before it runs, and be warned well before it costs much.

- **R9.1** THE design SHALL give a monthly cost estimate at two players, with prices as inputs (`tech.md`).
- **R9.2** THE stack SHALL use only the agreed services (`tech.md`'s cost guardrails); any other SHALL be asked first.

### Requirement 10: Proof, order and docs

**User Story:** As the owner, I want each step proven and the docs to say what runs where.

- **R10.1** Each requirement SHALL come with its test written first and seen failing (`quality.md`). `moto` mocks
  AWS in the tests, and no test reaches AWS.
- **R10.2** THE order SHALL be: the ADRs, then the bootstrap, then the home on S3, then the endpoint's keys, then the
  stack, then the first deploy with the probe, then the players' installs.
- **R10.3** THE pull-request gate's median SHALL stay under 5 minutes with the infrastructure checks added
  (`quality.md`).
- **R10.4** THE docs SHALL say what runs where: `tech.md`, `structure.md` (`infra/` from `(later)` to built), the
  README, the setup guide, and `engineering-foundation`'s tasks 10 to 12 and 16, which this spec closes.

## Acceptance tests

| ID | Check | Requirements |
|---|---|---|
| AT-1 | ADR-0002, ADR-0003 and ADR-0009 accepted before code that depends on them; ADR-0010 before any read from AWS | R1 |
| AT-2 | The bootstrap's offline plan has the budget, the boundary and the role; the evaluator refuses escalation and `gamegusto-*`, and allows the deploy's own job | R2 |
| AT-3 | On `moto`, `Files` on S3 reads, writes, appends and lists; two writers at once lose nothing | R3.1, R3.2 |
| AT-4 | No key or a wrong one gets 401 and runs no tool; each player's key gets that player's answer | R4.2, R4.3 |
| AT-5 | On a copy of the owner's home, the endpoint's answers over HTTP equal the local server's, 152 of 152 | R4.4 |
| AT-6 | The stack's offline checks pass, its plan matches the snapshot, and every resource is tagged and prefixed | R7.2, R7.4 |
| AT-7 | The first deploy: the owner saw the plan, the smoke test passed, the budget alarm exists | R2.4, R7.1, R7.3 |
| AT-8 | The probe's result is in ADR-0010, and each site's pages are read where R5 says | R5 |
| AT-9 | Both players answered from their own Claude apps by the endpoint (Phase 3's exit gate) | R8.3 |
| AT-10 | Ten CI runs of the spec's last commit: the median is under 5 minutes | R10.3 |
| AT-11 | Every tool the endpoint serves, and a round's score, the same on a copy without `bronze/` as on a whole one, before and after the collector publishes; after the deploy, the start is well under 10 seconds | R4.8 |

## Review (Analyze-Requirements style)

- **Ambiguity:** "the same answers" is `mvp-app`'s comparison, field by field, at fixed as-of times. "A key" is a
  random secret of at least 128 bits. "Answer as that key's player" means the user a tool asks the application for.
- **Conflict:** ADR-0006 approved fetching from the player's Mac. Reading from AWS is a new route, hence R1.3 and R5.1,
  and decision 2. `tech.md` says Phase 3 uses EventBridge Scheduler and one collection Lambda: R5.3 keeps the Mac's
  schedule where a site doesn't answer from AWS, which `tech.md`'s note ("if they don't, collection stays on the
  owner's Mac and syncs", the review's R14) already allows.
- **Testability:** AT-7 to AT-9 need AWS and the players' apps; they are the owner's steps, recorded in the report.
  Everything else runs offline in CI.
- **Dependencies:** `mvp-app` (the files' interface, one home, a user per call); `mvp-alerts` (the alert check);
  `mvp-next-round` (the cadences); gamegusto's bootstrap and evaluator, reused as `engineering-foundation` planned.
- **Risks:**
  - A public address can be found. R4.2 refuses every request without a key before any tool runs, and R4.5 caps what
    a flood can cost.
  - A key in a chat or a screenshot works until it's withdrawn. R4.3 lets the owner replace it without a deploy.
  - OAuth would remove the shared secret, at the price of an authorization server (decision 1).

## Decisions taken here

- **The spec is `mvp-online`, abbreviation `on`,** which joins `structure.md`'s list.
- **One spec, not two.** The bootstrap without the endpoint answers no one, and the endpoint can't run without the
  bootstrap; the tasks keep them apart, and each deploy is still the owner's.
- **Terraform, as `tech.md` leans, to be confirmed by ADR-0002,** reusing gamegusto's bootstrap and evaluator.
- **The budget alarm at 10 USD a month,** a value in private configuration that the owner can change. The estimate
  comes in the design.

## Decisions for the owner

Decided by the owner on 2026-12-14, as recommended ("Approve, as recommended"): a key per player in a request
header, a probe of the approved pages from AWS during the first deploy, and alerts by e-mail to both players.

1. **How does a player sign in?**
   - **Recommendation: a key each, sent by their Claude as a request header.** Every plan offers it for a custom
     connector. It needs no authorization server, and fits two players; the owner hands each player their key and
     can replace it any time.
   - **Alternative: OAuth now**, for example with Amazon Cognito. No shared secret, but an authorization server with
     its metadata, PKCE and token rotation to build and test. It is worth it when the players are many (v1).
2. **May pages be read from AWS?**
   - **Recommendation: a probe during the first deploy.** It reads each approved page once, from a Lambda, under
     ADR-0004's rules. ADR-0010 extends ADR-0006's route to AWS for it and records the result. Each site that answers
     is then read from AWS, on demand and on the schedule. Each that doesn't stays on the owner's Mac, writing to S3.
   - **Alternative: keep all reading on the owner's Mac in Phase 3.** No new route, but the friend's answers are only
     as fresh as the Mac's last run, and the Mac must stay on.
3. **Alerts by e-mail to both players, through SNS?**
   - **Recommendation: yes.** The friend gets the alerts the owner gets on the Mac today, from wherever the schedule
     runs, at about nothing at two players.
   - **Alternative: alerts stay a notification on the owner's Mac until v1.**

## Sources

- Anthropic, [Authentication for connectors](https://claude.com/docs/connectors/building/authentication) and
  [Remote MCP custom connectors](https://claude.com/docs/connectors/custom/remote-mcp), read 2026-12-14: sign-in
  options, the request headers, the OAuth requirements, connections from Anthropic's cloud.
- Anthropic Help Center, [Get started with custom connectors using remote MCP](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp):
  the plans, and the Free plan's one connector.
- The MCP SDK in `uv.lock`, `mcp` 2.3.0: `MCPServer`'s `token_verifier`, and the Streamable HTTP app with
  `stateless_http` and `json_response`.
- AWS Architecture Blog, [MCP went stateless: is your AWS MCP server deployment well-architected?](https://aws.amazon.com/blogs/architecture/mcp-went-stateless-is-your-aws-mcp-server-deployment-well-architected):
  stateless Streamable HTTP on Lambda.

## Next

The design and the tasks, with the ADRs as the first task.
