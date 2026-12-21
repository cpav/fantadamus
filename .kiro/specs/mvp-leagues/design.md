# Design Document: `mvp-leagues` (between Phase 3 and v1)

Status: **Approved by the owner, 2026-12-21** ("go ahead and do all tasks and stop at the end of the slice") · From the approved [requirements](requirements.md)
(2026-12-20, with all three recommendations)

## Overview

Every store that keeps a player's league today is keyed by one string, the player: the rules (`league/rules.py`), the
squads (`league/squads.py`), the fielded lineups (`league/fielded.py`), and the `user` of every line in the decision log,
the review log and the alert log. The design keeps that string and lets it name a league instead of a player. A
player's first league keeps the player's own key, so nothing stored today moves; any other league gets a key of its
own, and a small index per player holds the leagues' names. Answers, reviews, records, calibration and alerts then
work per league with no change to their formats, because each already works per key.

```text
player (from their key)  ──which league?──▶  league key  ──▶  the stores, the logs, the alerts, as today
   riccardo                 (C2)              riccardo         first league: what's stored today
                                              riccardo--2      second league: a key of its own
```

Two things are new for the player: the tools take a `league`, and a new tool, `leagues`, names, renames, sets aside and
brings back their leagues. The guard that stops anything being replaced by accident (C3) ships first, alone.

## What it builds on

| Part | Today | This spec |
|---|---|---|
| A player's key (`mcp/keys.py`, `mcp/http.py`) | Names the player for every tool | Unchanged; the player is never a league key |
| `App.advisor(user)` (`advice/app.py`) | One player's view: rules, squads, lineups, decisions | Called with the league key; it also carries the league's name for answers |
| Rules (`RulesStore`) | One file per key, the replaced ones kept under their time | Unchanged, per league key |
| Squads (`SquadStore`) | One file per key, teams by name | Per league key; a replaced own squad is kept under its time (R2.3) |
| Logs (`lake/decision_log.py`, `review_log.py`, `alert_log.py`) | `user` on every line | Unchanged: the league key is the `user` |
| Alert check (`cli/lambda_collect.py`) | Each player with a squad file | Each active league of each player |

## Components

### C1. League keys and the index (`league/leagues.py`, new; R1, R5.1)

- **Keys.** A player's first league is stored under the player's key (`riccardo`); every other league under
  `<player>--<n>`, with `n` from 2, never reused. A league's name never goes in a key or a file name. `user_file`
  already accepts such keys; `make key` refuses a player name containing `--`, so no player can be mistaken for a league.
- **The index**, `league/<player>-leagues.json`, through `Files.update` (conditional writes on S3): each league's key,
  name, whether it's active, and when it was made. A player without an index has one unnamed, active league under their
  key, so nothing needs migrating (R5.1).
- **Names** are matched with `name_key`, as team names are: case and accents don't count. No two of a player's leagues
  share one. At most five are active (R1.5).
- **Rename, set aside, bring back** change the index only. A league set aside keeps every file; bringing it back needs
  a free place among the five.

### C2. Which league (`advice/leagues.py`, new; R3.1 to R3.4)

`which(player, named) -> Chosen | Ask | Refused`, called by every league-dependent tool before the advisor is built:

- one active league, nothing named: `Chosen` (R3.2);
- several, nothing named: `Ask`, with the active leagues' names (R3.3);
- a name: the league it matches, `Chosen`; a league set aside, `Refused` saying so; no match, `Refused` with the
  player's leagues (R3.4). Never the nearest.

`Chosen` carries the key, the name, and whether the player has several active leagues, which decides whether answers
name the league (R3.5).

### C3. Nothing replaced by accident (`advice/squad.py`, `mcp/tools/league.py`; R2)

`set_league_rules` and `set_squad` gain `league` and `same_league: bool = False`:

| Saved | Stored today | What happens |
|---|---|---|
| Rules, first time for the league | None | Stored, as today |
| Rules equal to the stored ones | Same | Stored, as today |
| Rules that differ, no league named, `same_league` false | Differing | Nothing stored; status `which_league`: the leagues by name, and the choice between changing one and adding one (R2.1) |
| Own squad sharing fewer than half its players, no league named, `same_league` false | Another squad | The same (R2.2) |
| Own squad sharing half or more, one active league | A squad | Stored as a transfer, as today |
| Rules, with a league named that the player doesn't have | — | A new league, if fewer than five are active; a first league with nothing stored yet takes the name instead; for a player whose first league is in use and has no name, status `name_first`: nothing stored until it's named (R1.3). A squad never starts a league, so that a misspelt name can't: it's refused with the player's leagues |

`same_league` is for a player with one active league who confirms the change; with several, the league is named. A
replaced own squad is kept as `<key>-squads.<time>.json`, as replaced rules are (R2.3). Each result says which league it
saved to (R2.4).

**Merged first (R7.1).** Before leagues exist, `which_league` says that Fantadamus can't keep a second league
yet, and that `same_league=true` replaces the one it has. That stops the loss while the rest is built.

### C4. The `leagues` tool (`mcp/tools/leagues.py`, new; R1.3, R1.4)

`leagues(rename=None, to=None, set_aside=None, bring_back=None)`: with nothing, it lists the player's leagues (name,
active, whether rules and a squad are stored); `to` alone names the unnamed first league; `rename` with `to` renames;
`set_aside` and `bring_back` take a name. It's the 23rd tool, with a description of about 80 words; loading the tools
costs about 17,000 tokens a conversation today, so this adds about 2%.

### C5. Every answer for one league (`mcp/tools/*`, `advice/*`; R3)

