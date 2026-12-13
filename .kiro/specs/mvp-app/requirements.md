# Requirements Document: `mvp-app` (Phase 3, third spec)

Status: **Approved by the owner, 2026-12-13**, with all of the review's R3 to R7 ("Approve, all R3–R7") · Workflow:
requirements-first · Depends on: `mvp-split-ci` (signed off 2026-12-13) · Abbreviation: `ap` · Research: the [review
before Phase 3](../../../docs/reports/review-before-phase-3.md)'s findings 3 to 6 and its R3 to R7, checked against
the code on `main` (c2917d7) and the names of the owner's lake folders on 2026-12-13 (counts and names only)

## Introduction

Phase 3 puts Fantadamus online: one server that both players reach from their Claude apps, reading and writing its
files on S3 (`tech.md`). Today the application can't be served that way. It lives inside the MCP adapter and is built
for one user per process, and its private files are found by working out folders from each other. The review before
Phase 3 found this on 2026-11-16, and the owner decided then that its R3 to R7 come first in Phase 3, before the
endpoint, and again on 2026-12-13 (decision 1). This spec does all five, and changes no answer, number or schedule,
but for one field's name (R7.2).

In this document, "the review's R3" names one of the review's recommendations; R1.1 and the like are this spec's own
requirements.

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
- **One fact is declared in many places.** Adding a page means its contract, a domain with a row model and two
  hand-written SQL strings, the fact's name in `domains/freshness.py`, two freshness tables, the cadence tables in
  `web/cadence.py`, and in `web/collector.py` the `PageKind` literal, `PAGE_FACTS` and 22 functions and clauses
  across `reads()`, `collect()`, the page methods and the submissions; then a submit tool, a source label and the
  reading list. One fact has up to three names: the owner's lake keeps the outlets' probable lineups in a bronze
  folder named `outlet_lineup`, beside one named `probable_lineups`, and their table is `outlet_views`. A retired
  `skeleton` folder is still there. Every contract lives under `contracts/xy/`, the first slice's name.
