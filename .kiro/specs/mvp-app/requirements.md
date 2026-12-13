# Requirements Document: `mvp-app` (Phase 3, third spec)

Status: **Draft, for the owner's approval** · Workflow: requirements-first · Depends on: `mvp-split-ci` (signed off
2026-12-13) · Abbreviation: `ap` · Research: the [review before Phase 3](../../../docs/reports/review-before-phase-3.md)'s
findings 3 to 6 and its R3 to R7, checked against the code on `main` (c2917d7) on 2026-12-13 (counts only)

## Introduction

Phase 3 puts Fantadamus online: one server that both players reach from their Claude apps, reading and writing its
files on S3 (`tech.md`). Today the application can't be served that way. It lives inside the MCP adapter and is built
for one user per process, and its private files are found by working out folders from each other. The review before
Phase 3 found this on 2026-11-16, and the owner decided then that its R3 to R7 come first in Phase 3, before the
endpoint. This spec does the part the endpoint needs (decision 1) and changes no answer, number or schedule.

What the code looks like today:

- **The application lives in `mcp/`.** Its 5,101 lines hold the gathering of facts, the pricing, the simulation's
  orchestration, the answers' wording and the logging. Of these, `advisor.py` is 1,432 lines, `tools/lineup.py`
  1,144, and `cards.py`, `review.py` and `calibrate.py` over 500 each. The command line imports the tool modules as
  a library.
- **One user per process.** Each tool is a closure over one user's `Advisor`, built with `--user` when the server
  starts. That fits the owner's Mac, where each player runs their own server. A remote server gets its user with
  each request.
- **Folders are worked out from each other.** Ten lines in `mcp/server.py` and `cli/__main__.py` derive a store's
  folder from the lake's (`lake.root.parent / "collect"`, `"calibration"`, `"decisions"`, `"alerts"`, `"league"`,
  `"reviews"`). Ten modules name `data/local` themselves.
- **Private files are written in several ways.** Rules, squads and fielded lineups each write their JSON atomically
  with their own copy of the same few lines. The decision, review, alert and collection logs are four classes that
  append a line to a month's file. Each copy would have to learn S3 on its own.
- **The tests wire their own server.** The harnesses register the tools themselves, a copy of `build_advisor`, nine
  `register(` calls in all; 111 test files run on the harnesses, and one (`integration/xy/test_server.py`) on the real
  wiring. A tool wired wrongly in the real server would pass almost every test.
- **Calibration has its own copy of gathering.** `mcp/calibrate.py` scores a match with `_score_match`, which calls
  `availability`, `penalty_order` and `penalty_share` itself instead of gathering a player's facts as an answer does.
  What a player's events are worth is worked out in `engine/points.py` and again in `domains/review.py`, with Classic's
  values in two places. The model that is scored and the model that answers can drift apart without a test
  noticing.

The owner's schedule (`collect --due --user owner`) and Claude Desktop entry (`serve --user owner`) pass no path:
both use the default folder, so a change from `--lake` to `--home` needs nothing on the owner's side.

**Not in this spec:**

- the review's R5 (one registry of facts and pages) and R7 (the small merges and leftovers): after the endpoint
  works, unless the owner decides otherwise (decision 1);
- the S3 version of the private files, the remote endpoint, its authentication, ADR-0002 and ADR-0003, the bootstrap
  with its budget alarm, and the deploy gate: Phase 3's next specs. This spec gives the files one interface that an
  S3 version can implement; nothing reaches AWS, and no paid service is added;
- the lake's own storage: DuckDB over Parquet keeps its store, which already reads a folder that can be S3's;
- any change to a chance, a value, a constant, an answer, an alert or the schedule.

## Glossary

| Term | Meaning |
|---|---|
| Home | The one folder that holds a Fantadamus installation's data: the lake, and every private file and log beside it. `data/local` by default |
| Private files | What isn't the lake: league rules, squads, fielded lineups, the decision, collection, review and alert logs, the calibration store, the robots cache |
| Store | An object that reads and writes one kind of private file, or the lake |
| Use case | What a tool, a command or the schedule asks the application to do: compare two players, give one's outlook, pick a lineup, show a card, review a round, check for alerts, calibrate, collect |
| Adapter | What turns a request into a use case's call and its result into an answer: the MCP tools, the command line |
| The application | The use cases, with the stores, the configuration and a clock they are built from |

## Requirements

### Requirement 1: One way to keep private files

