# Answer formats

Status: **proposed 2026-10-31**, from the owner's examples (2026-10-30) and the "weather app" vision, for the
owner's review. This page is the shape every answer takes. Each slice builds the formats it needs, and the agent
prompt ([`agent-prompt.md`](agent-prompt.md)) tells Claude how to render them. The samples are illustrative:
the players and numbers are made up; only the shape is real.

## The forecast frame: every answer

An answer reads like a good weather forecast: a chance, why, how sure, how it has moved, how fresh. The numbers
keep moving until the deadline, and that's where a forecast's job ends: decisions are made before it.

1. **One context line first:** the round, when it locks and at which match, and how fresh the facts are.
   `Round 11 · locks Fri 6 Nov 20:45 at Venezia–Udinese · updated 12 minutes ago`
2. **The headline:** the decision in one line, with its margin and a plain label: *coin flip* (under about 0.15
   points), *lean* (0.15 to 0.5) or *clear* (over 0.5). The margin is what the choice is worth, which counts only when
   both players get a rating.
3. **Why, in one line**, then the few numbers that carry it.
4. **How sure:** each chance carries its confidence: *official*, *agree* (how many sources), *disputed* (how far
   apart) or *one source*.
5. **How it moved:** since the user's last question, or the last 24 hours. "Up from 60% yesterday: Gazzetta now
   has him starting." When nothing moved, say "unchanged since Wednesday".
6. **What would flip it, and what to check before the lock**, in a line each.
7. **Sources at the bottom**, by name, once each.

Rules for all of them:

- Only the tools' numbers, rounded the way people say them (47%, about 1.3, about 6.7).
- Say what's missing and what was assumed; never invent a chance.
- Keep it short, and end by offering the breakdown.
- Context (a new coach, a rumour) widens the uncertainty more than it moves the number, and is shown when used.

## 1. "X or Y?"

Built in `mvp-x-or-y` and `mvp-collect` for forwards, and in `mvp-roles` for every role. Two players of different
roles get each player's outlook (format 4) and no verdict: that choice is the formation call (format 3).

```text
Round 11 · locks Fri 6 Nov 20:45 at Venezia–Udinese · updated 12 minutes ago

Start Rossi, put Bianchi first on the bench: lean, 0.4 points.

Inter–Como: Inter 58% to win, Como 19%; Inter expected to score about 1.9, Como about 0.9.

Rossi (Inter, centre-forward): starts and takes the penalties
  • Starts 92%: four outlets agree; Bianchi, his rival, is at 35%. Penalties: 3 scored from 3.
  • 45% to score if he starts; worth about 8.1 points.
  • Form: 5 goals, 2 assists in 9; average rating 6.8. Up from 85% on Wednesday: Sky now has him starting.

Bianchi (Genoa, forward): likely starter in a harder match
  • Starts 80%: disputed, outlets between 55% and 95%.
  • 31% to score if he starts; worth about 7.6, less if he only comes on late.
  • Form: 3 goals in 9; average rating 6.4. Unchanged since Wednesday.

Would flip it: Rossi on the bench in the official lineup (about 17:00 Sunday).
Before the lock: neither plays in the deadline match.
Not in these numbers: your league's attack modifier, which counts in the full lineup.

Sources: Fantacalcio-Online, round 11 probable lineups · Fantacalcio.it, table · Fantacalcio.it, penalty takers
```

For a keeper, a clean sheet takes the place of the chance to score:

```text
Ferrari (Napoli, keeper): starts in the easier match
  • Starts 97%: four outlets agree.
  • 34% chance of a clean sheet; expected to concede about 1.1; worth about 5.4.
  • Form: average rating 6.4 in 9 rated games, 9 goals conceded. Unchanged since Wednesday.
```

Two keepers of one club are covered, so there's no margin:

```text
Field Ferrari, the likelier starter. Moretti, of the same club, plays exactly when he doesn't, so the place is
covered.
```

