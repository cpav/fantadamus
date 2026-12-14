"""Private data can't be committed: these paths are git-ignored, shared files aren't (R2.10)."""

from __future__ import annotations

import json
import plistlib
import re
import tomllib
from pathlib import Path

import pytest
from scripts.checks._common import run_command

ROOT = Path(__file__).resolve().parents[2]
PROMPT_BUDGET = 13_000
"""Characters. Our own budget, not a limit of Claude's: Claude reads the prompt on every question."""

MUST_BE_IGNORED = [
    "data/local/league/owner-squads.json",
    "data/local/league/owner-fielded.json",
    "data/local/reviews/2026-11.jsonl",
    "data/local/calibration/round-11.set.json",  # mvp-recalibrate R1.2
    "data/local/calibration/proposal.json",  # mvp-recalibrate R8.1
    "private.toml",
    "config.private.toml",
    ".env",
    ".env.local",
    "data/private/rosters.csv",
    "data/local/lake/bronze/x.parquet",
    "bin/terraform",
    "infra/bootstrap/terraform.tfstate",
    "infra/bootstrap/terraform.tfstate.backup",
    "infra/stack/.terraform/providers/x",
    "plan.tfplan",
    ".claude/settings.local.json",
    ".claude/launch.json",
]
MUST_BE_TRACKABLE = [
    ".terraform.lock.hcl",
    "infra/bootstrap/.terraform.lock.hcl",
    "private.example.toml",
    ".claude/settings.json",
]


def _ignored(path: str) -> bool:
    return run_command(["git", "-C", str(ROOT), "check-ignore", "--no-index", "-q", path]).returncode == 0


@pytest.mark.parametrize("path", MUST_BE_IGNORED)
def test_private_paths_ignored(path: str) -> None:
    assert _ignored(path), f"{path} must be git-ignored"


@pytest.mark.parametrize("path", MUST_BE_TRACKABLE)
def test_committed_paths_not_ignored(path: str) -> None:
    assert not _ignored(path), f"{path} must stay committable"


def test_readme_claude_desktop_setup() -> None:
    """mvp-x-or-y task 7.4 (R13.3): the README shows the Claude Desktop entry, with uv's full path."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    block = readme.split("claude_desktop_config.json", 1)[1].split("```json\n", 1)[1].split("```", 1)[0]
    server = json.loads(block)["mcpServers"]["fantadamus"]
    assert server["command"].startswith("/")
    assert server["command"].endswith("/uv")
    assert server["args"][:2] == ["--directory", "/path/to/fantadamus"]
    assert server["args"][2:] == ["run", "--frozen", "fantadamus", "serve", "--user", "owner"]


def test_player_guide_setup() -> None:
    """mvp-x-or-y task 9.2 (R13.4): a second player can set Fantadamus up from the guide alone."""
    guide = (ROOT / "docs" / "player-setup.md").read_text(encoding="utf-8")
    assert "git clone https://github.com/cpav/fantadamus.git" in guide
    block = guide.split("```json\n", 1)[1].split("```", 1)[0]
    server = json.loads(block)["mcpServers"]["fantadamus"]
    assert server["command"].endswith("/.local/bin/uv")
    assert server["args"][0] == "--directory"
    assert server["args"][2:] == ["run", "--frozen", "--no-dev", "fantadamus", "serve", "--user", "your-name"]
    assert "Project" in guide
    assert "docs/agent-prompt.md" in guide


def test_player_guide_schedule() -> None:
    """mvp-collect task 7.2 (R7.2): the guide has the player install a launchd agent that runs `collect --due`
    every 15 minutes, with their own paths filled in by the shell, and shows how to switch it off; since
    mvp-alerts task 4.1 (R5.1), with their name, so that alerts are about their squad."""
    guide = (ROOT / "docs" / "player-setup.md").read_text(encoding="utf-8")
    heredoc = guide.split("<<EOF\n", 1)[1].split("\nEOF\n", 1)[0]
    filled = heredoc.replace("$(which uv)", "/Users/you/.local/bin/uv").replace("$HOME", "/Users/you")
    plist = plistlib.loads(filled.encode())
    assert plist["StartInterval"] == 900
    assert plist["ProgramArguments"] == [
        "/Users/you/.local/bin/uv",
        "--directory",
        "/Users/you/fantadamus",
        "run",
        "--frozen",
        "--no-dev",
        "fantadamus",
        "collect",
        "--due",
        "--user",
        "your-name",
    ]
    switch_on = guide.split("launchctl bootstrap", 1)[1].split("\n", 1)[0]
    assert f"{plist['Label']}.plist" in switch_on
    assert f"launchctl bootout gui/$(id -u)/{plist['Label']}" in guide


def test_docs_name_every_role() -> None:
    """mvp-roles task 7.1 (R7.1): the answer formats give a keeper's lines, and the README the new tool."""
    formats = (ROOT / "docs" / "answer-formats.md").read_text(encoding="utf-8")
    assert "clean sheet" in formats.split("## 2. The full lineup")[0]
    assert "clean sheet" in formats.split("## 4. One player")[1].split("## 5.")[0]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "`player_outlook`" in readme
    assert "statistics page" in readme.split("## Status")[0]


