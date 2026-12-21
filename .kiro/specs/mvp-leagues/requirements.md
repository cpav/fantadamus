# Requirements Document: `mvp-leagues` (between Phase 3 and v1)

Status: **Approved by the owner, 2026-12-20**, with all three recommendations · Workflow: requirements-first · Depends on: `mvp-online`
(signed off 2026-12-16) · Abbreviation: `lg` · Research: the online home and the code on 20 December 2026 (counts below,
no names)

## Introduction

A player can be in more than one league, with a squad and rules of their own in each. Fantadamus keeps several squads
for a player but one set of rules, so it really supports one league. Testing online showed what that costs. On 20
December the friend set up a second league, and it replaced the first without a word: five groups of settings changed
(the events, the formula rules, the bench size, the substitutions and the goal thresholds), and the new squad shares 2
of its 25 players with the old one. This slice gives each player several leagues, kept apart, and stops any league from
being replaced by accident.

How it works today:

| What | Kept by | With two leagues |
|---|---|---|
| Rules (`league/rules.py`) | Player | The second set replaces the first; the old one is kept under its time, but no tool can use it |
| Squads (`league/squads.py`) | Player and team name; without a name it's the player's own | The second own squad replaces the first, and no copy is kept beside it: only the bucket's old versions have it, for 30 days |
| Fielded lineups, reviews and the season record | Player, team and round | Two own teams' rounds mix, scored under the current rules |
| Alerts (`advice/alerts.py`) | Player, for their own squad only | Only the last league saved gets them |

Saving the second team under a name avoids the overwriting, but it's then scored under the first league's rules, with no
warning, and gets no alerts.

**Not in this spec:**

- two players of the same league sharing its rules: each keeps their own copy, as today;
- two own teams in one league: the second is saved under a team name, as today, or as a league of its own;
- Mantra leagues, and rules that need the opponent's team (`product.md`, further notes);
- scoring a past round under rules changed since: a review uses its league's current rules, as today;
- any change to a chance, a value or a constant.

## Glossary

| Term | Meaning |
|---|---|
| League | A name, its rules, the player's own squad in it, their league-mates' squads, and the lineups and reviews of those teams |
| Active league | One the player still plays: it's offered, answered for and checked for alerts |
| League set aside | One the player has left: kept, but not offered or checked |
| League-dependent answer | One that uses a league's rules or squad: the lineup, "X or Y?", the outlook, the match card and the review |

## Requirements

### Requirement 1: A player has several leagues

**User Story:** As a player in two leagues, I want each one's rules and squad kept, so that I can ask about either.

- **R1.1** THE SYSTEM SHALL keep several leagues for each player, each with its own rules, squads, fielded lineups and
  reviews. Nothing saved in one league SHALL change another.
- **R1.2** A league SHALL have the name the player gives it, matched whatever its case and accents, and no two of a
  player's leagues SHALL share one. Two players may use the same name: their leagues stay apart.
- **R1.3** A player's only league MAY have no name. WHEN that player adds a second THE SYSTEM SHALL ask for both names,
  and store nothing until it has them.
- **R1.4** A player SHALL be able to rename a league, set one aside, and bring one back.
- **R1.5** THE SYSTEM SHALL keep at most five active leagues for a player, and refuse a sixth with the reason: each one
  is a lineup to simulate in every alert check.

### Requirement 2: Nothing is replaced by accident

**User Story:** As a player setting up another league, I want to be asked before anything I saved is replaced.

- **R2.1** WHEN rules that differ from the stored ones are saved without saying which league they're for THE SYSTEM
  SHALL store nothing, and ask whether they change a league it knows, by name, or belong to a new one.
- **R2.2** WHEN the player's own squad is saved without saying which league it's for, and shares fewer than half of its
  players with the stored one, THE SYSTEM SHALL do the same. A squad that shares half or more is a transfer: it's stored,
  as today, if the player has one active league.
- **R2.3** THE SYSTEM SHALL keep the squad a new one replaces, under its time, as it keeps replaced rules.
- **R2.4** After saving rules or a squad THE SYSTEM SHALL say which league it saved them to.

### Requirement 3: Every answer is for one league

**User Story:** As a player with two leagues, I want each answer under the right league's rules, and to see which one it's
for.

- **R3.1** A league-dependent answer SHALL use one league's rules and squads, and no other's.
- **R3.2** WHILE a player has one active league, THE SYSTEM SHALL answer without asking which, as today.
- **R3.3** WHEN a player has several active leagues and a league-dependent question doesn't say which THE SYSTEM SHALL
  give no number, name the leagues and have Claude ask (decision 1). Claude SHALL keep the player's choice for the rest
  of the conversation.
- **R3.4** IF the league named isn't one of the player's THEN THE SYSTEM SHALL say so and name theirs, never guess the
  nearest. One set aside is named as such.
- **R3.5** WHILE a player has several active leagues, every league-dependent answer SHALL name its league.
- **R3.6** A league-mate's team SHALL be looked for in the league asked about only.
- **R3.7** Questions that don't depend on a league, such as the round at a glance and collecting facts, SHALL never ask
  for one.

### Requirement 4: Reviews, records and alerts for each league

**User Story:** As a player, I want to be told when the news changes my lineup in either league, and each league's season
told apart.

- **R4.1** THE SYSTEM SHALL log each league-dependent answer, review and alert with its league.
- **R4.2** A review SHALL use its league's rules, squad, fielded lineup and advice, and the season record SHALL be
  counted for each league and team.
- **R4.3** THE alert check SHALL cover each active league of each player, and send one e-mail for each league whose call
  changed. With several active leagues, the e-mail SHALL name the league.
