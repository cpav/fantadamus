"""Every read tool's answers on a copy of a home, to compare before and after code moves (mvp-app design C12).

`record` asks the read tools on a copy of a home, as `serve` would answer them, at fixed times and with
every request refused, so that nothing is fetched and each run asks the same. `compare` gives the counts and,
for each answer that differs, its tool and the first differing field's path, never a value: the answers are
the owner's.

Usage:
  python -m scripts.tools.answers record --home <copy> --out <file> [--user owner] [--rounds 3]
  python -m scripts.tools.answers compare <before> <after> [--rename [tool:]old=new ...]

The copy is read and written (the answers log their decisions): make a fresh copy for each run.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import datetime as dt
import json
import sys
from collections.abc import AsyncIterator, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ROLES = ("P", "D", "C", "A")


@dataclass
class Compared:
    total: int
    identical: int
    differences: list[str] = field(default_factory=list)


def _renamed(value: Any, renames: Mapping[str, str]) -> Any:
    if isinstance(value, dict):
        return {renames.get(key, key): _renamed(item, renames) for key, item in value.items()}
    if isinstance(value, list):
        return [_renamed(item, renames) for item in value]
    return value


def _first_difference(before: Any, after: Any, path: str = "") -> str | None:
    """The path of the first field that differs, or None when the two are equal."""
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(set(before) | set(after)):
            if key not in before or key not in after:
                return path or "."
            found = _first_difference(before[key], after[key], f"{path}.{key}" if path else key)
            if found is not None:
                return found
        return None
    if isinstance(before, list) and isinstance(after, list):
        if len(before) != len(after):
            return path or "."
        for index, (one, other) in enumerate(zip(before, after, strict=True)):
            found = _first_difference(one, other, f"{path}[{index}]")
            if found is not None:
                return found
        return None
    return None if before == after else (path or ".")


def _load(path: Path) -> list[dict[str, Any]]:
    loaded: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def _for(tool: str, renames: Mapping[str, str] | None) -> dict[str, str]:
    """The renames that apply to one tool's answers: those that name it (`match_card:p_scores`), and those
    that name no tool."""
    found: dict[str, str] = {}
    for named, new in (renames or {}).items():
        scope, _, old = named.rpartition(":")
        if scope in ("", tool):
            found[old] = new
    return found


def compare(before: Path, after: Path, renames: Mapping[str, str] | None = None) -> Compared:
    """Answer by answer, by their keys: identical, or the tool and the first differing field's path."""
    old = {item["key"]: item for item in _load(before)}
    new = {item["key"]: item for item in _load(after)}
    result = Compared(total=len(set(old) | set(new)), identical=0)
    for key in [key for key in old if key not in new]:
        result.differences.append(f"{old[key]['tool']}: only before")
    for key in [key for key in new if key not in old]:
        result.differences.append(f"{new[key]['tool']}: only after")
    for key in [key for key in old if key in new]:
        found = _first_difference(
            _renamed(old[key]["answer"], _for(old[key]["tool"], renames)), new[key]["answer"]
        )
        if found is None:
            result.identical += 1
        else:
            result.differences.append(f"{old[key]['tool']}: {found}")
    return result


def summary(result: Compared) -> str:
    lines = [f"{result.identical} of {result.total} answers identical"]
    lines += [f"  differs: {difference}" for difference in result.differences]
    return "\n".join(lines)


# --- Recording: the one part that follows how the code builds its server. ---


class _Clock:
    """The time each question is asked at, moved by the recorder."""

    def __init__(self, now: dt.datetime) -> None:
        self.now = now

    def __call__(self) -> dt.datetime:
        return self.now


def _refuse(url: str, headers: Mapping[str, str], timeout: float) -> Any:
    raise ConnectionRefusedError("refused while recording answers")


def _offline() -> None:
    """Every fetcher refuses every request and never waits, whatever builds it."""
    from fantadamus.web.fetch import Fetcher

    defaults = dict(Fetcher.__init__.__kwdefaults__ or {})
    defaults.update(transport=_refuse, sleep=lambda _seconds: None)
    Fetcher.__init__.__kwdefaults__ = defaults