- `compare_players`, `player_outlook`, `best_lineup`, `match_card` and `review_round` take `league`, call C2, and on
  `Ask` or `Refused` return the new status `league`, with `leagues` (the names) and a message for Claude, and no number.
  Claude keeps the player's choice for the conversation (each description says so). `round_overview`, `collect` and the
  submit tools don't change (R3.7).
- A league-mate's team is looked up in the chosen league's squads (R3.6): they're under its key already.
- With several active leagues, each result carries `league`, the name (R3.5). The new fields are left out of a result
  when they're unset, so a player with one league gets exactly today's answers (R5.2, AT-6).

### C6. Logs, reviews and calibration (R4.1, R4.2, R4.5)

Nothing changes in the logs' formats. The league key is the `user` of every line, so a review reads its league's
fielded lineup and advice, the season record is counted per league and team (`record(user=key, team)`), and
`final_overrides` counts each league's override once, because it groups by `user`. The chances calibration scores are
counted per player of Serie A, whoever was told them, as today (`last_told`). Lines logged before this slice carry the
player's key, which is their first league's (R5.1).

### C7. Alerts for each league (`cli/lambda_collect.py`, `advice/alerts.py`, `cli/__main__.py`; R4.3, R4.4)

- The check runs for each active league of each player, `check_player` calling `check_alerts` with each league's key,
  the e-mail still addressed by the player (`sns_notify(..., player)`), so the topic's per-player subscriptions don't
  change.
- One league's failure is caught, logged in the run's result, and the next league is checked (R4.4).
- With several active leagues, the alert's title, the e-mail's subject, names the league: `Fantadamus · <league> ·
  Round <n>`, which leaves the text its 240 characters (R4.3).
- The players are found from their files with league keys left out; the Mac's `fantadamus alerts` does the same loop.

### C8. The friend's first league back (`scripts/tools/restore_league.py`, new, one-off; R5.3, R5.4)

Run once, as the deploy profile, after the friend agrees and gives both names, and after tasks 2 to 4 are deployed:

1. It reads, and prints by counts only: the current files under `riccardo` (the second league), the first league's
   rules (the copy kept when the second's replaced them) and its squad (the bucket's version from before), and the log
   lines under `riccardo` with each league's rules.
2. The league more logged answers used keeps `riccardo`; the other is written under `riccardo--2`, then the index with
   both names, then, if the first stays, its rules and squad back under `riccardo`, the second's kept under their time.
   Each write is conditional. Nothing is deleted: the bucket keeps every version. A home with fielded lineups, or one
   already split, is left alone.
3. Without `--write` it only prints what it would do.

The friend's four logged answers all used the first league's rules, and stay under `riccardo`, its key (R5.4). The logs
are append-only and aren't rewritten: if answers are logged under the second league's rules before the restore, the
script counts them, and they stay with the first league's key, affecting at most that round's review. The friend is
asked to hold off until the restore. It must run before 19 January 2027, when the bucket starts deleting the old squad.

### C9. Claude and the guides (R6)

- The tools' descriptions and results carry the league step; the agent prompt doesn't change, so nobody pastes it again
  (R6.1).
- The setup guide gains "Several leagues": naming them, asking about one, leaving one, and a Claude Project per league
  or one for all. The league profile asks for the league's name and says one profile per league (R6.2).
- League names are private, like team names (R6.3): only in the private home, never in logs committed, fixtures or pull
  requests, and an alert goes to its own player.

## Error handling

| Case | What the player sees |
|---|---|
| Several leagues, none named | `league`: "Which league: A or B?" |
| A name they don't have, or one set aside | `league`: the names they have, or how to bring it back |
| A sixth league | Refused: five are active; set one aside first |
| A name another of their leagues has | Refused, naming it |
| Rules or a squad that would replace another league's | `which_league`, nothing stored |
| Two saves at once (the endpoint and the collector, or two requests) | Conditional writes: one retries on the new version (`mvp-online` R3.2) |
| One league's alert check fails | The others are checked; the run's result names the failure |

## Correctness properties

- **P1 (R1.1):** for any sequence of saves to leagues A and B, A's rules and squads are those of A's last saves, whatever
  was saved to B. Model-based, on the local files (`disk_bound`).
- **P2 (R2.1, R2.2):** for stored rules R and any R′ ≠ R saved without a league named and without `same_league`, the
  stored rules stay R; the same for a squad sharing fewer than half its players.
- **P3 (R3.3, R3.1):** with two or more active leagues and none named, every league-dependent tool returns `league` and
  no number; with one named, the answer's numbers are those of that league's rules.

## Testing strategy

- **Unit:** the index (names, five active, rename, set aside), `which`, the guard's table (C3), `restore_league` on
  `moto`.
- **Property:** P1 to P3 in `tests/property/leagues/`.
- **Integration:** the index on `moto` S3 with two writers; the alert run with two leagues, one news item and a failing
  league.
- **Acceptance:** AT-1 to AT-9 in `tests/acceptance/leagues/`; AT-6 records and compares every answer on a fresh copy of
  the owner's home (`mvp-app`'s answers tool); AT-7 online, by counts.

## Cost

Nothing new on AWS. The alert check simulates one lineup per active league, in the last day before a round, so at most
five per player instead of one: seconds in a run that has five minutes.

## Build order (input to tasks.md)

1. The guard (C3's table without leagues), merged first (R7.1); the slice is deployed once, at its end.
2. Leagues: the index, `which`, the `leagues` tool, saving to a named league (C1, C2, C4, C3 with leagues).
3. Every answer for one league (C5).
4. Reviews, records and alerts per league (C6, C7).
5. The friend's first league back (C8), after the slice is deployed.
6. The guides and the checks (C9).
7. The report and the sign-off, after the deploy and the restore.

## Open points

None for the owner. Small choices made here: the key's form (`<player>--<n>`), a new tool rather than more parameters
on `set_league_rules`, and keeping the logs unrewritten.