def _agent_prompt() -> str:
    """What a player pastes into their Project, its lines joined wherever they break."""
    text = (ROOT / "docs" / "agent-prompt.md").read_text(encoding="utf-8")
    return " ".join(text.split("\n---\n", 1)[1].split())


def test_agent_prompt_covers_the_lineup() -> None:
    """mvp-lineup task 8.1 (R9.1, R9.4, R6.2): Claude knows it can pick the lineup, and how to say it."""
    prompt = _agent_prompt()
    for part in (
        "`set_squad`",
        "`best_lineup`",
        # What the tools can answer with.
        "`squad`",
        "`choose`",
        "`refused`",
        "a league-mate's",
        # Formats 2, 3 and 6.
        "**How to answer a full lineup**",
        "eight rounds out of ten",
        "the bench in order",
        "the higher ceiling",
        '"Which formation?"',
        '"How do I order my bench?"',
        # The league profile.
        "**If the Project has a league profile**",
        "ask only for what it leaves out",
        "never the numbers",
        # Warnings, what could improve them and the user's own choice.
        "Give every warning",
        "`improve`",
        "Try it once",
        "state the cost once and then help with their choice",
        # How the last round went.
        "last_round",
        "Say it once",
        # Two roles, with a squad.
        "formation call, which `best_lineup` makes",
        # The translator (mvp-rules R4).
        "ready_made",
        "`priced` and left_out",
        "never guess a value",
        "what it needs",
        # Formula rules and the captain in the answer.
        "rules_worth",
        "the captain and the vice",
        "start, leave_out, formation or captain",
    ):
        assert part in prompt, part
    for gone in ("A lineup has a setup step of its own", "start, leave_out or formation"):
        assert gone not in prompt, gone
    for stale in ("aren't supported yet", "in a later slice", "For now they answer two questions"):
        assert stale not in prompt, stale
    assert len(prompt) < PROMPT_BUDGET


def test_agent_prompt_covers_the_review() -> None:
    """mvp-review task 7.2 (R5.5): Claude knows it can review a round and how to say it, and the guide and the
    method say how a review reads."""
    prompt = _agent_prompt()
    for part in (
        "**How to review a round**",
        "`review_round`",
        "`fielded`",
        "as_advised",
        "app_total",
        "not_ready",
        "never by the result",
        "the likely causes",
        "say none was asked before the lock",
        "too early before three rounds",
        "what couldn't be counted",
    ):
        assert part in prompt, part
    assert len(prompt) < PROMPT_BUDGET
    guide = " ".join((ROOT / "docs" / "player-setup.md").read_text(encoding="utf-8").split())
    assert "## After a round: your review" in guide
    assert "stay on your Mac" in guide
    method = " ".join((ROOT / "docs" / "method.md").read_text(encoding="utf-8").split())
    assert "**Review the user's lineup**" in method
    formats = (ROOT / "docs" / "answer-formats.md").read_text(encoding="utf-8")
    assert "## 7. The review" in formats


