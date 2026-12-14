# Changelog: the `season` contracts

Moved from `contracts/xy/` with `mvp-app` (R5.4); each contract's history is as it was.

Each contract has a semantic version. A schema change needs a version bump and an entry here; a breaking
change (a field removed or renamed, a type or value set narrowed, a field newly required) needs a major bump.
Headings are `## <Contract> <version> (<date>)`.

## PlayerSeasonPayload 1.0.0 (2026-10-26)

- First version: the profile's ID, name, club, roles and season figures; plausibility rules (R8.4).

## TeamSeasonPayload 1.0.0 (2026-10-26)

- First version: per club `played`, `goals_for`, `goals_against` (R6.2).

## PenaltyTakersPayload 1.0.0 (2026-10-26)

- First version: per club the `takers`, first choice first (R6.3).

## PlayerSeasonPayload 1.2.0 (2026-11-09)

- Adds optional `fantasy_average`, `penalties_saved` and `red_cards`, from the statistics page's FM, RP and Esp
  columns, for the lineup review (mvp-review R2.1). Rows stored before stay valid. A widening change, so a minor
  version.

## PlayerSeasonPayload 1.1.0 (2026-11-03)

- Adds an optional `goals_conceded`, a keeper's goals conceded. Only a keeper may concede, and at most 10 a
  rated appearance (mvp-roles R6.1, R6.2). The `appearances` description says that, from the statistics page,
  which gives no presenze, they are the rated appearances (R1.3). A widening change, so a minor version.

## SeasonStatsPayload 1.1.0 (2026-11-09)

- Its players gain the same three optional fields (mvp-review R2.1). A widening change, so a minor version.

## SeasonStatsPayload 1.0.0 (2026-11-03)

- First version: one read of Fantacalcio.it's statistics page, `players`, each with the same fields and checks as
  `PlayerSeasonPayload`, each player ID once (mvp-roles R1.1).

## TeamSeasonPayload 1.1.0 (2026-11-10)

- Adds optional `wins`, `draws`, `losses` and `form` per club: the table's record, which must add up to the matches
  played, and its last five results, oldest first, which must fit the record (mvp-cards R2.4). Tables stored before
  stay valid. A widening change, so a minor version.
