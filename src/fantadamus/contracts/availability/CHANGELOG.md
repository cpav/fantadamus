# Changelog: the `availability` contracts

Moved from `contracts/xy/` with `mvp-app` (R5.4); each contract's history is as it was.

Each contract has a semantic version. A schema change needs a version bump and an entry here; a breaking
change (a field removed or renamed, a type or value set narrowed, a field newly required) needs a major bump.
Headings are `## <Contract> <version> (<date>)`.

## ProbableLineupPayload 1.0.0 (2026-10-26)

- First version: `outlet`, `home`, `away` and per team `starters`, `ballottaggi`, `bench`, `unavailable`;
  11 starters (R8.1), shares summing to 95–105 % (R8.2).

## OfficialLineupPayload 1.0.0 (2026-10-26)

- First version: `home`, `away` and per team `starters` and `bench`; 11 starters (R8.1).

## OutletLineupPayload 1.0.0 (2026-10-31)

- First version: `outlet`, `home`, `away` and per team `players` (`name`, optional `role`, `percent`) and
  `unavailable`; at least 11 players per team, each once, percentages 0 to 100 (mvp-collect R4.1).

## OfficialLineupPayload 1.1.0 (2026-11-04)

- Adds an optional `unnamed_starters` per team, at most 1: a source can name only 10 of a team's 11 starters. The lineup
  must still account for 11 (mvp-x-or-y R8.1). A widening change, so a minor version.

## InjuriesPayload 1.0.0 (2026-11-15)

- First version: each club's injured players from Fantacalcio.it's injured page, each with the kind of injury, the
  body part and the return window the rules read in his sentence, or that his return is to be assessed (mvp-sources
  R3.1). The sentence isn't kept.

## SuspensionsPayload 1.0.0 (2026-11-15)

- First version: each club's banned players, with the rounds they miss where the page names them, and those one
  booking from a ban, from Fantacalcio.it's suspended-and-diffidati page (mvp-sources R3.1).