- **R4.4** IF one league's check fails THEN THE SYSTEM SHALL still check the others, and report the failure in the log.
- **R4.5** Calibration SHALL count each player's override once for each league. The chances it scores don't depend on a
  league, and are counted as today.

### Requirement 5: What's stored today

**User Story:** As a player with one league, I want nothing to change; as the friend, I want my first league back.

- **R5.1** What's stored for a player today SHALL become their first league, with its history, with nothing for them to do
  and nothing lost. Lines logged before this slice SHALL still read.
- **R5.2** For a player with one league, every answer SHALL stay as it is today, field by field, apart from the league's
  name once it has one.
- **R5.3** THE friend's first league SHALL be restored beside the second from the rules and the squad kept online, with
  the friend's agreement and the name they choose (decision 3). It SHALL be done before 19 January 2027, when the bucket
  deletes the old squad.
- **R5.4** THE friend's answers logged so far SHALL go to the league whose rules they used, which the log keeps with each
  answer.

### Requirement 6: Claude, the guides and privacy

- **R6.1** This SHALL work with the agent prompt the players have already pasted: the tools' descriptions and results
  carry what Claude needs. Any change to the prompt SHALL be optional for them, and fit its 13,000-character budget.
- **R6.2** THE setup guide and the league profile SHALL say how to add, name, choose and leave a league, and how to set up
  a Claude Project for each.
- **R6.3** League names are personal data, like team names: they SHALL never reach the repository, its fixtures or a pull
  request, and an alert SHALL name a league to its own player only.

### Requirement 7: Proof, order and cost

- **R7.1** Requirement 2 SHALL land first, in its own pull request. It's deployed with the rest of the slice, once, at
  its end (the owner, 2026-12-21: "do all tasks and stop at the end of the slice"); until then the friend saves nothing
  new, as asked on 2026-12-20.
- **R7.2** Each change SHALL come with its test written first. The slice SHALL need no new AWS resource, dependency,
  service or account, and SHALL work the same on the Mac's home.
- **R7.3** Each deploy SHALL wait for the owner's approval of its plan, as today.

## Acceptance tests

| Test | Proves | Requirement |
|---|---|---|
| AT-1 | Two leagues with different rules and squads are saved, asked about in turn, renamed, set aside and brought back; neither changes the other, and a second player's league of the same name stays apart; a sixth is refused | R1 |
| AT-2 | The friend's case replayed on synthetic data: new rules, then a squad with 2 of 25 players in common, saved with no league named; nothing is stored and the league is asked for. A squad with three transfers is stored, and the one it replaces is kept | R2 |
| AT-3 | With two leagues, each league-dependent tool asks which and gives no number; with the league named, it answers under that league's rules and says so; an unknown name is refused; the overview and `collect` never ask | R3 |
| AT-4 | One player with two leagues and one piece of news that changes one call: one e-mail, naming that league; with a failing league beside it, the other is still checked | R4.3, R4.4 |
| AT-5 | Reviews of the same round in two leagues use their own rules and lineups, and each has its own season record; each league's override is counted once | R4.1, R4.2, R4.5 |
| AT-6 | On a copy of the owner's home: no step to take, and every recorded answer equals the one before the slice, field by field; lines logged before the slice read as the first league's | R5.1, R5.2 |
| AT-7 | Online, after the deploy: the friend has both leagues, each with its squad of 25 and its own rules, and a lineup from each; checked by counts, noted in the report | R5.3, R5.4 |
| AT-8 | The tools' descriptions and results name the league step; the prompt is inside its budget; the guide and the profile cover several leagues; no new dependency or AWS resource in the plan's snapshot | R6, R7.2 |
| AT-9 | Requirement 2's pull request is merged before the others; the deploy's plan was approved by the owner first; both noted in the report | R7.1, R7.3 |

## Review (Analyze-Requirements style)

- **Ambiguity:** "league-dependent" is defined by a list, in the glossary. "Half of its players" counts the new squad's
  players who are in the stored one. "Every answer stays as it is" is the tool's structured result, compared field by
  field (AT-6).
- **Conflict:** asking which league (R3.3) against answering fast before a deadline. It costs one short question in a
  conversation, and none when the player names the league or has only one. Answering under the wrong league's rules looks
  right and isn't, which is worse (decision 1).
- **Conflict:** asking before replacing (R2.1, R2.2) against an easy update after a transfer. Transfers change a few
  players at a time and are stored as today. Rules rarely change in mid-season, so any difference asks.
- **Gap, accepted:** a wholly rebuilt squad in the same league, as after a season's auction, asks once too.
- **Gap, accepted:** with one league, a second league whose squad shares half its players would still be taken for a
  transfer. Its rules are saved first and differ in practice, so R2.1 asks; if they don't differ, the replaced squad is
  kept (R2.3).
- **Testability:** every requirement has a test. The friend's restored league is checked online by counts (AT-7), never
  by names.
- **Dependencies:** `mvp-rules` and `mvp-lineup` (rules and squads), `mvp-review` (fielded lineups and the record),
  `mvp-alerts` and `mvp-online` (the alert check and its e-mail).

## Decisions for the owner

All three decided by the owner on 2026-12-20, as recommended ("Approve, as recommended").

1. **When a player has several leagues and doesn't say which, what happens?** Recommendation: Claude asks, once in a
   conversation. The alternative, a default league whose name the answer shows, saves the question but gives a wrong
   answer to whoever misses the name.
2. **When is it built?** Recommendation: now, while rounds 16 to 18 are played, and before v1's requirements. It loses
   data today, and v1's friends' leagues need it anyway. It changes no chance or value. The alternative, waiting for v1,
   means a second key and a second connector for each extra league until then.
3. **How does the friend get the first league back?** Recommendation: you ask for their agreement and the two names, and
   the agent restores it from the copies kept online. The alternative is that they enter the rules and the 25 players
   again.