## 2. The full lineup

Built in `mvp-lineup`, with `best_lineup`. It needs the user's squad, given with `set_squad`, and the league's full
rules: allowed formations, bench and substitution rules, and the scoring thresholds. Both can come from the player's
[league profile](league-profile-template.md).

```text
Round 11 · locks Fri 6 Nov 20:45 at Venezia–Udinese · updated 12 minutes ago

3-4-3 · expected about 73 points (66 to 80 in eight rounds out of ten)
Chance of reaching 66: 79% · 72: 55% · 78: 29%
Includes your league's defence modifier, worth about +1.2 points on average
Captain Rossi, vice Marino: the armband is worth about +0.8 points on average

Keeper    Ferrari (Napoli v Lazio)        starts 99% official · 6.3 · 34% clean sheet
Defence   Esposito (Inter v Como)         starts 92% agree (4) · 6.6
          Romano (Roma v Sassuolo)        starts 88% agree (4) · 6.4
          Ricci (Milan at Genoa)          starts 85% agree (3) · 6.2
Midfield  Marino (Atalanta at Monza)      starts 95% agree (4) · 7.0 · takes the free kicks
          Greco (Inter v Como)            starts 90% agree (4) · 6.7
          Bruno (Juventus at Fiorentina)  starts 75% disputed (55–90%) · 6.5
          Gallo (Bologna at Parma)        starts 89% agree (4) · 6.4
Attack    Rossi (Inter v Como)            starts 92% agree (4) · 8.1 · 45% to score · penalties
          Bianchi (Genoa v Milan)         starts 80% disputed (55–95%) · 7.6 · 31% to score
          Conti (Lazio at Napoli)         starts 87% agree (4) · 7.4 · 36% to score

Bench, in order
  Keeper    Moretti: plays exactly when Ferrari doesn't, so the slot is covered
  Defence   1. Fontana (6.1)  2. Caruso (5.9)
  Midfield  1. Mancini (6.3)  2. Rizzo (6.0)
  Attack    1. De Luca (7.2): first in if any forward misses out  2. Lombardi (6.8)

The calls
  Formation: your 3rd forward (Conti 7.4) beats a 4th defender (Fontana 6.1) and a 5th midfielder (Mancini 6.3),
  so 3-4-3 is clear.
  3rd forward: Conti 7.4 v De Luca 7.2: lean Conti, though Lazio at Napoli is the harder match; De Luca is first
  off the bench, so Bianchi's disputed place is covered.

Out and doubtful
  Out: Costa (injured until 29 January)
  Doubtful: Bruno 75%, disputed: Juventus play Sunday 20:45, after the lock, so the bench covers him.

Most likely to score: Rossi 45% · Conti 36% · Bianchi 31% · Marino 18% · Esposito 9%

Since your last lineup (Wednesday): Bruno 85% → 75% (Gazzetta now has a ballottaggio); expected 74 → 73.

Before the lock: no player of yours is in Venezia–Udinese, so this lineup is final unless news breaks.

Worth knowing: Genoa v Milan has no over/under yet, so its goals rest on the 1X2 alone.

Round 10's forecasts: chances of starting scored 0.130 over 520 players, against 0.240 for always guessing the average.
Lower is better.

Sources: Fantacalcio-Online, round 11 probable lineups · Fantacalcio.it, table · Fantacalcio.it, penalty takers ·
Fantacalcio.it profiles (11)
```

The user's own choice gets the same lineup, with its cost said once:

```text
What that costs: Fontana instead of Ricci gives up about 0.3 points.
Chance of reaching 66: 79% → 77% · 72: 55% → 53%.
Your call: with Fontana in, Caruso is first on the defence's bench.
```

## 3. The formation call

Built in `mvp-lineup`, from the same call as the lineup: the formation falls out of the ranking, by comparing the
marginal players.