def _server(home: Path, user: str, clock: _Clock, user_of: Any = None) -> Any:
    from fantadamus.advice.advisor import load_reading_list
    from fantadamus.advice.app import Config, build_app
    from fantadamus.cli.__main__ import _clubs
    from fantadamus.lake.home import Stores
    from fantadamus.mcp.server import AdvisorServer, load_allowed_hosts, load_instructions
    from fantadamus.mcp.tools import register_tools
    from fantadamus.web.collector import load_collector

    hosts = load_allowed_hosts(ROOT / "config" / "sources.toml")
    config = Config(hosts, _clubs(), load_reading_list(), load_collector())
    server = AdvisorServer(name="fantadamus", instructions=load_instructions())
    app = build_app(Stores.at(home), config, clock, transport=_refuse)
    register_tools(server, app, user_of or (lambda _context: user))
    return server


@contextlib.asynccontextmanager
async def _connected(home: Path, user: str, clock: _Clock, *, http: bool) -> AsyncIterator[Any]:
    """A client of the tools: in-process as on stdio, or over HTTP behind a key, as the endpoint serves them
    (mvp-online AT-5)."""
    from mcp import Client

    if not http:
        async with Client(_server(home, user, clock)) as client:
            yield client
        return
    import httpx2
    from mcp.client.streamable_http import streamable_http_client

    from fantadamus.mcp.http import http_app, running, user_of
    from fantadamus.mcp.keys import Keys, make_key

    key, digest = make_key()
    keys = Keys(load=lambda: {user: digest}, clock=clock)
    web = http_app(_server(home, user, clock, user_of(keys)), keys, public=True)
    async with running(web):
        transport = httpx2.ASGITransport(app=web)
        headers = {"Authorization": f"Bearer {key}"}
        web_client = httpx2.AsyncClient(transport=transport, base_url="http://endpoint", headers=headers)
        mcp_http = streamable_http_client("http://endpoint/mcp", http_client=web_client)
        async with web_client, Client(mcp_http) as client:
            yield client


def _fixtures(home: Path, as_of: dt.datetime) -> list[Any]:
    from fantadamus.advice.advisor import Facts
    from fantadamus.lake.duckdb_store import LakeStore

    return list(Facts.read(LakeStore(home / "lake"), as_of).fixtures)


def _squads(home: Path, user: str) -> dict[str, Any]:
    from fantadamus.league.squads import SquadStore

    return dict(SquadStore(home / "league")._read(user).teams)


def _fielded_rounds(home: Path, user: str) -> list[tuple[int, str]]:
    from fantadamus.league.fielded import FieldedStore

    lineups = FieldedStore(home / "league")._read(user).lineups.values()
    return sorted({(lineup.round, lineup.team) for lineup in lineups})


def _scored_rounds(home: Path) -> list[int]:
    found = (path.stem.removeprefix("round-") for path in (home / "calibration").glob("round-*.json"))
    return sorted(int(name) for name in found if name.isdigit())


def _calibration_reports(home: Path, clock: _Clock, rounds: Sequence[int]) -> Iterator[tuple[str, Any]]:
    from fantadamus.advice.calibrate import Calibrator
    from fantadamus.lake.calibration_store import CalibrationStore
    from fantadamus.lake.decision_log import DecisionLog
    from fantadamus.lake.duckdb_store import LakeStore

    calibrator = Calibrator(
        lake=LakeStore(home / "lake"),
        log=DecisionLog(home / "decisions"),
        store=CalibrationStore(home / "calibration"),
        clock=clock,
    )
    for round in rounds:
        report = calibrator.report(round)
        yield f"calibrate round {round}", None if report is None else report.model_dump(mode="json")


# --- The questions. ---


def _deadlines(fixtures: Sequence[Any], before: dt.datetime, rounds: int) -> list[tuple[int, dt.datetime]]:
    firsts: dict[int, dt.datetime] = {}
    for row in fixtures:
        firsts[row.round] = min(row.kickoff_at, firsts.get(row.round, row.kickoff_at))
    past = sorted((kickoff, round) for round, kickoff in firsts.items() if kickoff < before)
    return [(round, kickoff) for kickoff, round in past[-rounds:]]


