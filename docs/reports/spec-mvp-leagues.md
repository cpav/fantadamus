# Spec report: `mvp-leagues`

2026-12-20 to 2026-12-21 · Between Phase 3 and v1 · **Signed off by the owner on 2026-12-21** (task 7.2): "Sign both
off", with `mvp-confirmed`, which decision 2 became

A player can keep several leagues, each with its own rules, squads, reviews and alerts, and nothing they save is
replaced by accident. It's deployed, and the friend's two leagues are kept apart again. League names, team names and
rosters aren't reproduced here: they stay in the private home.

## What happened

On 20 December, testing online, the friend set up a second league. Fantadamus kept several squads for each player but
one set of rules, so the second league replaced the first without a word. Five groups of settings changed, and the new
squad shared 2 of its 25 players with the old one. The old rules were kept under their time; the old squad was left
only in the bucket's earlier versions, which it deletes after 30 days.

## What the spec delivered

- **The guard** (task 1, #249). `set_league_rules` stores nothing when the rules change a setting already stored, and
  `set_squad` when an own squad shares fewer than half its players with the stored one. Each returns `which_league`
  with what differs; `same_league=true`, or naming the league, says it's the same one. A transfer is stored as before,
  and a setting left unset is filled in without asking, as the setup step does. A replaced own squad is kept under its
  time, as replaced rules already were.
- **Leagues** (task 2, #250). Each league is stored under a key that every store already took as its player. A
  player's first league keeps their key, so nothing stored before moved; each further league is stored under
  `<player>--<n>`. An index per player holds the names, matched whatever their case and accents, with at most five
  active. A new tool, `leagues`, lists, names, renames, sets aside and brings back. Only rules start a league, so a
  misspelt name never does.
- **Every answer for one league** (task 3, #251). The five league-dependent tools take `league`. With several leagues
  and none named, they return `league` with the names and no number, and Claude asks once per chat; each answer names
  its league. A player with one league gets exactly the answers they got before.
- **Reviews, records and alerts for each league** (task 4, #252). Reviews, season records and overrides already went
  by key. The alert check now covers each active league: one e-mail for each league whose call changed, its subject
  naming the league, and one league's failure leaves the others checked.
- **The friend's split** (task 5, #253). `scripts/tools/restore_league.py` works the two leagues out from what was
  stored and logged: the first league's rules are the copy kept when the second's replaced them, and its squad the
  bucket's earlier version. The league the logged answers used keeps the player's key. Dry run by default, counts only.
- **The guides** (task 6, #254). "Several leagues" in the setup guide, one league profile per league. The agent prompt
  is unchanged, so nobody pastes it again.

## Acceptance tests

| Test | Result |
|---|---|
| AT-1 two leagues kept apart, renamed, set aside, brought back; a sixth refused; another player's same name apart | Pass |
| AT-2 the friend's case on synthetic data: nothing stored, the league asked for; a transfer stored | Pass |
| AT-3 every league-dependent tool asks, then answers under each league's rules; the overview never asks | Pass |
| AT-4 one alert, naming the league whose call changed; a failing league leaves the other checked | Pass, but the failure wasn't logged, as R4.4 asks: found 2027-01-01, fixed in `mvp-online` task 11 |
| AT-5 reviews, records and overrides per league | Pass |
| AT-6 one league's answers unchanged; and on a copy of the owner's Mac home, main before the slice against the slice | Pass: 131 of 131 answers identical |
| AT-7 online, the friend's two leagues by counts, and a lineup from each | Pass (below) |
| AT-8 the tools carry the league step; the prompt in its budget; the guide and profile cover several leagues | Pass |
| AT-9 the guard merged first; the deploy's plan approved by the owner first | Pass |

Properties P1 (a league's saves never change another's), P2 (the guard never replaces) and P3 (an answer is for the
league named, or the only one) run in the gate.

## The gate

`make check` on the whole slice: **19 of 19 checks, 2,270 tests passed, 10 skipped**, coverage 96.7 % of lines and
92.9 % of branches. CI green on every pull request, #249 to #254. No new dependency, AWS resource or service:
`uv.lock`, `pyproject.toml` and `infra/` are unchanged. The two time-budget tests overran only when the whole suite ran
on eight local workers, and pass alone and in `make check`.

## The deploy and the split, 2026-12-21

- **The plan**, approved by the owner: `Plan: 1 to add, 2 to change, 1 to destroy`, the new code package replacing the
  old one and both Lambdas pointed at it. `Apply complete! Resources: 1 added, 2 changed, 1 destroyed`; the smoke test
  passed.
- **The names checked against the data** before writing: the league the owner named as having no defence bonus is the
  first one, with no formula rules; the current one has the defence modifier.
- **The split**, with the two names the owner gave. The first league (rules of 16 December, 25 players, all 4 logged
  answers and both alert lines) kept the friend's key; the second (20 December, 25 players, nothing logged) moved to a
  key of its own. Nothing was deleted. The friend had saved nothing since the second league replaced the first.
- **AT-7**, read back from the online home: two active leagues under their names; rules of 16 and 20 December, no
  formula rules against the defence modifier, benches of 12 and 7, two squads of 25 sharing 2 players; each name found
  whatever its case, an unknown one refused; the owner's own league unchanged, one league under their key. On a local
  copy of the lake, with every log kept apart from the home: without a league named, `best_lineup` asks which; for each
  league, a round 17 lineup under its own rules, 3-4-3, with a bench of 12 and 7, expected 70.0 and 71.1.

## Changes to the approved spec

- **One deploy, at the end** (R7.1, AT-9). The guard was to be deployed alone first. The owner asked for every task and
  a stop at the end of the slice, so it was merged first and deployed with the rest.
- **Task 6 split in two:** the guides (6) before the deploy, the report and sign-off (7) after it.
- **Only rules start a league** (design C3): a squad naming a league the player doesn't have is refused.
- **The alert's title names the league** (design C7), not its text, which keeps its 240 characters.

## Found on the way: the penalty takers dropped out of answers for a few hours

Not part of this spec, and not changed by it. The scheduled run reads the penalty takers' page every day; when the page
hasn't changed, it confirms it and stores nothing. An answer reads facts captured in the last 14 days, so once the last
stored read is that old, answers stop seeing them, and the collector stores the page again only at its next read. An
answer can't read the page on demand meanwhile: its interval is 24 hours, and the confirmation counts. On 21 December
the takers, stored on 7 December and confirmed 12 times since, dropped out at 12:07 UTC, until the day's read at about
16:00; an answer in between asks Claude to read the page. The European fixtures page would drop out on 29 December.
A small spec, `mvp-confirmed`, stores an unchanged page again once its stored read is a week old (decision 2).

## Decisions for the owner

1. **Sign `mvp-leagues` off?** Recommendation: yes. Every task is done, AT-1 to AT-9 pass, it's deployed and the friend
   has both leagues back. Tell the friend: his leagues are back under the two names, Claude asks which one when he
   doesn't say, and he can rename either by asking.
2. **Fix the gap with `mvp-confirmed`?** Recommendation: yes, before the winter break: its requirements are drafted
   separately for your approval.