**User Story:** As the owner, I want every private file read and written through one interface, so that the online
server can keep them on S3 by implementing that interface once.

- **R1.1** THE SYSTEM SHALL have one module for private files with four operations: read a file, write a file
  atomically, append a line, and list a folder. No other module SHALL open a private file itself.
- **R1.2** A JSON file of a model and a log of models, one line each, SHALL be built on it, and SHALL replace the
  atomic writers of the rules, squads and fielded lineups and the four log classes, keeping every file's name, place
  and format.
- **R1.3** WHEN a write is interrupted THE SYSTEM SHALL leave the previous file whole, as each writer does today.

### Requirement 2: One home

**User Story:** As the owner, I want every store found from one folder, so that the server, the schedule and the
command line always read the same files, wherever they are kept.

- **R2.1** THE SYSTEM SHALL build every store from one home: the lake, the rules, squads, fielded lineups, the
  decision, collection, review and alert logs, the calibration store and the robots cache.
- **R2.2** The command line and the server SHALL take one `--home`, defaulting to `data/local`, in place of `--lake`.
  No module SHALL derive a store's folder from another's, and no module outside storage SHALL name `data/local`.
- **R2.3** WHEN `serve`, `collect --due`, `calibrate` and the alerts' check run on a home that isn't the default THE
  SYSTEM SHALL let each find the files the others wrote.

### Requirement 3: The application out of `mcp/`

**User Story:** As the owner, I want the application in a package of its own, with the MCP server and the command
line as thin adapters over it, so that an online server can serve it without carrying the local one's assumptions.

- **R3.1** THE SYSTEM SHALL hold the use cases in a package of their own, outside `mcp/`: gathering a player's facts
  with their freshness and the refresh plan, comparing two players, one player's outlook, the lineup, the match cards
  and the round at a glance, the review, the alerts' check, calibration and collection.
- **R3.2** `mcp/` SHALL keep the server and the tools: each tool its description, its input, and a call to a use case.
  The command line and the schedule SHALL call the use cases, not the tool modules.
- **R3.3** Each use case SHALL take the user as an argument of its call, so that one process can serve several users,
  each with their own rules, squads, fielded lineups and logs. The local server SHALL pass the user it is started with.

### Requirement 4: Wired once

**User Story:** As the owner, I want the tests to run on the server the players use, so that a tool wired wrongly
fails a test.

- **R4.1** THE SYSTEM SHALL build the application in one function, from a home, the configuration and a clock, and
  register the tools on it in one function. The server, the command line and every test harness SHALL use them; no
  harness SHALL register a tool itself.
- **R4.2** A test SHALL compare the server's list of tools, and each one's input, with the list the README and the
  agent prompt give.

### Requirement 5: One way to gather, one way to price

**User Story:** As the owner, I want the model that calibration scores to be the model that answers, so that a
change to one can't leave the other behind.

- **R5.1** Calibration SHALL gather a player's facts through the same function as an answer, told that the match's
  official lineups are known. It SHALL NOT call `availability`, `penalty_order` or `penalty_share` itself.
- **R5.2** What a player's events are worth SHALL be worked out in one place, over the league's event names, for the
  model's expected counts, the simulation's draws and the review's real counts. Classic's values SHALL exist once.
- **R5.3** IF an event name is added and not priced in that place THEN a test SHALL fail.

### Requirement 6: Nothing moves

**User Story:** As a player, I want the same answers after this spec as before it, so that moving the code costs me
nothing.

- **R6.1** Every read tool's answer, on a copy of the owner's home at fixed as-of times, SHALL be byte-identical before
  and after each task that moves code. The comparison runs on the owner's Mac, and the report gives counts only, since
  the data is private.
- **R6.2** No chance, value, constant, answer, alert or schedule SHALL change; no test SHALL be made weaker to let code
  move. A test that only changes where it imports from, or that drops a harness's own wiring for the real one, SHALL
  be listed in its pull request.
- **R6.3** THE pull-request gate's median SHALL stay under 4 minutes over ten CI runs of the spec's last commit, and
  `make test-fast` under 20 seconds on the owner's Mac.

### Requirement 7: Proof, order and docs

- **R7.1** Each requirement SHALL come with its test written first and seen failing (`quality.md`). The spec SHALL add
  no package, service or account.
- **R7.2** The files and the home (R1, R2) SHALL come first, then the move and the wiring (R3, R4), then gathering and
  pricing (R5), so that each step's answers are compared on the last one's.