def test_agent_prompt_covers_the_cards() -> None:
    """mvp-cards task 7.1 (R6.4, R6.5): Claude knows the two tools and when to call them, within the prompt's
    budget, the guide says what to ask, and format 5 is the card as built, with the overview beside it."""
    prompt = _agent_prompt()
    for part in ("`match_card`", "`round_overview`", "each tool's description says how to show it"):
        assert part in prompt, part
    assert len(prompt) < PROMPT_BUDGET
    guide = " ".join((ROOT / "docs" / "player-setup.md").read_text(encoding="utf-8").split())
    assert "Tell me about" in guide
    assert "Where are the goals this round?" in guide
    formats = (ROOT / "docs" / "answer-formats.md").read_text(encoding="utf-8")
    card = formats.split("## 5. The match card", 1)[1].split("\n## 6.", 1)[0]
    for part in ("Built in `mvp-cards`", "The round overview", "listed as out by", "last five results"):
        assert part in card, part
    later = formats.split("## Later, in their own specs", 1)[1]
    assert "Context" in later  # rest days have left "Later": mvp-sources built them (its task 9.1)


def test_player_guide_covers_the_lineup() -> None:
    """mvp-lineup task 8.3 (R9.2): what it now answers, how to give a squad and rules, and where the profile
    goes."""
    guide = " ".join((ROOT / "docs" / "player-setup.md").read_text(encoding="utf-8").split())
    for part in (
        "the full lineup",
        "docs/league-profile-template.md",
        "below the agent prompt",
        "your squad",
        "your league's rules",
        "Who do I field this round?",
        "paste it again",
        "fantadamus calibrate --round",
    ):
        assert part in guide, part
    assert "come in later versions" not in guide

    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    for part in (
        "`best_lineup`",
        "`set_squad`",
        "docs/league-profile-template.md",
        "fantadamus calibrate --round",
        "`mvp-lineup`",
    ):
        assert part in readme, part
    assert "then the full lineup with the bench and the formation | In progress" not in readme

    formats = (ROOT / "docs" / "answer-formats.md").read_text(encoding="utf-8")
    full = formats.split("## 2. The full lineup", 1)[1].split("## 3. The formation call", 1)[0]
    assert "Built in `mvp-lineup`" in full
    assert "Next slices" not in full
    for part in (
        "What that costs",
        "Round 10's forecasts",
    ):  # the user's own choice, and the line on the last round
        assert part in full, part
    assert "Built in `mvp-lineup`" in formats.split("## 3. The formation call", 1)[1].split("## 4.", 1)[0]
    assert "Built in `mvp-lineup`" in formats.split("## 6. The bench order", 1)[1].split("## Later", 1)[0]


def test_league_rules_guide_covers_the_vocabulary() -> None:
    """mvp-rules task 5.3 (R5.3, R4.5): every event and every part of a formula rule, worked examples, and the
    one case that needs code."""
    from typing import get_args

    from fantadamus.contracts.league import EventName, FormulaRule, Unit

    guide = " ".join((ROOT / "docs" / "league-rules.md").read_text(encoding="utf-8").split())
    for event in get_args(EventName):
        assert f"`{event}`" in guide, event
    for field in (*FormulaRule.model_fields, *Unit.model_fields):
        assert f"`{field}`" in guide, field
    for value in ("`average`", "`sum`", "`each`", "`nobody`", "`bonus_or_goal`", "`captain`"):
        assert value in guide, value
    for part in (
        "## Worked examples",
        "## What's left out",
        "## Adding an event with a new estimate",
        "`other_rules`",
        "src/fantadamus/contracts/league/__init__.py",
        "src/fantadamus/league/rules.py",
    ):
        assert part in guide, part
    method = " ".join((ROOT / "docs" / "method.md").read_text(encoding="utf-8").split())
    assert "formula rules" in method.split("## A1.", 1)[1].split("## A2.", 1)[0]
    assert "formula rules" in method.split("## A7.", 1)[1].split("## A8.", 1)[0]
    assert "saved penalt" in method.split("## A6.", 1)[1].split("## A7.", 1)[0]


