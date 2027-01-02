---
inclusion: always
---

# Product: Fantadamus, a Fantacalcio advisor

## Purpose

Fantadamus advises players of **Fantacalcio** (Serie A fantasy football, Classic rules) on who to field.
The audience ranges from a group of friends to a live chat under a YouTube stream, where people post two
names and ask which to play. **The method is [`docs/method.md`](../../docs/method.md)** (the owner's,
2026-10-24): the MVP's slices implement it, from `mvp-x-or-y` on, and take their acceptance tests from §A9. The chat
agent's behaviour is [`docs/agent-prompt.md`](../../docs/agent-prompt.md), and the shape of every answer, a
forecast like a good weather app's, is [`docs/answer-formats.md`](../../docs/answer-formats.md). Numbers marked *(start)* are
starting values, calibrated from logged predictions (§A8). The owner's earlier hand-written playbook isn't the method: it's real-world evidence the owner can
share, kept private (2026-11-07).

The product must stay **cheap per question as the number of users grows**. That single constraint drives
most of the architecture: facts are collected once and served many times (see `tech.md`).

## Users

| User | Situation | What they need |
|---|---|---|
| League player (owner and friends) | Known squad, known league rules | Best eleven and ordered bench; "X or Y?" with a short breakdown |
| Live-chat viewer | Anonymous, rules unknown, asks minutes before the deadline | A fast answer to "X or Y?" under standard Classic rules, asked once for their rules |
| Owner / operator | Runs the pipelines | Freshness, disagreements and gaps per round (`status`), cost visibility |

## Scope (v1)

1. **Best lineup for a league's own rules.** Given a squad and the league's rules, produce the eleven and
   the ordered bench that maximise expected score.
   - Rules are set at sign-up or at the start of a session.
   - The options mirror the settings of official Fantacalcio.it leagues: goal thresholds, bonuses and
     penalties, modifiers, bench size, substitutions and allowed formations. They are researched and
     enumerated in the requirements of the spec that owns the League domain.
   - **A league's rules are data.** A new league's rule should need no new code wherever the simulation already
     has what it measures (the owner, 2026-11-07).
   - When the league is unknown (a live chat, say), default to standard Classic rules, ask once and
     remember the answer.
2. **"Who do I play?" at three levels.**
   - *Club level:* who will actually start for the real team. This covers the starting probability, the
     risk of only coming off the bench and, above all, **the expected impact of a substitute**: expected
     goals and assists in previous substitute appearances, usual minutes, fitness, form and the opponent.
   - *User level:* "X or Y?", the most common question by far, often asked minutes before the deadline.
     The answer carries a short, transparent breakdown, not just a name, and includes bench advice
     ("start X, put Y first on the bench").
   - *Formation level:* for example, is my fourth defender worth more than my fourth midfielder this week?
3. **Match-up intelligence.** One card per fixture combining:
   - *numbers:* form, goals for and against (home and away), injuries, suspensions, penalty and set-piece
     takers, rest days and midweek European fixtures;
   - *context:* coach changes, ownership changes, tactical shifts, credible reports and rumours;
   - *implications per player:* goals conceded for keepers, each attacker's share of his team's output,
     rotation risk.

**Out of scope for v1:** trades, auctions and market valuation. Don't build them.

## Releases: MVP, then v1