- **R7.3** THE SYSTEM SHALL update `structure.md`'s layout, `tech.md` (private files behind one interface), the README's
  commands and status, and `product.md`.

## Acceptance tests

| Test | Proves | Requirement |
|---|---|---|
| AT-1 | Each of the four operations on a temporary home; a write interrupted halfway leaves the old file whole; no module but the files' opens a private file, and the four writers and four log classes are gone | R1 |
| AT-2 | No `root.parent` in `src/`, and `data/local` named only in storage; `serve`, `collect --due`, `calibrate` and the alerts' check on a home that isn't the default each find the others' files | R2 |
| AT-3 | `mcp/` holds the server and the tools, each tool a call to a use case; nothing outside `mcp/` imports from it but the command line's `serve` | R3.1, R3.2 |
| AT-4 | One application in one process serves two users, and each sees only their own rules, squads, fielded lineups and logs | R3.3 |
| AT-5 | No harness registers a tool; the server's tools and their inputs match the README's and the agent prompt's list; a tool wired to the wrong use case fails a test | R4 |
| AT-6 | Calibration calls none of `availability`, `penalty_order`, `penalty_share`; the model, the simulation and the review price the same counts the same way; a new event name fails a test until it is priced | R5 |
| AT-7 | On a copy of the owner's home, every read tool's answer is byte-identical before and after each task that moves code, at fixed as-of times; the counts are in the report | R6.1, R6.2 |
| AT-8 | Ten CI runs of the spec's last commit: the median is under 4 minutes; `make test-fast` under 20 s on the owner's Mac | R6.3 |
| AT-9 | No package added; the docs updated | R7 |

## Review (Analyze-Requirements style)

- **Ambiguity:** "a private file" is any file under the home that isn't the lake's Parquet. "Byte-identical" is the
  text each read tool returns for the same arguments at the same as-of time, as PR #73 compared it. The robots cache
  is a private file even though it holds no personal data: it lives beside the others.
- **Conflict:** the owner decided on 2026-11-16 that R3 to R7 come before the endpoint; decision 1 asks whether R5 and
  R7 can wait. `structure.md` names `domains/<domain>/` and `mcp/`; the new package joins that layout (R7.3).
  `engineering-foundation`'s `fantadamus serve` keeps its name; only its path argument changes.
- **Testability:** every requirement has a test. AT-7 needs the owner's data, on the owner's Mac, which the agent runs
  on; it reports counts only. AT-8 needs GitHub.
- **Dependencies:** the review's findings 3 to 6 and its R3, R4 and R6; `mvp-store` (the lake's store), `mvp-alerts`
  (the alerts' log and check), `mvp-recalibrate` (calibration), `mvp-review` (the review's points). The remote
  endpoint, next, builds on R1 to R4.
- **A risk:** the move touches most of `src/`'s application code at once. R6.1 is the guard: every task that moves
  code compares the answers before and after, so a slip shows in the task that made it.

## Decisions taken here

Small ones, made by the agent and logged as `structure.md` asks:

- **The spec is `mvp-app`, abbreviation `ap`,** which joins `structure.md`'s list.
- **`--home` replaces `--lake`** rather than standing beside it. Neither the owner's schedule nor the Claude Desktop
  entry passes a path, so nothing outside the repository changes.
- **The lake keeps its own store.** DuckDB already reads Parquet from a folder or from S3; the files' interface is for
  what isn't the lake.

## Decisions for the owner

1. **R3, R4 and R6 now; R5 and R7 after the endpoint works?**
   - **Recommendation:** yes. R3 and R4 are what an online server needs: the files behind one interface that S3 can
     implement, the user with each request, and the tests running on the real wiring. R6 removes the one duplication
     that could change an answer unnoticed, and touches calibration, which R4 moves anyway. R5 (one registry of facts
     and pages) and R7 (the small merges) make adding a page cheaper, but no page is planned before v1, and together
     they are about as much work again. Doing them after the endpoint brings going online forward by that much.
   - **The alternative** is all of R3 to R7 now, as decided on 2026-11-16: the code is tidier before it goes online,
     and the endpoint comes later.

## Next

Once these requirements are approved: the design and the tasks, each for your approval. After this spec, Phase 3's
endpoint: ADR-0002 (infrastructure as code) and ADR-0003 (account, region, deploy identity), the bootstrap with the
budget alarm, the S3 version of the files, the remote MCP endpoint and its authentication, and the deploy gate. Its
first question, whether the approved sites answer requests from AWS addresses, needs a deploy, so it waits for your
approval.