def test_mutation_run_stays_fast() -> None:
    """Phase gate (`quality.md`). `mutmut` forks for each change and DuckDB hangs in a fork, so any test that
    reaches the lake hangs until its timeout and counts as a kill. A real run spent 97% of its time on that,
    and the score was false. The run uses fast tests only, and stops itself."""
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    mutmut = config["tool"]["mutmut"]
    assert mutmut["only_mutate"] == [
        "src/fantadamus/engine/*",
        "src/fantadamus/domains/calibration.py",
        "src/fantadamus/domains/review.py",  # mvp-review task 2
        "src/fantadamus/domains/cards.py",  # mvp-cards task 2
        "src/fantadamus/domains/recalibration.py",  # mvp-recalibrate task 4
        "src/fantadamus/domains/alerts.py",  # mvp-alerts task 4
        "src/fantadamus/lake/months.py",  # mvp-store task 6
        "src/fantadamus/lake/collect_log.py",  # mvp-fixes task 6
        "src/fantadamus/web/cadence.py",  # mvp-fixes task 6
    ]

    selected: set[Path] = set()
    for path in mutmut["pytest_add_cli_args_test_selection"]:
        selected.update((ROOT / path).glob("test_*.py"))
    ignored = {
        ROOT / arg.removeprefix("--ignore=")
        for arg in mutmut["pytest_add_cli_args"]
        if arg.startswith("--ignore=")
    }
    assert ignored <= selected
    assert len(selected - ignored) > 25
    for test in selected - ignored:
        text = test.read_text(encoding="utf-8")
        for slow in ("LakeStore", "duckdb", "_harness", "fantadamus.mcp"):
            assert slow not in text, f"{test.name} reaches the lake or the tools: {slow}"
    assert "--timeout=30" in mutmut["pytest_add_cli_args"]

    # What `make mutate` runs, as make expands it: one run per part, each stopped after 10 minutes
    # (mvp-gate R1.5).
    runs = [
        line
        for line in run_command(["make", "-n", "-s", "mutate"], cwd=ROOT).stdout.splitlines()
        if "mutmut" in line
    ]
    assert len(runs) == 2
    for run in runs:
        assert "alarm" in run
        assert " 600 " in run
        assert "HYPOTHESIS_PROFILE=dev" in run
        assert "--group mutation" in run
    assert "mutants/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_no_sql_file_without_sqlfluff() -> None:
    """mvp-gate R4.2: `sqlfluff` left the gate while the repository had no `.sql` file. One arriving needs it
    back in `make check`, as `engineering-foundation` R4.3 says."""
    dev = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["dependency-groups"]["dev"]
    if any(dependency.startswith("sqlfluff") for dependency in dev):
        return
    tracked = run_command(["git", "-C", str(ROOT), "ls-files", "*.sql"]).stdout.split()
    assert not tracked, (
        f"a SQL file needs sqlfluff back in make check (engineering-foundation R4.3): {tracked}"
    )


def test_method_marks_each_calibrated_value() -> None:
    """mvp-recalibrate R10.1: each value in the calibration log is marked calibrated in the method, with the
    date and the constant's name, in place of its *(start)* mark."""
    log = (ROOT / "docs" / "calibration-log.md").read_text(encoding="utf-8")
    method = (ROOT / "docs" / "method.md").read_text(encoding="utf-8")
    entries = re.findall(r"^## (\d{4}-\d{2}-\d{2}): (.*?)(?=^## |\Z)", log, re.MULTILINE | re.DOTALL)
    assert entries
    for date, entry in entries:
        for name in re.findall(r"^\| `([A-Z_]+)` \|", entry, re.MULTILINE):
            assert re.search(rf"\*\(calibrated {date}[^)]*`{name}`", method), (date, name)


