# Changelog: the `ratings` contracts

Moved from `contracts/xy/` with `mvp-app` (R5.4); each contract's history is as it was.

Each contract has a semantic version. A schema change needs a version bump and an entry here; a breaking
change (a field removed or renamed, a type or value set narrowed, a field newly required) needs a major bump.
Headings are `## <Contract> <version> (<date>)`.

## RatingsPayload 1.1.0 (2026-12-01)

- `MatchRatings` gains `home_goals` and `away_goals`, both or neither: the final score, once the page says the
  match is over. `PlayerRatings` gains `goals`, his goals from the page's marks, penalties among them; None on a
  read before this version (`mvp-scoreline` C4). Additive: every earlier payload still holds.

## RatingsPayload 1.0.0 (2026-11-15)

- First version: a round's matches from Fantacalcio-Online's round ratings page, each player who played with his
  club, role, whether he came on, his minutes where the page says, and each desk's base rating (Fantacalcio.it, Roma,
  Torino), None for "s.v."; a desk that hasn't published is left out (mvp-sources R4.2).