```text
Round 11 · locks Fri 6 Nov 20:45 · updated 12 minutes ago

Stay with 3-4-3: clear, about 1.1 points over 3-5-2.

Your 3rd forward (Conti, 7.4) is worth clearly more than a 4th defender (Fontana, 6.1) or a 5th midfielder
(Mancini, 6.3).
3-4-3: about 73 · 55% to reach 72     3-5-2: about 71.9 · 49%     4-4-2: about 71.7 · 47%
Would flip it: Conti on the bench in the official lineup; then De Luca comes in, still 3-4-3.
```

## 4. One player: "Will he start? Is he worth it?"

Built in `mvp-roles`, with `player_outlook`: one player's outlook, and the start of every other answer.

```text
Round 11 · Inter–Como, Sun 8 Nov 18:00 · updated 12 minutes ago

Rossi starts 92%: four outlets agree. Bianchi, his rival, is at 35%.
45% to score if he starts; worth about 8.1 points; takes the penalties (3 from 3).
Up from 85% on Wednesday: Sky now has him starting.
Inter: 3 days' rest since the Champions League on Wednesday 4 November.
Fantacalcio.it rates him 0.30 above the other desks, over 9 matches.
Official lineup: about 17:00 Sunday, after your lock; field him.
Sources: Fantacalcio-Online, round 11 probable lineups · Wikipedia, Champions League · Fantacalcio-Online, ratings
```

- **Rest days and a rater's claim are context** (`mvp-sources`): said as their lines, never in a number. A player the
  injured or suspended page has out gets his reason and return ("out: thigh muscle injury, back from late November"),
  and the line "one booking from a ban" where the page lists him among the diffidati.
- **A defender's fixture line** (`mvp-scoreline`): what this match's expected goals, against his club's usual, add to
  or take from his rating, in points: "Fixture: −0.27 on his rating: Inter usually concede 1.0 a match and are
  expected to concede 1.7 here." Said only when it isn't 0; a midfielder's and a forward's fixture is inside his
  value, as before.

For a keeper:

```text
Round 11 · Napoli–Lazio, Sun 8 Nov 12:30 · updated 12 minutes ago

Ferrari starts 97%: four outlets agree.
34% chance of a clean sheet; expected to concede about 1.1; worth about 5.4.
Unchanged since Wednesday.
Official lineup: about 11:30 Sunday, after your lock; field him.
Sources: Fantacalcio-Online, round 11 probable lineups · Fantacalcio.it, statistics
```

## 5. The match card

Built in `mvp-cards`: one fixture of the next round on one screen, asked by one club or both. It comes from the same
facts and the same values as every other answer, so a card and an "X or Y?" never disagree.

```text
Inter v Como · Sun 22 Nov 18:00 · round 12 locks Fri 20 Nov 20:45 · updated 12 minutes ago

Your players: Rossi (Inter) 88% to start, worth about 7.4; Greco (Inter) 60%, about 6.6.

Inter 58% · draw 23% · Como 19%. Expected goals: Inter about 1.9, Como about 0.9; 3 goals or more 52%.
Clean sheets: Inter 41%, Como 15%. Two odds pages, 3 points apart.
Defence: a regular Inter defender's rating +0.18 for this match's expected goals, Como's −0.24.
So far: Inter 2.0 scored and 0.9 conceded a match, 7 won, 1 drawn, 1 lost; last five W W D W W.
        Como 1.5 and 1.1 a match, 5 won, 2 drawn, 2 lost; last five W L D W W.

Inter: 3 days' rest since the Champions League on Wednesday 18 November; a European week.
Como: 7 days' rest since Serie A on Sunday 15 November.

Inter: four outlets agree on nine places. Disputed: the right wing, Greco 60% v Mancini 40% (Sky has Mancini).
Out: Costa, thigh muscle injury, back from late November (listed as out by 3 outlets).
     Ferri, banned for round 12. Russo: Sky has him starting; Fantacalcio.it's injury page has him out.
Greco is one booking from a ban.
Como: the striker is disputed, Bianchi 55% v Neri 45%.
Penalties: Rossi (Inter, 3 scored of 3), Lombardi (Como, 1 of 2).
Most likely to score: Rossi 45%, Greco 22%, Lombardi 20%.
Rotation risk: Como's Ferri usually starts, and is 45% this time.
Official lineups are due about an hour before kickoff.

Sources: Fantacalcio-Online, round 12 · Fantacalcio.it, statistics, table, penalty takers, injuries, bans ·
Wikipedia, Champions League
```

