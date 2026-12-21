# Your league profile

Fill this in and paste it into your Claude Project's instructions, below the agent prompt
([setup guide](player-setup.md)). Then the Project knows your league from the first question: Claude saves your rules and
squad with Fantadamus once, and follows your preferences in every answer.

- **Keep your filled-in copy to yourself.** It holds your league's team names and rosters, so it never goes in this
  repository.
- **Leave out what you don't know.** Claude will ask, and offer the most common value.
- **When something changes,** such as a transfer or a rule, tell Claude and update this text.
- **Playing several leagues?** Fill in one profile for each, with its name
  ([several leagues](player-setup.md#several-leagues)).

---

## My league

- League name: (as you'll say it to Claude, which keeps each of your leagues apart by it)
- Number of teams:
- Format: head to head / total points
- Ratings used: Fantacalcio.it / other (Fantadamus's numbers use Fantacalcio.it's ratings; another rater makes them less exact)

## Bonuses and maluses

The Classic values are in brackets. Change any your league sets differently.

- Goal: (+3); or by role, keeper / defender / midfielder / forward:
- Decisive goal, on top of the goal: (not in Classic)
- Assist: (+1)
- Set-piece assist, in place of the assist: (not in Classic)
- Penalty scored: (+3)
- Penalty missed: (−3)
- Penalty saved: (+3)
- Own goal: (−2)
- Yellow card: (−0.5)
- Red card: (−1)
- Goal conceded, for a keeper: (−1)
- Clean sheet, for a keeper: (+1); and for other roles, if your league gives one:

## Goal thresholds

- Points for the first fantasy goal: (66)
- Then: every 6 points / this table:

## Lineup rules

- Bench places:
- Substitutions per round: (commonly 3 to 5)
- How a player without a rating is replaced: same role only / role first, then bench order / bench order first
- Allowed formations: (3-4-3, 3-5-2, 4-3-3, 4-4-2, 4-5-1, 5-3-2, 5-4-1)
- A player without a rating and no substitute keeps this vote: (none)

## Modifiers and the captain

Fantadamus counts these in a lineup's score. The common values are in brackets: change any your league sets differently,
or describe your own ([what a rule can be](https://github.com/cpav/fantadamus/blob/main/docs/league-rules.md)).

- Defence modifier: (the keeper and the three best defenders, averaged, with at least four defenders fielded: from 6 +1,
  from 6.5 +3, from 7 +6)
- Attack modifier: (each forward who didn't score: from 6.5 +0.5 up to +2 from 8, by half points)
- Captain: (the captain's pure vote, his vice's when he has none: from −2.5 below 4 to +2.5 from 8.5, by half points)
- Another modifier:

## Other rules my league uses

Fantadamus can't price these yet, and every answer says its score leaves them out. List any you use, with what it needs:

- Home factor (needs the opponent's team):
- Draw or superiority bonuses, or the rule of 59 (need the opponent's team):
- Fair play (not priced yet):
- Anything else:

## My team

- Team name:
- Keepers (name and club):
- Defenders:
- Midfielders:
- Forwards:

## Other teams I ask about (optional)

- Team name, and its squad by role:

## How I like to play

Claude uses these to explain and prioritise. They never change the numbers.

- Formation habits (for example, "usually 3-4-3; the fourth defender or fourth midfielder decides"):
- High ceiling or safe floor:
- Players in a ballottaggio, and likely late substitutes:
- How I choose my keeper:
- When I go against the numbers, and how I want that handled:
- My weekly routine (for example, a draft two days before, a check of the official lineups before the lock, a review after the
  round):
- Language for answers:
