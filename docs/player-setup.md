# Set up Fantadamus

Fantadamus tells you who to field in Fantacalcio, inside your own Claude app. It reads the round's lineups and
odds and every player's season figures itself from a short list of approved sites, checks every fact, keeps it and
does the arithmetic. It runs online: you add it to your Claude app in two minutes, below. The rest of the guide, for
running it on your own Mac instead, takes about 15 minutes.

**You need:** online, a Claude account on any plan. On your own Mac instead: a Mac,
[Claude Desktop](https://claude.ai/download) signed in to a Claude plan with web search, and the Terminal app (in
Applications → Utilities). Windows isn't supported for the Mac install.

**What it does:** for the next round, the full lineup for your squad under your league's rules: the eleven, the
bench in order and the formation, with the expected score and the chance of reaching each goal threshold. It also
answers "X or Y?" between two players of the same role, gives one player's outlook ("Will he start? Is he worth
it?"), shows a match on one screen or the whole round at a glance, and after a round reviews the lineup you fielded.

## Use Fantadamus online: nothing to install

Fantadamus runs online, so you only add it to your Claude app. It takes two minutes, and works in Claude on the web,
in Claude Desktop and in the mobile app.

1. **Ask the owner for two things:** the connector's address (it ends in `/mcp`) and your own key. Your key is yours
   alone: don't paste it into a chat, and ask for a new one if it ever leaks. The owner can replace it in a minute.
2. **In Claude, open Settings → Connectors → Add custom connector.** Name it **Fantadamus** and paste the address.
3. **Add your key as a request header.** In the connector's advanced settings, add a header named `Authorization`
   whose value is the word Bearer, a space and your key: `Bearer abc123…`. Save.
4. **On the Free plan** you can add one custom connector: Fantadamus will be it. Pro and higher plans have no such
   limit.
5. **Alerts by e-mail:** when the official lineups change your call, Fantadamus writes to you. The first e-mail
   (from AWS Notifications, "Subscription Confirmation") asks you to confirm: click its link once.