- **In this order:** the context line, the user's players first, the match in numbers, each side's season so far, each
  side's rest days, the lineups with their disputed places and who's out, the takers, the likeliest scorers, the rotation risks, when the
  official lineups are due, and the sources at the bottom.
- **The defence line** (`mvp-scoreline`): for a regular defender of each side, what the match's expected goals, against
  that side's season, add to or take from his rating. It moves the defenders' values, which the card's players show.
- **The season so far is context.** The record and the last five results (oldest first) are what happened; the numbers
  come from the odds, and the form never moves one.
- **Out means "listed as out by N outlets"**, never "injured", unless the injured or suspended page says why and until
  when (`mvp-sources`): then its reason and return come first. A player that page has out while an outlet has him
  starting is said as a disagreement; his chance of starting stays the outlets'.
- **Rest days, injuries, bans and a rater's claim are context:** they move no number. A card carries each side's
  rest-days line only, to stay within its size.
- **Two chances of scoring** (`mvp-app`): the card's `p_scores_in_match` is a player's chance of scoring in the
  match, starting or coming on, and ranks the likeliest scorers; `p_scores`, in every other answer, is his chance if
  he starts.
- **Without league rules** the points are Classic's, and the card says so. A viewer in a live chat gets one at once.
- **Past the deadline,** a match of that round comes as it stood then, said so.

### The round overview

The whole round at a glance, team-level only, in kickoff order. A question across the round ("where are the goals?",
"which keepers are safest?") is answered from it, then any fixture's card is offered.

```text
Round 12 · locks Fri 20 Nov 20:45

Fri 20:45  Venezia v Udinese   Udinese 41%, draw 30%    goals 1.0 v 1.2   clean sheets 30% · 37%   3+ 42%
Sun 18:00  Inter v Como        Inter 58%, draw 23%      goals 1.9 v 0.9   clean sheets 41% · 15%   3+ 52%
Sun 20:45  Roma v Lazio        Roma 39%, draw 31%       goals 1.3 v 1.1   clean sheets 33% · 27%   3+ 44%

Safest keepers this round: Inter's (41%), Udinese's (37%). Most goals expected: Inter v Como.

Sources: Fantacalcio-Online, round 12
```

## 6. The bench order

Built in `mvp-lineup`, from the same call as the lineup: who goes first in each role, and why.

```text
Bench order for round 11. Your league subs like for like, the first bench player with a rating, up to 3.

Attack:   1. De Luca: 81% to start, so he'll have a rating if a starter misses out  2. Lombardi
Defence:  1. Fontana  2. Caruso
Keeper:   Moretti covers Ferrari exactly: same club, so one of the two always plays.
```

## 7. The review

Built in `mvp-review`, after a round: what the user fielded against the advice, each choice judged by what it was
expected to cost when it was made, and what it really did. A forecast's job ends at the deadline; the review looks
back at it and keeps judgement and luck apart.

