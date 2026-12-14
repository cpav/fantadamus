# Changelog: the `league` contracts

Moved from `contracts/xy/` with `mvp-app` (R5.4); each contract's history is as it was.

Each contract has a semantic version. A schema change needs a version bump and an entry here; a breaking
change (a field removed or renamed, a type or value set narrowed, a field newly required) needs a major bump.
Headings are `## <Contract> <version> (<date>)`.

## LeagueRules 1.0.0 (2026-10-26)

- First version: `goal` (one value, or one per role), `assist`, `penalty_scored`, `penalty_missed`,
  `penalty_saved`, `own_goal`, `yellow_card`, `red_card`, `goal_conceded`, `clean_sheet`; bonuses 0 to 10,
  maluses −10 to 0 (R12.1, R12.2).

## LeagueRules 2.1.2 (2026-11-09)

- `other_rules` says each entry is a name with what it needs, since modifiers and the captain are now priced as
  formula rules (mvp-rules R4.3). Only the description changes.

## LeagueRules 2.1.1 (2026-11-09)

- Refuses a second captain rule: a league has one captain, and his vice covers him (mvp-rules R3.3). The
  schema is unchanged.

## LeagueRules 2.1.0 (2026-11-07)

- Adds `formula_rules`: modifiers and the captain as data, from a fixed set of parts (mvp-rules R2.1). Rules
  stored before it stay valid. A widening change, so a minor version.

## LeagueRules 2.0.0 (2026-11-07)

- One table of events (`events`) in place of ten fixed values and `GoalByRole` (mvp-rules R1.1). An event left out
  isn't scored. Adds `decisive_goal` and `set_piece_assist`. A breaking change for what's written, so a major
  version; rules in the earlier form, in a user's file or a decision log line, are read as the same table (R1.6).

## LeagueRules 1.1.0 (2026-11-04)

- Adds an optional `lineup`: what a lineup needs beyond bonuses and maluses, any of it still unset (mvp-lineup R2).
  Rules stored before it stay valid, and "X or Y?" doesn't need it. A widening change, so a minor version.