6. **Create a Fantadamus project** with the agent prompt and, if you like, your league profile, as in
   [step 6](#6-create-a-fantadamus-project) below, then ask your first question as in
   [step 7](#7-ask-your-first-question). Claude asks for your league's rules and your squad the first time.
   Playing more than one league? See [Several leagues](#several-leagues).

**If you ran Fantadamus on your Mac before,** move to the online one this way:

1. **Add the connector** as above, with your key.
2. **Remove the local entry.** In Claude Desktop, open Settings → Developer → Edit Config, delete the `fantadamus`
   entry under `mcpServers`, save, and restart Claude Desktop. With both, Claude sees every tool twice and may use the
   Mac's copy, which the online answers don't share.
3. **Keep your Project as it is:** the agent prompt and your league profile stay. Your rules and squad were copied
   online when it went live (the owner's), or Claude asks for them once (anyone else).
4. **The Mac's schedule** (step 8) keeps filling the Mac's own copy. Switch it off once you no longer use the Mac
   install, as step 8 says: `launchctl bootout gui/$(id -u)/com.github.cpav.fantadamus.collect`.

The rest of this guide is for running Fantadamus on your own Mac instead, as it ran before it went online.

## 1. Install uv

uv runs Fantadamus with the right Python version. In Terminal, run:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then quit Terminal (⌘Q) and open it again, so it finds `uv`.

## 2. Get the code

```bash
git clone https://github.com/cpav/fantadamus.git ~/fantadamus
```

If your Mac offers to install "command line developer tools", accept, wait for it to finish, and run the
command again.

## 3. Check that it runs

```bash
cd ~/fantadamus && uv run --frozen --no-dev fantadamus --help
```

The first run downloads what it needs (a minute or so), then prints the command `serve`.

## 4. Note two paths

```bash
which uv
```

```bash
echo ~/fantadamus
```

You'll paste both into Claude Desktop's settings: typically `/Users/YOU/.local/bin/uv` and
`/Users/YOU/fantadamus`, where `YOU` is your Mac user name.

## 5. Add Fantadamus to Claude Desktop

1. Quit Claude Desktop (⌘Q).
2. Open its settings file. If it doesn't exist yet, this creates it:

   ```bash
   mkdir -p ~/Library/Application\ Support/Claude && touch ~/Library/Application\ Support/Claude/claude_desktop_config.json && open -a TextEdit ~/Library/Application\ Support/Claude/claude_desktop_config.json
   ```

3. If the file is empty, paste this, replacing `YOU` with your Mac user name (both places) and `your-name`
   with a short lower-case name for yourself (letters, digits or `-`), for example `marco`:

   ```json
   {
     "mcpServers": {
       "fantadamus": {
         "command": "/Users/YOU/.local/bin/uv",
         "args": ["--directory", "/Users/YOU/fantadamus", "run", "--frozen", "--no-dev", "fantadamus", "serve", "--user", "your-name"]
       }
     }
   }
   ```

   If the file already has content, keep it and add the `"mcpServers": { … }` part as one more entry at the
   top level, separated from its neighbour by a comma. If it already has an `"mcpServers"` section, add only
   the `"fantadamus": { … }` entry inside it.

4. Save, then check the file. This prints it back, or names the line with a mistake:

   ```bash
   python3 -m json.tool ~/Library/Application\ Support/Claude/claude_desktop_config.json
   ```

5. Open Claude Desktop. In **Settings → Developer**, `fantadamus` should show as running.

## 6. Create a Fantadamus project

A project with Fantadamus's instructions makes Claude use the tools without being asked every time.

1. In Claude Desktop, open **Projects** and create one called **Fantadamus**.
2. Open the agent prompt, either at
   [`docs/agent-prompt.md` on GitHub](https://github.com/cpav/fantadamus/blob/main/docs/agent-prompt.md) or in
   `~/fantadamus/docs/agent-prompt.md`. Copy everything **below the `---` line**.
3. Paste it into the project's **instructions**.
4. Optional, and it saves typing: fill in your league profile. Copy
   [`docs/league-profile-template.md`](https://github.com/cpav/fantadamus/blob/main/docs/league-profile-template.md),
   fill it in and paste it **below the agent prompt**, in the same instructions. It holds your league's rules, your
   squad and how you like to play. Leave out what you don't know: Claude will ask. Keep your filled-in copy to
   yourself, because it holds your league's team names and rosters.
5. Save. In a chat in that project, open the tools menu under the message box and make sure **web search** and
   **fantadamus** are both on.

## 7. Ask your first question

In a new chat in the Fantadamus project, ask for example:

> Who do I field this round?

- **The first time**, Claude needs your league's rules and your squad. With a league profile, it saves them itself.
  Without one, it asks: bonuses and maluses, offering the Classic values (goal +3, assist +1, yellow −0.5, and so
  on), then the goal thresholds, the bench, substitutions and allowed formations, any modifiers and the captain,
  and your players. You can change any of it later by asking.
- **Or paste your league's rulebook.** Claude turns it into Fantadamus's rules, then reads back what's priced and
  what's left out: check that it understood. A rule Fantadamus can't price yet, such as the home factor, is saved
  by name, and every answer says its score leaves it out. What a rule can be is in
  [`docs/league-rules.md`](https://github.com/cpav/fantadamus/blob/main/docs/league-rules.md).
- Claude Desktop asks permission before each Fantadamus tool. "Allow always" is fine: everything runs on
  your Mac.
- Fantadamus reads the round's pages itself. If one can't be read, or a player needs his profile, Claude reads the
  pages Fantadamus lists, submits what they say and asks again. The first answer can take a minute or two; later ones
  reuse what's stored.
- The answer starts with the formation, the expected score and the chance of each threshold, then the eleven, the
  bench in order, the calls that matter and what to check before the deadline.
- If you'd rather play someone else, say so. Claude says once what that costs, then helps with your choice.

You can also ask "Lautaro or Thuram this round?", "Which formation?", "How do I order my bench?" or "Will Lautaro
start?". For a match, ask "Tell me about Inter–Como": its card gives the odds as plain chances, the goals and clean
sheets, both likely elevens and how sure they are, who's out, the penalty takers, the likeliest scorers and your
players in it, first. For the whole round, ask "Where are the goals this round?" or "Which keepers are safest?".

If Claude answers without showing a Fantadamus tool block, say "Use Fantadamus for this".

## Several leagues

Fantadamus keeps each of your leagues apart: its rules, your squad, your league-mates' teams, your reviews and your
alerts.

- **Add a league** by giving its rules with its name: "My other league is called Serie B Amici; here's its rulebook."
  If your first league has no name yet, Claude asks for it first. Then give your squad in that league.
- **Ask about one** by naming it: "In Serie B Amici, who do I field?" If you play several and don't say which,
  Claude asks once and keeps your answer for the rest of the chat. Each answer names its league.
- **Nothing is replaced by mistake.** Rules that differ from those stored, or a squad that shares fewer than half its
  players with yours, are saved only once Claude knows which league they're for. A transfer or two is saved as
  before.
- **Rename, leave or come back:** "Rename Serie B Amici to Lega del bar", "I've left Lega del bar", "I'm back in Lega
  del bar". A league you've left is kept, but no longer offered or checked for alerts. Up to five leagues are active
  at once.
- **Alerts** come as one e-mail for each league whose lineup changed, with the league's name in the subject.
- **Projects:** one Claude Project works for all your leagues. A Project for each, with its own league profile,
  saves naming the league in every question.

## 8. Keep the forecast fresh (optional)

Your Mac can check the round's lineups and odds in the background, so answers are already fresh when you
ask, even minutes before the deadline. Every 15 minutes it looks at what's due, and reads Fantacalcio-Online's
round page only if something is: lineups twice a day from three days before a match, every 3 hours on the
last day; odds daily, then every 3 hours; official lineups every 15 minutes in the 75 minutes before
kickoff; and at least once a day, so that it finds the next round as soon as the site shows it. Once a day it also reads Fantacalcio.it's statistics page, with every player's season figures, its
penalty-takers page and the table. It reads the injured and suspended pages daily, twice a day in the two days before a round; Wikipedia's pages
of the Champions League, Europa League, Conference League and Coppa Italia weekly, daily in a week with one of their
matches; and Fantacalcio-Online's round ratings the morning after each round. Rest days, injuries, bans and a rater's
claim show on the match card and the outlook as context: what they say never moves a number.
Nothing runs while your Mac sleeps. A page it couldn't reach, because the Mac had no network yet or the site didn't
answer, is tried again at the next run, so a closed lid costs only the time it was closed.

Paste this whole block into Terminal, with `your-name` replaced by the name you gave in step 5 (`owner` if you
gave none). It writes the schedule with your own paths. If you cloned Fantadamus somewhere other than `~/fantadamus`,
change that folder everywhere it appears in the block (four places) first:

```bash
mkdir -p ~/Library/LaunchAgents ~/fantadamus/data/local/collect
cat > ~/Library/LaunchAgents/com.github.cpav.fantadamus.collect.plist <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.github.cpav.fantadamus.collect</string>
  <key>ProgramArguments</key>
  <array>
    <string>$(which uv)</string>
    <string>--directory</string>
    <string>$HOME/fantadamus</string>
    <string>run</string>
    <string>--frozen</string>
    <string>--no-dev</string>
    <string>fantadamus</string>
    <string>collect</string>
    <string>--due</string>
    <string>--user</string>
    <string>your-name</string>
  </array>
  <key>StartInterval</key>
  <integer>900</integer>
  <key>StandardOutPath</key>
  <string>$HOME/fantadamus/data/local/collect/schedule.log</string>
  <key>StandardErrorPath</key>
  <string>$HOME/fantadamus/data/local/collect/schedule.log</string>
</dict>
</plist>
EOF
```

Then switch it on:

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.github.cpav.fantadamus.collect.plist
```

To see what it did, run `cd ~/fantadamus && uv run --frozen --no-dev fantadamus collect --report`: the last
run, and when the page last worked. To switch it off:

```bash
launchctl bootout gui/$(id -u)/com.github.cpav.fantadamus.collect
```

### Alerts: when the news changes your lineup

In the last 24 hours before a round's deadline, each time the schedule stores a new official lineup, a probable
lineup or an injury or ban, Fantadamus works your lineup out again. If your eleven, the formation, the captain or a
role's first bench player has changed from the lineup you last asked for, a notification says what to change and
why. It needs your squad and league rules saved, as `best_lineup` does.

1. **Your name in the schedule.** The block above passes it with `--user`. If you set the schedule up before
   alerts, paste the block again with your name, then switch the schedule off and on.
2. **Let the notifications through.** Run `cd ~/fantadamus && uv run --frozen --no-dev fantadamus alerts --test`.
   A sample notification appears at the top right of the screen. If it doesn't, open System Settings →
   Notifications → Script Editor and allow notifications: macOS shows the ones sent with `osascript` under Script
   Editor's name.
3. **What was sent:** `uv run --frozen --no-dev fantadamus alerts` lists the last alerts and the calls kept to
   compare with.
4. **To turn alerts off**, add this to your private configuration file, `~/.config/fantadamus/private.toml`, and
   delete it to turn them back on:

   ```toml
   [alerts]
   enabled = false
   ```

## After a round: your review

About 12 hours after a round's last match, ask:

> How did my round 11 go?

Claude asks what you fielded (the eleven, the bench in order, the captain and vice) or whether you followed the advice,
and your total from your league's app. Fantadamus works out your real score from the statistics page the way your
league scores it, and puts your app's total beside it. Then each choice you made against the advice: what it was
expected to cost when you made it, and what it really did. A choice is judged by the first, because one round is
mostly luck. Over the season it keeps a record of whether your overrides pay off, and says when it's too early to
tell. What you fielded and your reviews stay on your Mac.

## How it checks itself

There's nothing to do here. About 12 hours after a round's last match, at your next question or scheduled run,
Fantadamus reads who really started and scores the chances it gave. Your next lineup says how that went, in one line.
It also keeps each player's chances and what happened, on your Mac, as the evidence for recalibrating its numbers.
When there's enough, it proposes better values; nothing changes until the owner approves one, and
`docs/calibration-log.md` says what changed and why. A review of an earlier round is worked out on today's values, so
it can differ a little from what you were told then.
To see the whole report:

```bash
cd ~/fantadamus && uv run --frozen --no-dev fantadamus calibrate --round 11
```

## Keeping it up to date

```bash
cd ~/fantadamus && git pull
```

Then quit Claude Desktop with ⌘Q and open it again: closing its window isn't enough, because the Fantadamus server
keeps running the code it started with. If `docs/agent-prompt.md` has changed, copy it again as in step 6 and paste it
again over the old one in the project's instructions, keeping your league profile below it.

## If something goes wrong

- **Claude says Fantadamus is busy and didn't store a fact, or couldn't confirm that it was stored** (online only): ask
  Claude to submit it again a minute later. A fact sent twice is stored once.
- **Claude doesn't know a tool or an answer this guide describes:** Claude Desktop is still running older code. Quit
  it with ⌘Q and open it again.
- **`fantadamus` shows an error in Settings → Developer:** the log is in
  `~/Library/Logs/Claude/mcp-server-fantadamus.log`. Send the last lines to whoever shared this guide.
- **The schedule (step 8) seems idle:** its output is in `~/fantadamus/data/local/collect/schedule.log`;
  "Nothing due." is normal between reads.
- **`collect --report` shows a page as failed:** the Mac had no network yet, or the site didn't answer. There's
  nothing to do: it's tried again at the next run, 15 minutes later while the Mac is awake.
- **An answer says facts are missing that were stored, after a crash or a copy by hand:** in the `fantadamus`
  folder, run `uv run fantadamus rebuild`. It writes the stored facts again from what was read, and reads no page.
- **Starting over:** your league rules, your squads, the stored facts, the log of answers and the scores are in
  `~/fantadamus/data/local/`. Quitting Claude Desktop and deleting that folder resets everything.

Your data stays on your Mac. For now each player collects their own facts; a shared online version comes
later.
