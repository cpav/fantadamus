# Changelog: the `odds` contracts

Moved from `contracts/xy/` with `mvp-app` (R5.4); each contract's history is as it was.

Each contract has a semantic version. A schema change needs a version bump and an entry here; a breaking
change (a field removed or renamed, a type or value set narrowed, a field newly required) needs a major bump.
Headings are `## <Contract> <version> (<date>)`.

## MatchOddsPayload 1.0.0 (2026-10-26)

- First version: 1X2, over/under 2.5 and optional goal/no goal decimal odds with the `bookmaker`; each
  market's margin within 0–15 % (R8.3).

## MatchOddsPayload 1.1.0 (2026-10-30)

- `over_2_5` and `under_2_5` become optional, together, like goal/no goal: a page that shows only 1X2 prices
  can be submitted (R5.1). A widening change, so a minor version.

## MatchOddsPayload 1.2.0 (2026-10-31)

- Adds an optional `over_2_5_percent`: a page's own chance of 3 or more goals, used when it gives no
  over/under odds (mvp-collect C4). A widening change, so a minor version.