def _content(result: Any) -> Any:
    if result.structured_content is not None:
        return result.structured_content
    return [getattr(block, "text", None) for block in result.content]


async def _record(
    home: Path, user: str, rounds: int, now: dt.datetime, *, http: bool = False
) -> list[dict[str, Any]]:
    from mcp import Client

    from fantadamus.lake.home import Stores

    _offline()
    Stores.at(home)  # a home in an earlier layout is moved first, as `serve` would move it
    clock = _Clock(now)
    fixtures = _fixtures(home, now)
    squads = _squads(home, user)
    mine = squads.get("mine")
    asked: list[dict[str, Any]] = []

    async def ask(client: Client, tool: str, label: str, arguments: dict[str, Any]) -> None:
        result = await client.call_tool(tool, arguments)
        asked.append({"key": f"{tool} {label}", "tool": tool, "answer": _content(result)})

    async with _connected(home, user, clock, http=http) as client:
        for tool in sorted((await client.list_tools()).tools, key=lambda tool: tool.name):
            asked.append({"key": f"inputs {tool.name}", "tool": "inputs", "answer": tool.input_schema})
        for round, deadline in _deadlines(fixtures, now, rounds):
            as_of = deadline - dt.timedelta(hours=1)
            clock.now, at = as_of, {"as_of": as_of.isoformat()}
            stamp = f"round {round}"
            for team in sorted(squads):
                await ask(client, "best_lineup", f"{stamp} {team}", {"team": squads[team].team, **at})
            await ask(client, "round_overview", stamp, at)
            for row in sorted((row for row in fixtures if row.round == round), key=lambda row: row.home):
                await ask(
                    client,
                    "match_card",
                    f"{stamp} {row.home}",
                    {"club": row.home, "other_club": row.away, **at},
                )
            if mine is not None:
                for player in mine.players:
                    await ask(
                        client, "player_outlook", f"{stamp} {player.player_id}", {"player": player.name, **at}
                    )
                for role in ROLES:
                    pair = [player for player in mine.players if player.role == role][:2]
                    if len(pair) == 2:
                        names = {"first": pair[0].name, "second": pair[1].name}
                        await ask(client, "compare_players", f"{stamp} {role}", {**names, **at})
        for round, team in _fielded_rounds(home, user):
            kickoffs = [row.kickoff_at for row in fixtures if row.round == round]
            if not kickoffs:
                continue
            clock.now = max(kickoffs) + dt.timedelta(days=1)
            arguments = {"round": round, "team": team, "as_of": clock.now.isoformat()}
            await ask(client, "review_round", f"round {round} {team}", arguments)
    clock.now = now
    for key, report in _calibration_reports(home, clock, _scored_rounds(home)):
        asked.append({"key": key, "tool": "calibrate", "answer": report})
    return asked


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] not in {"record", "compare"}:
        print(__doc__.split("Usage:")[1].strip().replace("  python", "usage: python", 1), file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(prog=f"answers {args[0]}")
    if args[0] == "record":
        parser.add_argument("--home", type=Path, required=True)
        parser.add_argument("--out", type=Path, required=True)
        parser.add_argument("--user", default="owner")
        parser.add_argument("--rounds", type=int, default=3)
        parser.add_argument("--now", type=dt.datetime.fromisoformat, default=dt.datetime.now(dt.UTC))
        parser.add_argument(
            "--http", action="store_true", help="over HTTP behind a key, as the endpoint serves"
        )
        options = parser.parse_args(args[1:])
        asked = asyncio.run(
            _record(options.home, options.user, options.rounds, options.now, http=options.http)
        )
        options.out.write_text(json.dumps(asked, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"recorded {len(asked)} answers")
        return 0
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument(
        "--rename", action="append", default=[], help="[tool:]old=new: a field renamed on purpose"
    )
    options = parser.parse_args(args[1:])
    renames = dict(item.split("=", 1) for item in options.rename)
    result = compare(options.before, options.after, renames)
    print(summary(result))
    return 0 if not result.differences else 1


if __name__ == "__main__":
    raise SystemExit(main())