- **Small copies and leftovers** (the review's sections 5 and 6), of which these remain: the rule "by his name, or
  else by his surname" in seven modules; three copies of resolving a squad's names; two lists of the likeliest
  scorers, where the card's `p_scores` is the chance of scoring starting or coming on and the lineup's the chance if
  he starts; `ROME` defined five times; the readers' shared skeleton written in each of eight readers;
  `finished_round` in `domains/calibration.py`, which makes `web/` import calibration; three functions only tests
  use (`player_form`, `draw_rounds`, `recommended`); and the guard's rules for before the remote existed. The unused
  gold layer and the untyped `Facts` the review named are gone.

The owner's schedule (`collect --due --user owner`) and Claude Desktop entry (`serve --user owner`) pass no path:
both use the default folder, so a change from `--lake` to `--home` needs nothing on the owner's side.

**Not in this spec:**

- the S3 version of the private files, the remote endpoint, its authentication, ADR-0002 and ADR-0003, the bootstrap
  with its budget alarm, and the deploy gate: Phase 3's next specs. This spec gives the files one interface that an
  S3 version can implement; nothing reaches AWS, and no paid service is added;
- the lake's own storage: DuckDB over Parquet keeps its store, which already reads a folder that can be S3's;
- any change to a chance, a value, a constant, an alert or the schedule, and to an answer but for R7.2's field.

## Glossary

| Term | Meaning |
|---|---|
| Home | The one folder that holds a Fantadamus installation's data: the lake, and every private file and log beside it. `data/local` by default |
| Private files | What isn't the lake: league rules, squads, fielded lineups, the decision, collection, review and alert logs, the calibration store, the robots cache |
| Store | An object that reads and writes one kind of private file, or the lake |
| Use case | What a tool, a command or the schedule asks the application to do: compare two players, give one's outlook, pick a lineup, show a card, review a round, check for alerts, calibrate, collect |
| Adapter | What turns a request into a use case's call and its result into an answer: the MCP tools, the command line |
| The application | The use cases, with the stores, the configuration and a clock they are built from |
| Fact | One kind of information the tools read or are given: fixtures, the outlets' probable lineups, official lineups, odds, players' season figures, and so on |
| Page | One page Fantadamus reads, which carries one or more facts |
| Registry | The one table that says, for each fact, its name, its contract, its table, its freshness, its cadence and how to submit it, and, for each page, its reader and the facts it carries |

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

### Requirement 5: One registry of facts and pages

**User Story:** As the owner, I want a new page to be its contract, its reader, one entry in a registry and the
reading list, so that reading something new doesn't mean editing a dozen files.

- **R5.1** THE SYSTEM SHALL keep one registry: for each fact, its name, its contract, its table, its freshness target,
  its cadence and its submit tool's description; for each page, its reader, the facts it carries and its entry in the
  reading list. The freshness tables, the cadence tables, the collector's page kinds and the submit tools SHALL come
  from it.
- **R5.2** The collector SHALL read every page through one loop over the registry, and every reader SHALL return the
  same kind of result: the facts it read, and what failed, by club or row.
- **R5.3** A table's SQL SHALL be derived from its row model.
- **R5.4** Each fact SHALL have one name, for the fact, its bronze folder and its table, and each contract SHALL live
  under `contracts/<domain>/`. IF a name changes on disk THEN THE SYSTEM SHALL move an existing home's files to it, once
  and by itself, keeping every row, and every answer SHALL be the same after. The retired `skeleton` folder SHALL go.
- **R5.5** The `collect` tool's facts, the command line's `--fact` choices and the test harnesses' switches SHALL come
  from the registry, and a test SHALL fail if the `collect` tool and the collector disagree about which facts can be
  read.

### Requirement 6: One way to gather, one way to price

**User Story:** As the owner, I want the model that calibration scores to be the model that answers, so that a
change to one can't leave the other behind.

- **R6.1** Calibration SHALL gather a player's facts through the same function as an answer, told to leave the
  match's official lineups out, since it scores the forecast. It SHALL NOT call `availability`, `penalty_order` or
  `penalty_share` itself. *Corrected in task 3, 2026-12-13: it said "told that the official lineups are known",
  the opposite of what calibration does and of what it scores.*
- **R6.2** What a player's events are worth SHALL be worked out in one place, over the league's event names, for the
  model's expected counts, the simulation's draws and the review's real counts. Classic's values SHALL exist once.
- **R6.3** IF an event name is added and not priced in that place THEN a test SHALL fail.

### Requirement 7: The small copies and leftovers

**User Story:** As the owner, I want each rule written once and nothing left that no one uses, so that a change is
made in one place.

- **R7.1** Each of the copies and leftovers above SHALL go: one function for "by his name, or else by his surname",
  used by all seven modules; one for resolving a squad's names; one for the caveats about a player's facts and their
  sources, and one for what the collector tried; the readers' shared skeleton in one place; `ROME`, the roles and the
  month names in `core/`; `finished_round` with the fixtures; the three functions only tests use, out of `src/`, with
  their tests moved to what they tested; and the guard's rules for before the remote existed, with their tests.
- **R7.2** The likeliest scorers SHALL be worked out once. The card's chance of scoring, starting or coming on, SHALL
  be named `p_scores_in_match`, so that `p_scores` means one thing everywhere: the chance of scoring if he starts.
  This is the one change to an answer's text this spec makes, and the agent prompt and the answer formats SHALL say so.

### Requirement 8: Nothing moves

**User Story:** As a player, I want the same answers after this spec as before it, so that moving the code costs me
nothing.

- **R8.1** Every read tool's answer, on a copy of the owner's home at fixed as-of times, SHALL be byte-identical before
  and after each task that moves code, but for the field R7.2 renames. The comparison runs on the owner's Mac, and the
  report gives counts only, since the data is private.
- **R8.2** No chance, value, constant, alert or schedule SHALL change; no test SHALL be made weaker to let code move. A
  test that only changes where it imports from, or that drops a harness's own wiring for the real one, SHALL be listed
  in its pull request.
- **R8.3** THE pull-request gate's median SHALL stay under 4 minutes over ten CI runs of the spec's last commit, and
  `make test-fast` under 20 seconds on the owner's Mac.

### Requirement 9: Proof, order and docs

- **R9.1** Each requirement SHALL come with its test written first and seen failing (`quality.md`). The spec SHALL add
  no package, service or account.
- **R9.2** The files and the home (requirements 1 and 2) SHALL come first, then the move and the wiring (3 and 4), then
  gathering and pricing (6), then the registry (5), then the small copies and leftovers (7), so that each step's
  answers are compared on the last one's.
- **R9.3** THE SYSTEM SHALL update `structure.md`'s layout, `tech.md` (private files behind one interface), the README's
  commands and status, and `product.md`.

## Acceptance tests

| Test | Proves | Requirement |
|---|---|---|
| AT-1 | Each of the four operations on a temporary home; a write interrupted halfway leaves the old file whole; no module but the files' opens a private file, and the three writers and four log classes are gone | R1 |
| AT-2 | No `root.parent` in `src/`, and `data/local` named only in storage; `serve`, `collect --due`, `calibrate` and the alerts' check on a home that isn't the default each find the others' files | R2 |
| AT-3 | `mcp/` holds the server and the tools, each tool a call to a use case; nothing outside `mcp/` imports from it but the command line's `serve` | R3.1, R3.2 |
| AT-4 | One application in one process serves two users, and each sees only their own rules, squads, fielded lineups and logs | R3.3 |
| AT-5 | No harness registers a tool; the server's tools and their inputs match the README's and the agent prompt's list; a tool wired to the wrong use case fails a test | R4 |
| AT-6 | A page added in a test is its contract, its reader, one registry entry and a reading-list entry, and the collector reads it, the freshness and the cadence know it, and the submit and `collect` tools offer it; each table's SQL comes from its row model; each fact has one name and its contract sits under its domain; a home with the old names is moved once, keeping every row; the `collect` tool and the collector can't disagree | R5 |
| AT-7 | Calibration calls none of `availability`, `penalty_order`, `penalty_share`; the model, the simulation and the review price the same counts the same way; a new event name fails a test until it is priced | R6 |
| AT-8 | Each copy and leftover R7.1 lists is gone, with a test that finds it again where it can; the card names `p_scores_in_match`, and the prompt and the answer formats say so | R7 |
| AT-9 | On a copy of the owner's home, every read tool's answer is byte-identical before and after each task that moves code, but for R7.2's field, at fixed as-of times; the counts are in the report | R8.1, R8.2 |
| AT-10 | Ten CI runs of the spec's last commit: the median is under 4 minutes; `make test-fast` under 20 s on the owner's Mac | R8.3 |
| AT-11 | No package added; the docs updated | R9 |

## Review (Analyze-Requirements style)

- **Ambiguity:** "a private file" is any file under the home that isn't the lake's Parquet. "Byte-identical" is the
  text each read tool returns for the same arguments at the same as-of time, as PR #73 compared it. "Moving a home's
  files once and by itself" means the first run of the new code on an old home, with nothing for the owner to type.
  The robots cache is a private file even though it holds no personal data: it lives beside the others.
- **Conflict:** none with the owner's decisions: the review's R3 to R7 come before the endpoint, as decided on
  2026-11-16 and again on 2026-12-13. R7.2 renames one field of the card's answer, which R8.1 otherwise forbids; it
  is named there. `structure.md` names `domains/<domain>/` and `mcp/`; the new package joins that layout (R9.3).
  `engineering-foundation`'s `fantadamus serve` keeps its name; only its path argument changes.
- **Testability:** every requirement has a test. AT-9 needs the owner's data, on the owner's Mac, which the agent runs
  on; it reports counts only, and so does R5.4's move of an old home, tried on a copy first. AT-10 needs GitHub.
- **Dependencies:** the review's findings 3 to 6 and its R3 to R7; `mvp-store` (the lake's store), `mvp-alerts` (the
  alerts' log and check), `mvp-recalibrate` (calibration), `mvp-review` (the review's points), `mvp-fixes` (the
  `collect` tool takes every fact). The remote endpoint, next, builds on requirements 1 to 4.
- **Risks:** the move touches most of `src/`'s application code at once. R8.1 is the guard: every task that moves code
  compares the answers before and after, so a slip shows in the task that made it. R5.4 renames folders in the owner's
  lake: it is tried on a copy of the owner's home first, and the schedule, which runs from the owner's checkout, sees
  the new code only when the owner pulls it.

## Decisions taken here

Small ones, made by the agent and logged as `structure.md` asks:

- **The spec is `mvp-app`, abbreviation `ap`,** which joins `structure.md`'s list.
- **`--home` replaces `--lake`** rather than standing beside it. Neither the owner's schedule nor the Claude Desktop
  entry passes a path, so nothing outside the repository changes.
- **The lake keeps its own store.** DuckDB already reads Parquet from a folder or from S3; the files' interface is for
  what isn't the lake.

## Decisions for the owner

Decided by the owner on 2026-12-13, against the recommendation: all of the review's R3 to R7 now ("Approve, all
R3–R7").

1. **The review's R3, R4 and R6 now; its R5 and R7 after the endpoint works?**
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
