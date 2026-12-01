# Changelog: `mvp-x-or-y` contracts

Each contract has a semantic version. A schema change needs a version bump and an entry here; a breaking
change (a field removed or renamed, a type or value set narrowed, a field newly required) needs a major bump.
Headings are `## <Contract> <version> (<date>)`.

## FixturesPayload 1.0.0 (2026-10-26)

- First version: `round` and `matches` (`home`, `away`, `kickoff_at`); each club once per round (R2.1).

## ProbableLineupPayload 1.0.0 (2026-10-26)

- First version: `outlet`, `home`, `away` and per team `starters`, `ballottaggi`, `bench`, `unavailable`;
  11 starters (R8.1), shares summing to 95–105 % (R8.2).

## OfficialLineupPayload 1.0.0 (2026-10-26)

- First version: `home`, `away` and per team `starters` and `bench`; 11 starters (R8.1).

## MatchOddsPayload 1.0.0 (2026-10-26)

- First version: 1X2, over/under 2.5 and optional goal/no goal decimal odds with the `bookmaker`; each
  market's margin within 0–15 % (R8.3).

## PlayerSeasonPayload 1.0.0 (2026-10-26)

- First version: the profile's ID, name, club, roles and season figures; plausibility rules (R8.4).

## TeamSeasonPayload 1.0.0 (2026-10-26)

- First version: per club `played`, `goals_for`, `goals_against` (R6.2).

## PenaltyTakersPayload 1.0.0 (2026-10-26)

- First version: per club the `takers`, first choice first (R6.3).

## LeagueRules 1.0.0 (2026-10-26)

- First version: `goal` (one value, or one per role), `assist`, `penalty_scored`, `penalty_missed`,
  `penalty_saved`, `own_goal`, `yellow_card`, `red_card`, `goal_conceded`, `clean_sheet`; bonuses 0 to 10,
  maluses −10 to 0 (R12.1, R12.2).

## MatchOddsPayload 1.1.0 (2026-10-30)

- `over_2_5` and `under_2_5` become optional, together, like goal/no goal: a page that shows only 1X2 prices
  can be submitted (R5.1). A widening change, so a minor version.

## OutletLineupPayload 1.0.0 (2026-10-31)

- First version: `outlet`, `home`, `away` and per team `players` (`name`, optional `role`, `percent`) and
  `unavailable`; at least 11 players per team, each once, percentages 0 to 100 (mvp-collect R4.1).

## MatchOddsPayload 1.2.0 (2026-10-31)

- Adds an optional `over_2_5_percent`: a page's own chance of 3 or more goals, used when it gives no
  over/under odds (mvp-collect C4). A widening change, so a minor version.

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

## OfficialLineupPayload 1.1.0 (2026-11-04)

- Adds an optional `unnamed_starters` per team, at most 1: a source can name only 10 of a team's 11 starters. The lineup
  must still account for 11 (mvp-x-or-y R8.1). A widening change, so a minor version.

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

## TeamSeasonPayload 1.1.0 (2026-11-10)

- Adds optional `wins`, `draws`, `losses` and `form` per club: the table's record, which must add up to the matches
  played, and its last five results, oldest first, which must fit the record (mvp-cards R2.4). Tables stored before
  stay valid. A widening change, so a minor version.

## OtherFixturesPayload 1.0.0 (2026-11-13)

- First version: one competition's matches from its Wikipedia page (the Champions League, Europa League, Conference
  League or Coppa Italia), each a `Fixture` with its kickoff and both clubs (mvp-sources R2.1). Only the matches with a
  Serie A club reach silver.

## InjuriesPayload 1.0.0 (2026-11-15)

- First version: each club's injured players from Fantacalcio.it's injured page, each with the kind of injury, the
  body part and the return window the rules read in his sentence, or that his return is to be assessed (mvp-sources
  R3.1). The sentence isn't kept.

## SuspensionsPayload 1.0.0 (2026-11-15)

- First version: each club's banned players, with the rounds they miss where the page names them, and those one
  booking from a ban, from Fantacalcio.it's suspended-and-diffidati page (mvp-sources R3.1).

## RatingsPayload 1.1.0 (2026-12-01)

- `MatchRatings` gains `home_goals` and `away_goals`, both or neither: the final score, once the page says the
  match is over. `PlayerRatings` gains `goals`, his goals from the page's marks, penalties among them; None on a
  read before this version (`mvp-scoreline` C4). Additive: every earlier payload still holds.

## RatingsPayload 1.0.0 (2026-11-15)

- First version: a round's matches from Fantacalcio-Online's round ratings page, each player who played with his
  club, role, whether he came on, his minutes where the page says, and each desk's base rating (Fantacalcio.it, Roma,
  Torino), None for "s.v."; a desk that hasn't published is left out (mvp-sources R4.2).