```text
Round 11 · your review

You scored 71.5 (3 fantasy goals), inside the forecast: about 73, from 66 to 80 in eight rounds out of ten.
Your league's app says 72.5, a point apart: a substitution the app made differently, an own goal or a late
correction would explain it.

Your choices, judged by what they were expected to cost:
  Caruso for Fontana in defence: expected to cost 0.3; this round it gained 1.5.
  Rossi as captain, not De Luca: expected to cost 0.1, a coin flip; this round it cost 2.
  Lombardi first on the bench in attack: no substitute came on, so it cost nothing.
In all: expected to cost 0.4; this round your choices lost 0.5. The advice would have scored 72.

Your record over 4 rounds: 6 overrides, expected to cost 1.2, a real gain of 2.5. A run of luck could give
anything within 4.1 either way, so it's still mostly luck. Your app's total matched in 3 of 4 rounds.

Not counted: Moretti, two matches between the statistics reads; decisive goals, which the reads don't show.

Sources: Fantacalcio-Online, round 11 · Fantacalcio.it, statistics, table, penalty takers
```

- **The real score** is the league's own: each player's rating and events from the statistics page read before and
  after the round, the league's substitutions, formula rules, captain and thresholds.
- **Each choice** is judged by its expected cost, with the same labels as a forecast; what it really did sits beside
  it as one round's outcome, never in its place. A bench order counts only where a substitute came on.
- **The parts needn't add up** to the whole, because substitutions and modifiers link players; the whole is given
  too.
- **Following the advice** gives no choices: the real score against the expected one and its range.
- **No advice asked:** the advice is replayed from the facts stored before the lock, and the review says so.
- **The record** says how much it can tell: too early before three rounds, mostly luck while the gain is within its
  margin, then whether the overrides paid off or cost.
- **The user's app total**, when given, sits beside the real score, with the likely causes when they differ by more
  than half a point. The record says how often it matched, once a round has one (`mvp-fixes`): the tool gives the
  line. What the reads couldn't count is named, by player or by kind of event.
- **Its sources** are the pages it rests on: the facts priced at the lock, and the statistics reads before and after
  the round that give the real score (`mvp-fixes`).

## 8. An alert

Built in `mvp-alerts`: the one answer nobody asks for. In the last 24 hours before a round's deadline, after the
scheduled run on the Mac has stored a new official lineup, an outlet's probable lineup or a line of the injured or
suspended pages, Fantadamus works the user's lineup out again on the facts then. If the call has changed since the
lineup they last saw, a notification says so.

```text
Fantadamus · Round 12
Official lineup out
Start Costa instead of Bianchi: the official lineup has Bianchi on the bench. Fontana is now your first defender
off the bench.
```

- **The call** is the eleven, the formation, the captain and vice where the league has them, and the first bench
  place in each role. A move further down the bench, or a chance that moved without changing the call, sends nothing.
- **The action comes first**, then why: of the player who lost his place, then the one who took it, the first fact
  read since that explains the move. The official lineup first ("has Bianchi on the bench", "leaves him out of the
  squad"), then the injured or suspended page ("the injury page has Neri out: thigh muscle injury", "Neri is
  banned"), then the probable lineups ("give Rossi 40% to start, from 75%"). A swap no one player's news explains
  says it comes "on the newest lineups and odds"; the formation, the vice and the bench carry no cause.
- **The subtitle** names the strongest news: official lineup out, ban news, injury news, probable lineups moved.
- **At most 240 characters**, what a Mac shows once the notification is opened; further changes are counted: "And 2
  more changes: ask for your lineup."
- **One alert per changed call.** The next check compares with it, so the same change isn't sent twice; a call that
  changes back is sent as a change. Asking for the lineup after an alert makes that the call compared.
- **Nothing is guessed:** without a squad and the league's rules, or when the facts don't give a lineup, nothing is
  sent. A squad or rules saved since the last call make the next one the call compared, silently.
- **Only on the Mac** for now, through macOS's own notifications; `fantadamus alerts` lists what was sent.

## Later, in their own specs

- **Context, on the match card:** "Como's new coach takes his first match. That widens Como's lineup uncertainty; it
  doesn't move the numbers." It needs a source for news with its route approved; `mvp-sources` left match news for v1
  (the owner, 2026-11-11).
- **Alerts once online:** the same alert through a notification service such as Amazon SNS, with Phase 3.
