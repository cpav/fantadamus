# Design Document: `mvp-app` (Phase 3, third spec)

Status: **Approved by the owner, 2026-12-13**, with the open point as recommended · From the approved [requirements](requirements.md) (2026-12-13, all of the
review's R3 to R7) · Research: the code on `main` (c2917d7) read module by module for its structure, the names of the
owner's lake folders, and each domain's bronze folder and silver table, on 2026-12-13

## Overview

Nothing a player sees changes, but one field's name (C11). The spec moves code and gives it fewer seams:

1. **Files and a home.** Private files go through one small interface, `Files`, with a local version today and an S3
   one in the endpoint's spec. Every store is built from one home folder.
2. **The application, out of `mcp/`.** A package `advice/` holds the use cases. `App` is built once from the home,
   the configuration and a clock, and each use case is asked for a user's view of it per call. The MCP tools become
   their description and a call. The server, the command line and the test harnesses all use `build_app` and
   `register_tools`.
3. **One way to gather and to price.** Calibration gathers a player's facts as an answer does, and the review prices
   real events through the engine's one pricing function.
4. **One registry.** Each fact and page is declared once, the collector reads every page in one loop, a table's SQL
   comes from its row model, and each fact's folders and tables take its name, with an old home moved once.
5. **The small copies and leftovers** go, each into one place.

Each step's answers are compared, byte for byte, with the step before's on a copy of the owner's home (C12).

## What it builds on

- **The server** (`mcp/server.py`): `build_advisor` makes one `Advisor` for the user `serve` is started with, its
  stores' folders derived from the lake's (`lake.root.parent / …`), and registers ten tool modules on it, each a
  closure over that `Advisor`. `AdvisorServer` inlines each tool's input schema.
- **The `Advisor`** (`mcp/advisor.py`): one user's stores, clock, clubs, reading list, collector and calibration hook,
  with the gathering of a player's facts (`gather`), freshness and the refresh plan, and the compare and outlook
  answers. The other use cases already take an `Advisor`: `lineup_for`, `card_for`, `overview_for`, `review_for`,
  `store_squad`, `check_alerts`.
- **The stores:** `LakeStore` (DuckDB over Parquet, `mvp-store`); `RulesStore`, `SquadStore` and the fielded lineups,
  each writing JSON atomically with `core.files.temporary_beside`; `DecisionLog`, `CollectLog`, `ReviewLog` and
  `AlertLog`, each appending a line to a month's `.jsonl`; `CalibrationStore`; the fetcher's robots cache.
- **The collector** (`web/collector.py`): nine page kinds, a `*_submissions` function for each, page methods, and
  clauses in `reads()` and `collect()`. `Fetcher` takes a `transport`, which tests replace.
- **The domains** (`domains/facts.py`): `Domain(source, contract, row, to_rows, table, rows_version)`. The `Table`
  holds hand-written SQL; `PROVENANCE_COLUMNS` starts every table.
- **Pricing** (`engine/points.py`): `event_points(scoring, goals=…, …)` prices expected and drawn counts for the
  model and the simulation. `domains/review.py` prices a player's real events with its own loop over the league's
  values, and writes Fantacalcio.it's standard bonuses out again.

## Components

### C1. Files (R1)

`lake/files.py`:

```python
class Files(Protocol):
    def read(self, path: str) -> str | None: ...          # None when the file isn't there
    def write(self, path: str, text: str) -> None: ...    # atomic: a temporary file beside it, then a rename
    def append(self, path: str, line: str) -> None: ...   # one line, with its newline
    def list(self, folder: str) -> list[str]: ...         # the folder's file names, sorted; [] if it isn't there

class LocalFiles(Files):  # rooted at the home; paths are relative, with "/"
class JsonFile[M: BaseModel]:   # load() -> M | None; save(model)
class JsonlLog[M: BaseModel]:   # append(model) -> str, into "<folder>/<YYYY-MM>.jsonl" by the model's own time;
                                # read(since=None) -> list[M], every month in order
```

- `RulesStore`, `SquadStore`, the fielded lineups and `CalibrationStore` keep their methods and take a `JsonFile` or
  `Files`. The rules store's earlier version, kept today by renaming the file, becomes a write of its old text under
  the archive name before the new one is written. Names, places and formats don't change.
- `DecisionLog`, `CollectLog`, `ReviewLog` and `AlertLog` keep their queries (`last`, `last_attempt`, `runs`, …) and
  keep no file code: each is a `JsonlLog` of its model, with its queries on top. The `lake/jsonl.py` reader goes into
  `JsonlLog`.
- The fetcher's robots cache goes through `Files` as well.
- *As built in task 1, 2026-12-13:* each store takes its folder, as its tests build it, or `Files` for the S3
  version (`files_at`); the logs keep returning their file's path, which three tests read. `lake/jsonl.py` stays as
  the one reader behind `JsonlLog`, reading through `Files` and parsing a file again only when its text changes, so
  that its tests keep their claims; `temporary_beside` stays in `core/files.py`, which the lake's Parquet writes use
  too. `make_advisor` takes every store it needs instead of working one out from another's folder, and the review
  tool is given the fielded store.
- **The rule, checked by a test** (AT-1): outside `lake/files.py`, no module under `src/` calls `open(`,
  `.write_text(`, `.read_text(`, `.rename(`, `.replace(` or `temporary_beside` on a private file. The lake's Parquet,
  the reading list and the configuration are read where they are today; the test names them as the exceptions.

### C2. The home (R2)

`lake/home.py`:

```python
DEFAULT_HOME = ROOT / "data" / "local"  # the only place outside lake/files.py that names it


@dataclass(frozen=True)
class Stores:
    lake: LakeStore
    rules: RulesStore
    squads: SquadStore
    fielded: FieldedStore
    decisions: DecisionLog
    collect_log: CollectLog
    reviews: ReviewLog
    alerts: AlertLog
    calibration: CalibrationStore
    files: Files  # the robots cache is files' "collect/robots/"

    @classmethod
    def at(cls, home: Path) -> Stores: ...  # every folder as today: lake/, league/, collect/, …
```

- `fantadamus serve`, `collect`, `alerts`, `calibrate`, `recalibrate` and `rebuild` take `--home` (default
  `DEFAULT_HOME`) in place of `--lake`, and build `Stores.at(home)`. The ten `root.parent` lines go.
- Each store's default folder argument goes: a store is built only by `Stores.at` or by a test with its own folder.
- **AT-2's test** runs the four commands on a temporary home, in-process with a fake transport: a squad and rules set
  through `serve`'s tools, a collection, a calibration and an alerts' check, each finding what the others wrote.

### C3. The application, out of `mcp/` (R3.1, R3.2)

A package `advice/`, moved from `mcp/` with its code unchanged but for imports and the changes C4 names:

| Module | From | Holds |
|---|---|---|
| `advice/app.py` | `mcp/server.py` | `Config`, `App`, `build_app` (C4) |
| `advice/facts.py` | `mcp/advisor.py` | `Advisor`, `Facts`, `PlayerFacts`, `Gathered`, the refresh plan, `gather`, freshness |
| `advice/answers.py` | `mcp/advisor.py` | the compare and outlook answers: `Answer`, `PlayerAnswer`, the wording, `movement`, the decision log's entries |
| `advice/lineup.py` | `mcp/tools/lineup.py` | `lineup_for`, `replayed_lineup`, `squad_at`, the lineup's answer |
| `advice/squad.py` | `mcp/tools/squad.py` | `store_squad` |
| `advice/cards.py` | `mcp/tools/cards.py` | `card_for`, `overview_for` |
| `advice/review.py` | `mcp/tools/review.py` | `review_for` |
| `advice/alerts.py` | `mcp/alerts.py` | `check_alerts` |
| `advice/calibrate.py` | `mcp/calibrate.py` | `Calibrator` |
| `advice/pages.py` | `mcp/tools/pages.py` | `PageReader` |

*As built in task 2, 2026-12-13:* `mcp/advisor.py` moved whole, as `advice/advisor.py`, rather than split into
`facts.py` and `answers.py`; splitting it moves no seam the endpoint needs, and the move stays a rename.

`mcp/` keeps `server.py` (`AdvisorServer`, `inline_refs`, `serve`) and `tools/`, one module per group as today, each
tool now its description, its input, and a call to `app` for the request's user. The command line imports `advice/`,
never `mcp/tools`.

### C4. One application, a user per call, wired once (R3.3, R4)

```python
@dataclass(frozen=True)
class Config:
    allowed_hosts: tuple[str, ...]; clubs: Clubs; reading: dict[str, ReadingItem]
    collector: CollectorConfig; instructions: str

class App:
    stores: Stores; config: Config; clock: Clock; collector: Collector; calibrator: Calibrator
    def advisor(self, user: str) -> Advisor: ...         # a user's view: their rules, squads, fielded, log entries

def build_app(home: Path, config: Config, clock: Clock, *, transport: Transport = http_transport) -> App
def register_tools(server: MCPServer, app: App, user_of: Callable[[Context], str]) -> None
```

- **The user per call.** Every tool takes the MCP `Context` (which the input schema leaves out) and calls
  `app.advisor(user_of(ctx))`. `serve --user owner` passes `lambda _: "owner"`; the endpoint will pass the
  authenticated user. `Advisor` stays a light view built per call: everything heavy (the lake, the collector, the
  calibrator, the clubs) is the `App`'s, shared.
- **What depended on one user per process:** the submit tools' `submitted_by`, the rules tool's user, the squads'
  and fielded lineups' user, and the decision log's user. Each now comes from the call.
- **Wired once.** `serve` is `register_tools(AdvisorServer(...), build_app(...), user_of)`. The harnesses
  (`xy_harness`, `lineup_harness` and the others) call the same two functions on a temporary home, with their fake
  transport and clock; their nine `register(` calls and their own `Advisor(...)` go. The tools a harness leaves out
  today are registered like the rest.
- **The tools' list** (AT-5): a test lists the server's tools and their input schemas and compares them with the
  README's table and the agent prompt's names. A second test, a tool whose call is swapped with another's, fails
  through the harness.
- **Two users** (AT-4): one `App`, two users' rules, squads and fielded lineups, each tool answering each from their
  own.
- *As built in task 2, 2026-12-13:* `UserOf` sits beside `App` in `advice/app.py`; `build_app` takes `Stores` (so
  that a harness keeps its own folders), the transport, and in place of what `serve` builds, a harness's own
  collector, collection log or page reader; `calibrating=False` gives the alerts' check an advisor that doesn't
  score a round first, as before. `register_tools` adds `collect` when there are a collector and a log.
  `build_advisor` stays, as `serve`'s three lines over `build_app` and `register_tools`. The answers' script
  records every tool's input schema too.

### C5. One way to gather (R6.1)

- `MatchRows(match, views, outlet_views, officials, known)` in `advice/advisor.py` gives a player's chances in a
  match (`chances`) and a listed taker's chance of starting (`starts`); `takers` and `taker_share` give the club's
  order and a player's share of its penalties by those rows. They are the one place that calls `availability`,
  `penalty_order` and `penalty_share` for both.
- An answer builds its rows from the match's newest lineups and the official ones; `_score_match` builds them from
  the round page's rows and leaves the official lineups out, as it always has: it scores the forecast, not the
  answer.
- *Changed in task 3, 2026-12-13:* the design had calibration call the whole `gather(officials=True)`. That would
  bring in what calibration must not have (freshness, the refresh plan, collection), and the flag was the wrong
  way round. What both compute is shared instead, with each caller's rows as today, so no number moves.
- **The check:** every scored round's calibration report on a copy of the owner's home is identical before and
  after (C12).

### C6. One way to price (R6.2, R6.3)

- `engine/points.py` gains `real_points(values, counts)`. It takes the league's values by event name and a player's
  real counts by event name, with `None` for a count the reads don't have, and returns the points and the events it
  couldn't count. The review's `_points` becomes a call to it.
- `event_points` (expected and drawn counts) and `real_points` read one table, `PRICED: dict[EventName, …]`, which
  says how each event is counted. A test fails if an `EventName` isn't in `PRICED` (R6.3).
- The review's own copy of Fantacalcio.it's bonuses (`domains/review.py:40-47`) goes; the fantasy average reads
  `CLASSIC`'s values.
- *As built in task 3, 2026-12-13:* in place of a `PRICED` table, the review's `real_counts` gives a count, or None,
  for every `EventName`, and a test fails if an event name has none; `real_points` prices them with the league's
  values. The model's and the simulation's `event_points` and the review's `real_points` price the same counts
  alike, checked by a test on Classic's values for each role.

### C7. One registry (R5.1, R5.2, R5.5)

`domains/registry.py`:

```python
@dataclass(frozen=True)
class FactSpec:
    name: Fact
    domains: tuple[Domain, ...]
    fresh_hours: float
    fresh_near_match_hours: float | None
    cadence: Cadence
    submit: SubmitSpec | None  # the submit tool's name and description


@dataclass(frozen=True)
class PageSpec:
    kind: PageKind
    config_key: str
    name: str
    facts: tuple[Fact, ...]
    read: Callable[[str, Clubs], Read[Any]]  # every reader returns Read[P]: payloads and problems


FACTS: tuple[FactSpec, ...]
PAGES: tuple[PageSpec, ...]
```

- `engine/constants.py`'s two freshness tables, `web/cadence.py`'s cadence tables, `domains/freshness.py`'s `Fact`,
  the collector's `PageKind`, `PAGE_FACTS`, `PAGE_NAMES` and its eight `*_submissions` functions, and the submit tools'
  list are derived from `FACTS` and `PAGES`. The values themselves don't move: each table's numbers become its entries.
- `Collector.collect` becomes one loop: for each page due, fetch it, read it, store each payload through its domain,
  and report. The page methods go; the round page's special cases (the finished round, the ratings) are entries.
- `Read[P]` (`web/readers/__init__.py`) holds `payloads` and `problems`, and the readers' shared skeleton: check the
  title, read each club or row, name the ones that fail, check that the whole holds together (R7.1 too).
- The `collect` tool's facts, the command line's `--fact` choices and the harnesses' switches come from `PAGES`.
  AT-6's test adds a page in a test registry and sees the collector read it, the freshness and cadence know it, and
  the tools offer it.
- *As built in task 4, 2026-12-13:* `FactSpec` holds a fact's page, cadence and freshness; `PageSpec` its kind, its
  name in the answers, how often an answer reads it and what it carries; `SubmitSpec` each submit tool, beside them.
  The readers keep their own result classes, each with `problems` and a `submissions()` the collector's one loop
  stores (`web/readers/__init__.py`'s `Read` protocol), rather than one generic `Read[P]`: the round page's result
  carries five facts. AT-6 checks that each consumer's table equals the registry's, rather than adding a page in a
  test registry: a page also needs its reader and its reading-list entry, which are code, so a test page would mean
  patching the collector's insides, and the equalities show the same thing: nothing else lists the facts or pages.

### C8. A table's SQL from its row model (R5.3)

`Table.of(name, row)` writes the `CREATE TEMP TABLE` and the `INSERT` from the row model's fields, in their order:
`int` to `BIGINT`, `float` to `DOUBLE`, `str` and literals to `VARCHAR`, `bool` to `BOOLEAN`, `datetime` to
`TIMESTAMPTZ`, `date` to `DATE`, and lists to their element's type with `[]`. Optional fields take their inner
type. **The check before the hand-written SQL goes:** a test derives every table's SQL and compares it with today's,
string for string. Where they differ, the row model or the mapping is fixed, never the data.

- *As built in task 4, 2026-12-13:* every table matched on the first comparison. Once the hand-written SQL had gone,
  that comparison would only compare `Table.of` with itself, so P3's test keeps each table's hand-written columns,
  under its name now, and a property over generated row models.

### C9. One name per fact, and an old home moved once (R5.4)

The fact names stay as they are, since they appear in the answers' refresh plans. Each domain's bronze folder and
table take its fact's name. The probable lineups have two domains, Claude's submitted consensus and the outlets'
lineups, so the second takes `outlet_lineups`.

| Domain | Fact | Bronze now | Table now | One name |
|---|---|---|---|---|
| `ODDS` | `match_odds` | `match_odds` | `odds` | `match_odds` |
| `LINEUP_VIEWS` | `probable_lineups` | `probable_lineups` | `lineup_views` | `probable_lineups` |
| `OUTLET_VIEWS` | `probable_lineups` | `outlet_lineup` | `outlet_views` | `outlet_lineups` |
| `OFFICIAL_LINEUPS` | `official_lineups` | `official_lineup` | `official_lineups` | `official_lineups` |
| `PLAYER_SEASONS` | `player_season` | `player_season` | `player_seasons` | `player_season` |
| `TEAM_SEASONS` | `team_season` | `team_season` | `team_seasons` | `team_season` |
| The others | as named | as named | as named | unchanged |

- **The move** (`lake/migrate.py`), the first time `Stores.at` opens a home without `lake/layout.json`:
  1. copy the lake to `lake.before-mvp-app/`, once (the owner's lake is 10 MB);
  2. rename the two bronze folders, keeping every file's bytes;
  3. drop the silver tables whose names changed and the retired `skeleton` bronze folder;
  4. write `layout.json` (`{"version": 2}`).

  `mvp-store`'s rebuild then writes each renamed table again from bronze, as it does for any table out of step. A run
  on a home already moved does nothing.
- **Contracts** move to `contracts/<domain>/` (fixtures, availability, odds, season, ratings, league). Each schema's
  JSON keeps its content; the contracts check, which compares schemas with `main`'s, is taught the move: same
  content, new path, no version bump.
- **The check:** a copy of the owner's home, moved, keeps every bronze file's hash and gives every answer as before
  (C12).
- *As built in task 4, 2026-12-13:* the silver tables are renamed too, not dropped and rebuilt: a table's
  `_table.json` doesn't name it and its files are named by month, so a rename keeps it in step with bronze. A table
  still in the earlier one-file layout (`player_seasons.parquet`) is renamed as a file. Every rename is checked for a
  clash before any is made, and a clash refuses the move, naming both. The collection log stays as written; its
  reader counts a past run's old table names as the new ones. The contracts check looks up a moved contract's base
  schema under its old name. On a copy of the owner's home: 2,038 lake files before, 2,037 after (the retired
  skeleton's file gone), the copy beside it complete, and 152 of 152 answers identical.

### C10. The small copies and leftovers (R7.1)

| Copy or leftover | Goes to |
|---|---|
| "By his name, or else by his surname", seven modules | `players/resolve.py::named(name, mates)`, beside `same_surname` |
| Resolving a squad's names, three copies | `players/resolve.py::resolve_all(names, players)` |
| The caveats about a player's facts, and their sources | `PlayerFacts.caveats()` and `PlayerFacts.sources()` |
| What the collector tried, four copies | `advice/facts.py::noted(items, tried)` |
| The readers' shared skeleton | `web/readers/__init__.py` (C7) |
| `ROME` ×5, the roles, the month names | `core/time.py` and `core/roles.py` |
| `finished_round` | `domains/fixtures/gold.py` |
| `player_form`, `draw_rounds`, `recommended` | out of `src/`; their tests test what they wrapped |
| The guard's rules for before the remote | out of `scripts/hooks/guard.py`, with their tests |

A test for each, where it can catch the copy coming back: for example, no module but `core/time.py` builds
`ZoneInfo("Europe/Rome")`, and no module but `players/resolve.py` compares surnames.

- *As built in task 5, 2026-12-13:* "by his name, or else by his surname" is two functions in `players/resolve.py`:
  `named(name, mates)` for one name, and `named_rows` for a player's rows in a lineup or on the injured page, where
  the rows that name him win over those that only share his surname: row by row, one outlet writing his whole name
  and another his surname would both count, and the answers would change. `resolve_all` returns each name placed
  or not, in order, so the lineup, the fielded lineup, the squad store and the compare each keep their own reply.
  `PlayerFacts.caveats(round)` writes the three sentences the outlook and the lineup share; each answer keeps its own
  order. `noted` and `likeliest` live in `advice/facts.py`; the readers share `page_title`, `first_problem` and
  `whole`. `draw_rounds` moved to `tests/draws.py`, on `draw_marked`, since some twenty tests read the engine
  through it. **The guard's rules for before the remote stay:** `scripts/hooks/guard.py` guards the coding agent's
  own commands, and the agent doesn't loosen its own guard, approved or not; the owner removes them by hand,
  with `test_pre_go_ahead_blocks_any_push`.

### C11. One list of scorers, one meaning for `p_scores` (R7.2)

- `domains/cards.py`'s likeliest scorers (`SCORERS`, the chance starting or coming on) and the lineup's
  (`SCORERS_SHOWN`, the chance if he starts) become one function in `advice/facts.py`, called with which chance it
  ranks by. There is one constant, 5.
- The card's field `p_scores` becomes `p_scores_in_match`. `docs/answer-formats.md` and `docs/agent-prompt.md` say so,
  and the decision log, which keeps `p_scores` with the lineup's meaning, is unchanged. This is the one difference C12
  allows.
- *As built in task 5, 2026-12-13:* one ranking, `advice/facts.likeliest(scorers, chance, name)`, takes the chance to
  rank by: the card's chance in the match, the lineup's chance if he starts (rounded, as it shows it). `SCORERS` is
  the one constant. The answers tool's `--rename` takes a tool (`match_card:p_scores=p_scores_in_match`), since the
  lineup's `p_scores` keeps its name.

### C12. The answers, compared (R8.1, R8.2)

`scripts/tools/answers.py`, committed without any data:

- `record --home <copy> --out <file>`: on a copy of the owner's home, with a transport that refuses every request (so
  nothing is fetched and the collector's notes are the same each time) and a clock fixed at each as-of, it asks:
  - each stored squad's `best_lineup`;
  - each squad player's `player_outlook`;
  - `compare_players` for the first two of each role;
  - `match_card` for each fixture, and `round_overview`;
  - `review_round` for each stored fielded round;
  - the calibration report of each scored round.

  The as-of times are each round's deadline and an hour before it. Every answer's text is kept in `<file>`, under
  `data/private/`.
- `compare <before> <after>`: the number of answers, the number identical, and for each that differs, its tool and
  the first differing field's path, with no values. C11's renamed field is the one difference it allows.
- Each task that moves code records before (on `main`) and after (on its branch) on fresh copies of the owner's home,
  and its pull request gives the counts.

## Error handling

| Case | What happens |
|---|---|
| A private file is missing | `Files.read` returns `None`; each store answers as it does today for a missing file |
| A write is interrupted | The temporary file is left beside the old one, which stays whole (R1.3) |
| A home with the old names | Moved once, with a copy kept (C9); a failure in the move stops `Stores.at` with what it was doing, before anything is renamed |
| A tool called without a user, on the endpoint later | `user_of` raises, and the tool refuses with the reason; the local server always has one |
| An event name without a price | A test fails (C6); at run time, the event is counted as not counted, as today |
| A derived table's SQL differs from today's | The task stops at C8's test; the model or the mapping is fixed |
| An answer differs after a move | The task stops; the difference's tool and field path point at the slip |

## Correctness properties

| # | Property | Requirement |
|---|---|---|
| P1 | For any sequence of writes and appends through `LocalFiles`, each read gives the last text written or every line appended, in order; a write that raises midway leaves the earlier text | R1.1, R1.3 |
| P2 | For any two users and any rules, squads and fielded lineups stored for each, every use case answering one never reads the other's | R3.3 |
| P3 | For any row model built from the mapped types, the derived `CREATE` has one column per field, in order, with the mapped type | R5.3 |
| P4 | For any league values and real counts, `real_points` equals the rating plus the sum of value times count over the counted events, and names exactly the events it couldn't count | R6.2 |
| P5 | For any home in the old layout, the move keeps every bronze file's bytes, and a second run changes nothing | R5.4 |

## Testing strategy

- **Unit and property:** `Files` and P1 on a temporary folder; `JsonFile` and `JsonlLog`; the registry's derived
  tables against today's; C8's mapping and P3; `real_points` and P4; `PRICED` covering `EventName`; each R7.1 rule.
- **Integration:** `Stores.at` on a temporary home, and P5 on a small old-layout home; AT-2's four commands; the
  collector's one loop on the existing fake pages, its reports the same as today's; two users (P2).
- **Acceptance:** AT-1 to AT-11. The harnesses move to `build_app` first (task 2), so that every later task's tests
  run on the real wiring.
- **The answers** (C12) on the owner's Mac, at each task that moves code, counts in the pull request.
- **Existing tests** keep their assertions. A test whose import path changes, or whose harness loses its own wiring, is
  listed in its pull request (R8.2).

## Cost

Nothing. No service, account or package is added; nothing reaches AWS.

## Build order (input to tasks.md)

1. **Files and the home** (C1, C2): `Files`, `JsonFile`, `JsonlLog`, `Stores.at`, `--home`. The answers' script (C12)
   comes first in this task, so its own changes are compared.
2. **The application, wired once** (C3, C4): `advice/`, `App`, `build_app`, `register_tools`, the user per call, the
   harnesses on the real wiring, the tools' list. The largest task, and the most mechanical.
3. **One way to gather and to price** (C5, C6).
4. **One registry** (C7, C8, C9): the registry, the collector's loop, the derived SQL, the names and the move of an
   old home.
5. **The small copies and leftovers** (C10, C11), with the one renamed field.
6. **The measurements, the docs, the report and the sign-off**: ten CI runs, `make test-fast`, `structure.md`,
   `tech.md`, the README and `product.md` (R9.3).

## Open points for the owner

Decided by the owner on 2026-12-13, as recommended ("approve draft tasks and execute all tasks").

1. **The one-time move of your lake's folders** (C9) happens the first time the new code runs on your Mac: when the
   schedule next runs after you pull, or when Claude Desktop starts the server. It keeps a copy of the lake beside it,
   `data/local/lake.before-mvp-app/`.
   - **Recommendation:** yes, as designed. The move is tried on a copy of your home first, and the answers compared;
     the copy costs 10 MB.
   - **The alternative** is a command you run once (`fantadamus migrate`), with the server refusing to start on an old
     home until you do. That is one more step for you, and one more for the second player when they install.
