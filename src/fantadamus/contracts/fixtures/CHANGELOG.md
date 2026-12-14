# Changelog: the `fixtures` contracts

Moved from `contracts/xy/` with `mvp-app` (R5.4); each contract's history is as it was.

Each contract has a semantic version. A schema change needs a version bump and an entry here; a breaking
change (a field removed or renamed, a type or value set narrowed, a field newly required) needs a major bump.
Headings are `## <Contract> <version> (<date>)`.

## FixturesPayload 1.0.0 (2026-10-26)

- First version: `round` and `matches` (`home`, `away`, `kickoff_at`); each club once per round (R2.1).

## OtherFixturesPayload 1.0.0 (2026-11-13)

- First version: one competition's matches from its Wikipedia page (the Champions League, Europa League, Conference
  League or Coppa Italia), each a `Fixture` with its kickoff and both clubs (mvp-sources R2.1). Only the matches with a
  Serie A club reach silver.