| | **MVP** (now) | **v1** (later) |
|---|---|---|
| Users | Two: the owner and one friend | More: friends' leagues, live-chat viewers |
| Interface | Each person's own Claude app, calling the Fantadamus **MCP tools**: local on the owner's Mac first, then a remote endpoint on AWS | Decided when v1 is specified |
| Ingestion | **Collected by Fantadamus itself** from the approved pages, on demand and on a schedule ([ADR-0006](../../docs/adr/0006-mvp-fantadamus-collects-round-facts.md)); **each user's Claude collects only as the fallback** when a page can't be read: a read tool reports what's missing and where to read it, Claude submits structured facts, and the tools validate, store and decide ([ADR-0005](../../docs/adr/0005-mvp-claude-collects-tools-decide.md)) | **Automated.** Schedules driven by the fixture calendar, licensed or permitted sources ([source registry](../../docs/source-registry.md)) |
| Storage | DuckDB over Parquet with the medallion layout; local first, the same layout on S3 once remote | Lakehouse on AWS (Iceberg, Glue, Athena), per `tech.md` |
| Sources | The MVP reading list in the source registry: the approved sites only, enforced by the submit tools | Routes approved per source, including the licensed APIs |
| Agent browsing | **Allowed, for fallback collection only** (the agent prompt's MVP section) | **Not allowed:** the tools gather everything |

The MVP keeps the medallion layers, contracts and quality rules of v1, so v1 changes how data arrives,
not what happens to it.

## Principles: how professionals research football, and what we copy

| Professional practice | Our rule |
|---|---|
| **Collect once, reuse everywhere.** Opta codes each match once and sells the same feed to clubs, broadcasters, bookmakers and apps. | Every fact is fetched once per refresh and shared across all users. The chat model never answers from the web: in the MVP it collects facts for the tools when they ask, and in v1 it doesn't browse at all. Answers always come from the data products. |
| **Price bonuses from the market.** Bookmakers aggregate more information than any single source. | Team xG comes from the betting lines (1X2, over/under, both teams to score); a player's goal and assist chances are his share of it. Anytime-scorer odds are a check: a large gap is investigated, never averaged (method §A4). Bonus probabilities must be precise, so they are never eyeballed. |
| **Never trust one source.** Providers cross-check each other; Football Manager calibrates evaluators against peers and reference players. | Probable lineups come from 2–3 sources. Disagreement is stored as information, never quietly averaged away. |
| **Human judgement is data, with provenance and biases.** Fantacalcio "voti" are journalists' ratings with their own logic; fans talk about raters' favourites ("pupilli"). | Store who said what, when and from which source. Measure each rater's bias per player against performance statistics. Treat "pupilli" mentions as claims. |
| **Sit downstream of existing data products.** Clubs buy feeds rather than collect. | We don't build collection. We consume lineups, fixtures, results, ratings, statistics and news; our value is the decision layer on top. |
| **Licensing changes.** FBref lost its Opta licence in January 2026. | Keep a source registry with each source's terms of use, and a manual CSV fallback for every source. |
| **The shape exists elsewhere.** Twelve's Earpiece is a chat interface over structured event data. | Same shape for Fantacalcio: a chat front end over precomputed data products. |

### Two rules for context and news

- **Price context at its real size, and always show it.** Context feels big and usually moves numbers very
  little. Most of a "new coach bounce" is a struggling team regressing to its normal level; a defender's
  rating moves about ±0.6 between a heavy defeat and a clean win (measured on rounds 1 to 13 in `mvp-scoreline`, where ±0.15 had been guessed), and a midfielder's and a forward's less. Any adjustment from context is
  **bounded, logged and visible** in the breakdown.
- **Context mostly changes uncertainty, not the expected score.** A new coach's first match, a reported
  tactical change or a dressing-room rumour mainly widens uncertainty on the lineup (more disputed places,
  lower confidence) unless the numbers back up a shift. **Exception:** midweek European fixtures are the
  most reliable structured signal of rotation seen this season (Kean was benched for Como's Champions
  League debut).

## Trust, privacy and provenance

- **FantaCreators** (the fantasy-football YouTubers whose lineup opinions we use) are identified only in
  private configuration outside the repository. Their identity never appears in the repository, fixtures,
  logs, gold data products or user-facing output. Opinions are shown as "pundit consensus".
- No third-party content is scraped or downloaded without a route the owner has approved. For the MVP
  that route is ADR-0005: each user's Claude reads only the sites on the registry's MVP reading list, never
  circumvents a block, never uses YouTube, and the tools store facts with their source URL, never page
  text. The owner accepts the remaining terms risk for
  a private two-person MVP; it is resolved before v1.
- The code repository is public. Third-party data and personal data about league members are never
  committed to it (see `structure.md`).
- Every answer can be traced back to the snapshots it used (source, captured_at, content hash).

## Delivery order

Re-planned on 2026-10-26 to reach a usable advisor sooner: work goes in thin vertical slices, each taking one
question from data to answer, instead of three full specs one after another. Brought up to date on 2026-11-06.

**Phases 1 to 3 are the MVP**: two players, data fetched by Fantadamus from the approved pages and the rest read
by their Claude through `read_page`. **Phase 4 is v1.** Every feature is built once, in the MVP's slices, and
carries over: v1 changes how the data arrives (licensed or permitted sources, on a schedule) and where it runs
(AWS), not what the answers say.

| Phase | Spec | Status rule |
|---|---|---|
| 0 | `engineering-foundation`: repository, tooling, CI, test harness, agent hooks | Done, signed off 2026-10-26; its AWS skeleton moved to Phase 3 |
| 1 | `mvp-x-or-y`: "X or Y?" for two forwards in the owner's Claude Desktop: the facts, the method for forwards, `compare_players` | Done, signed off 2026-10-26 |
| 2 | Slices, one small spec each, until every feature in scope is built: **(a)** `mvp-collect`: Fantadamus collects the round's facts itself, sources compared, forecast-style answers (signed off 2026-11-04); **(b)** `mvp-roles`: "X or Y?" and one player's outlook for keepers, defenders and midfielders, with players' season figures read in bulk (signed off 2026-11-04); **(c)** `mvp-lineup`, the full lineup: the user's squad, the league's full rules, the eleven, the bench order and the formation, simulated to give the expected score and the chance of each threshold (signed off 2026-11-07); **(d)** onward, the slices listed below | Done, signed off 2026-11-24 ([report](../../docs/reports/phase-2-report.md)). Its rule: a slice that changes the numbers waits until the previous one has answered a real round; any other starts when the previous one is signed off |
| 3 | Online and easy to install: the remote MCP endpoint, so that a player installs nothing, plus the AWS skeleton, budget alarm and deploy gate moved from Phase 0 | Done, signed off 2026-12-16 ([report](../../docs/reports/phase-3-report.md)) |
| 4 | v1: automated, scheduled pipelines on licensed or permitted sources; more users | After the MVP has been used for real rounds: rounds 16 to 18 online first, then v1's requirements (the owner, 2026-12-16) |

**Every feature in scope comes before going online** (the owner's decisions, 2026-11-06 and 2026-11-07). Then, **before Phase
3, a full review of the code, the specs and the docs, run with Fable 5.2** (the owner, 2026-11-11). It was run on 2026-11-16
([report](../../docs/reports/review-before-phase-3.md)), and its first finding is slice 7 below. Phase 3 then does one
thing: making Fantadamus easy to reach and install. The slices after `mvp-lineup`, each its own spec, in this order:

| Order | Slice | Needs |
|---|---|---|
| 1 | Custom league rules (`mvp-rules`): a league's rules as data read by one engine, instead of a feature per rule: a table of events by role, and formula rules, with the defence modifier and the captain as two entries; a player's Claude translates the rulebook (signed off 2026-11-09) | Nothing new |
| 2 | Recalibration of the *(start)* constants, and the market's chances beside ours (`mvp-recalibrate`); on the rounds already scored, not waiting for round 12 (the owner, 2026-11-11); signed off 2026-11-12, with the starting map and the yellow-card prior approved | Calibration reports |
| 3 | The review of a user's lineup after a round (`mvp-review`): what they chose, what the advice was, what each decision cost, and whether overrides paid off; started ahead of recalibration (the owner, 2026-11-09); signed off 2026-11-11 | Nothing new |
| 4 | Match cards, numbers (`mvp-cards`): one card per fixture, from the facts already collected, and the round at a glance (signed off 2026-11-11) | Nothing new |
| 5 | New sources (`mvp-sources`), research first, each route approved by the owner: rest days and midweek European fixtures, injury detail, per-match ratings and rater bias, and research into anytime-scorer odds. Match news for the cards and set-piece takers wait for v1 (the owner, 2026-11-11); signed off 2026-11-15 | ADRs, then the source registry |
| 6 | Alerts (`mvp-alerts`): "the official lineup changes your call", as a notification on the user's Mac from the scheduled run; once online, a notification service such as Amazon SNS (the owner, 2026-11-11); signed off 2026-11-18 | A scheduled run on the Mac |
| 7 | Storing and reading that keep their speed (`mvp-store`): a stored read adds its rows instead of rebuilding its table, and an answer reads only what it uses, so that the schedule can run all season (the review of 2026-11-16); requirements, design and tasks approved 2026-11-16; built 2026-11-17, signed off 2026-11-18 | Nothing new |
| 8 | Fixes from the round 12 test (`mvp-fixes`): a try that got no answer from the site no longer counts as the page's read, first and before round 13; the `collect` tool takes every fact; an answer's sources name every page it shows; a penalty note says when the taker listed ahead is out; the review keeps the app's total; requirements, design and tasks approved 2026-11-21; built 2026-11-21 to 2026-11-24, signed off 2026-11-24 | Nothing new |
| 9 | A share for each kind of cameo (`mvp-cameos`), after the Phase 2 report and before Phase 3: a flat cameo and a priced one each get the chance of a cameo they show, fitted on the rounds scored and approved value by value (the owner, 2026-11-24, the report's decision 3); requirements, design and tasks approved 2026-11-24; built 2026-11-24 to 2026-11-25, signed off 2026-11-25, with `CAMEO_SHARE` approved at 0.239 | Calibration reports |
| 10 | The schedule finds the next round in time (`mvp-next-round`), before Phase 3: the round page is read daily instead of weekly, so that a round's lineups, odds and alerts aren't missed (found 2026-11-25, when round 13's deadline fell before the next weekly read); requirements approved 2026-11-25, design and tasks 2026-11-26; built and signed off 2026-11-26 | Nothing new |
| 11 | The vote follows the score (`mvp-scoreline`), before Phase 3: a player's expected rating moves with his match's expected goals for and against, measured from his club's usual, in the answers and in the simulation, with each role's values fitted on the rounds played and approved by the owner (found 2026-12-01: on rounds 12 and 13 a defender's rating moved about ±0.6 with the result, not the ±0.15 assumed, and the fixture term counted the club twice); requirements approved 2026-12-01, with all three recommendations; design and tasks approved 2026-12-01; the owner approved the defenders' values only, landing for round 14 (2026-12-01); built 2026-12-01 to 2026-12-04, signed off 2026-12-04 | ADR-0007's row for the ratings page |

Phase 3 starts with the gate (the report's decision 1, the owner, 2026-11-24): the review's two gate changes, its cheaper
through-the-tools tests (R8) and the mutation set's two gaps, before Phase 3 adds tests of its own. Its platform is in
`tech.md` (decision 2). The gate is `mvp-gate`, which also brings `make mutate` back and the pull-request gate's median
under its budget; requirements, design and tasks approved 2026-12-06; built 2026-12-12, signed off 2026-12-13. CI's
median stayed above the budget, on runners that ran the same tests in 151 s or 315 s, so the owner chose a second
gate spec next (the report's decision 3, 2026-12-13): `mvp-split-ci`, the tests split across two CI jobs that run at
once; requirements, design and tasks approved 2026-12-13, with the 5-minute budget kept; built and signed off 2026-12-13, CI's median at 185 s. Then the review's R3 to R7, one
application with thin adapters, as `mvp-app` (decided again by the owner on 2026-12-13, all five before the
endpoint); requirements, design and tasks approved 2026-12-13; built 2026-12-13 to 2026-12-14, signed off
2026-12-14. Then the endpoint itself, `mvp-online`: the tools as a custom connector in each player's Claude, a key per
player, the home on S3, the collection on a schedule on AWS once a probe shows the sites accept it, and alerts by
e-mail (the owner's decisions, 2026-12-14, as recommended); requirements, design and tasks approved 2026-12-14, and
built the same day up to the owner's steps: applying the bootstrap, the first deploy, the keys, the probe and both
players' installs, which close Phase 3. Deployed on 2026-12-15, and both players answered from their own apps by
2026-12-16 ([Phase 3's report](../../docs/reports/phase-3-report.md)); the Mac install stays as the alternative.
`mvp-online` and Phase 3 signed off by the owner on 2026-12-16.

Then, found while testing online: a player in two leagues lost the first, because Fantadamus kept one set of rules
per player. `mvp-leagues` gives each player several named leagues, each with its own rules, squads, reviews and
alerts, and asks before anything saved is replaced; requirements approved by the owner on 2026-12-20, with all three
recommendations: Claude asks which league, it's built while rounds 16 to 18 are played and before v1's
requirements, and the friend's first league is restored from the copies kept online; built, deployed and the friend's
leagues split on 2026-12-21, signed off the same day.
Found while checking it online: a page the schedule keeps reading dropped out of answers once it had stayed the same
for two weeks, because a confirmed read stores nothing. `mvp-confirmed` stores an unchanged page again once its
stored read is a week old; requirements, design and tasks approved by the owner on 2026-12-21, as recommended; built,
deployed and signed off the same day, with its online check due at the European fixtures page's next weekly read.
Found on 2027-01-01, while fixing the alerts: online, a fact a player's Claude submits stayed in one container and never
reached the home. `mvp-submissions` hands it to the collector, which stores it for both players; requirements approved by
the owner on 2027-01-01, to be built and deployed before round 17's deadline the next day; built, deployed and signed
off the same day ([report](../../docs/reports/spec-mvp-submissions.md)).
Found while measuring it: most of the endpoint's starts ran past Lambda's 10 seconds, because each copied every read ever
stored. The endpoint's part is `mvp-online` task 13. The collector copies them too: `mvp-cold-start` has it fetch a
record only when it needs it; requirements approved by the owner on 2027-01-01, as recommended, covering the design and
the tasks. Its deploy, on its own, was moved from after round 18 to before round 17 by the owner the same evening; built
and deployed that night, signed off on 2027-01-02 ([report](../../docs/reports/spec-mvp-cold-start.md)).

Trades, auctions and market valuation stay out of scope.

### Further notes: not planned

Taken out of the MVP by the owner on 2026-11-07 and 2026-11-11. Kept here so that the reasoning isn't lost; none is built
without a new decision.

- **Live forecasts during a match.** Fantadamus stays a forecast like a good weather app's, but decisions are made before the
  deadline and that's it. Players follow the matches in the Fantacalcio app.
- **Pundit consensus.** It's more information than the MVP needs, and FantaCreators' videos are off limits today, so it would need
  a route decision first.
- **Mantra leagues.** Its roles change the structure of the team, so it isn't a matter of more rules. The MVP is Classic.
- **League rules that need the opponent's team** (the home factor, draw and superiority bonuses, the rule of 59). Dropped on
  2026-11-11: the owner's league uses none of them, and they'd need every league-mate's squad and the head-to-head fixtures.
  A rulebook that has one keeps it as a rule left out, by name.

Gates and the Definition of Done are in `quality.md`.

## Glossary

| Term | Meaning |
|---|---|
| Round (giornata) | One Serie A matchday. Its **deadline** is the kickoff of its first fixture. |
| Voto / rating | A journalist's 1–10 match rating of a player. The league uses Fantacalcio.it ratings. |
| Fantavoto | Rating plus bonuses and penalties (goals, assists, cards…) under the league's rules. |
| Ballottaggio | A two-way contest for one starting place, usually published with percentage shares. |
| p_start | Probability that a player starts. |
| Cameo | Coming off the bench and getting a rating. |
| Schierabilità | How safe a player is to field, as rated by a pundit. |
| Pupillo (pl. pupilli) | A rater's favourite: a player consistently rated above his performance. |
| FantaCreator | A fantasy-football content creator whose lineup videos we use as one opinion source. |
| Quotazione / FVM | Official player price and Fantacalcio market value from the official list. |
| Classic rules | The standard Fantacalcio.it league format (as opposed to Mantra). |
| Key | The ordering key of method §A3: (p_start·E_start + p_cameo·E_cameo) / (p_start + p_cameo). |
| Team xG | A team's expected goals in a fixture, fitted from the betting lines (Poisson with a Dixon-Coles correction). |
| De-margined odds | Bookmaker prices with the bookmaker's margin removed, so the implied probabilities sum correctly. |