def test_answer_formats_show_rest_days() -> None:
    """mvp-sources task 9.1 (R2.3, R3.2, R5.2, R8.1): the card and the outlook show rest days, why a player is
    out and until when, and a rater's claim; rest days leave "Later"; the method and the player guide say
    where the new facts come from and that they move no number."""
    formats = (ROOT / "docs" / "answer-formats.md").read_text(encoding="utf-8")
    card = formats.split("## 5. The match card", 1)[1].split("### The round overview", 1)[0]
    outlook = formats.split("## 4. One player", 1)[1].split("## 5. The match card", 1)[0]
    later = formats.split("## Later, in their own specs", 1)[1]
    for part in (
        "days' rest",
        "thigh muscle injury",
        "back from",
        "has him starting",
        "one booking from a ban",
    ):
        assert part in card, part
    for part in ("days' rest", "rates him", "above the other desks"):
        assert part in outlook, part
    assert "Rest days" not in later
    method = " ".join((ROOT / "docs" / "method.md").read_text(encoding="utf-8").split())
    for part in ("rest days", "injury and ban detail", "the league's rating", "rater's bias"):
        assert part in method, part
    guide = " ".join((ROOT / "docs" / "player-setup.md").read_text(encoding="utf-8").split())
    for part in ("Wikipedia", "injured and suspended pages", "round ratings", "never moves a number"):
        assert part in guide, part


def test_answer_formats_show_alerts() -> None:
    """mvp-alerts task 4.1 (R5.1): alerts leave "Later" for a section of their own, in the alert's shape."""
    formats = (ROOT / "docs" / "answer-formats.md").read_text(encoding="utf-8")
    alert = formats.split("## 8. An alert", 1)[1].split("## Later, in their own specs", 1)[0]
    later = formats.split("## Later, in their own specs", 1)[1]
    for part in ("Official lineup out", "Start Costa instead of Bianchi", "first defender", "240 characters"):
        assert part in alert, part
    assert "**Alerts:**" not in later
    assert "Amazon SNS" in later


def test_the_guide_lets_notifications_through() -> None:
    """mvp-alerts task 4.1 (R5.1): the player guide passes the user to the schedule, sends a sample to let the
    notifications through, and names the switch; the delivery order marks the slice."""
    guide = (ROOT / "docs" / "player-setup.md").read_text(encoding="utf-8")
    for part in (
        "<string>--user</string>",
        "fantadamus alerts --test",
        "Script Editor",
        "[alerts]",
        "enabled = false",
    ):
        assert part in guide, part
    product = (ROOT / ".kiro" / "steering" / "product.md").read_text(encoding="utf-8")
    assert "Alerts (`mvp-alerts`)" in product


def test_the_readme_names_every_command() -> None:
    """mvp-store task 6.1 (AT-10, R5.4): the README names each of the command line's commands, from the
    command line's own list."""
    from fantadamus.cli.__main__ import _parser

    usage = _parser().format_usage()
    found = re.search(r"\{([a-z,]+)\}", usage)
    assert found is not None, usage
    commands = found.group(1).split(",")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "rebuild" in commands
    assert [command for command in commands if f"fantadamus {command}" not in readme] == []


def test_player_setup_covers_online() -> None:
    """mvp-online R8.1 (design C8): a player adds the custom connector with their key as a request header,
    knows what the Free plan allows, and confirms the alerts' e-mail; the Mac install stays as the
    alternative."""
    guide = " ".join((ROOT / "docs" / "player-setup.md").read_text(encoding="utf-8").split())
    online = guide.split("## Use Fantadamus online", 1)[1].split("## 1. Install uv", 1)[0]
    for needed in (
        "Add custom connector",
        "`/mcp`",
        "`Authorization`",
        "`Bearer abc123",
        "one custom connector",
    ):
        assert needed in online, needed
    assert "Subscription Confirmation" in online
    assert guide.index("## Use Fantadamus online") < guide.index("## 1. Install uv")
