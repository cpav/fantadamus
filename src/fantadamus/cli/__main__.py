"""The `fantadamus` command line.

- `serve`: run the advisor's MCP server on stdio, for Claude Desktop (ADR-0005).
- `collect`: read the round page and Fantacalcio.it's statistics, penalty-takers and table pages now, and
  store their facts; `--round` picks the round, `--fact` reads only the page that carries one fact. With
  `--due` it reads only what is past its cadence (the schedule, C7), scores a finished round, then checks
  whether what it stored changes the user's call (mvp-alerts C7). `--report` shows the last run (C10).
  `--scores` reads once more each stored round's ratings page that lacks a match's score (mvp-scoreline C5).
- `alerts`: print the alerts sent and the calls kept; `--test` sends a sample notification.
- `calibrate`: print a finished round's report, scoring it if it hasn't been; `--again` scores it again.
- `recalibrate`: propose new starting values from the stored calibration sets, changing nothing
  (mvp-recalibrate C8).
- `rebuild`: write every silver table again from bronze, or one with `--table`; it reads no page
  (mvp-store C4).
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fantadamus.advice.advisor import DEFAULT_READING_LIST, load_reading_list
from fantadamus.advice.alerts import check_player
from fantadamus.advice.app import Config, build_app
from fantadamus.advice.calibrate import Calibrator
from fantadamus.cli.notify import alerts_enabled, notify
from fantadamus.core.clock import utc_now
from fantadamus.core.clubs import Clubs
from fantadamus.domains.calibration import render
from fantadamus.domains.facts import read_silver, rebuild
from fantadamus.domains.ratings.silver import MATCH_RATINGS
from fantadamus.domains.recalibration import propose, render_proposal, scoreline_rows, season_read
from fantadamus.domains.season.silver import SEASON_STATS, TEAM_SEASONS
from fantadamus.domains.tables import BY_TABLE, DOMAINS
from fantadamus.lake.calibration_store import CalibrationStore
from fantadamus.lake.files import LocalFiles
from fantadamus.lake.home import DEFAULT_HOME, HomeError, Stores, open_home
from fantadamus.mcp.http import http_app, serve_http, user_of
from fantadamus.mcp.keys import Keys, file_hashes
from fantadamus.mcp.server import (
    DEFAULT_SOURCES,
    build_advisor,
    build_server,
    load_allowed_hosts,
    load_instructions,
)
from fantadamus.web.cadence import collect_due
from fantadamus.web.collector import FACTS, Collector, CollectReport, PageReport, load_collector
from fantadamus.web.fetch import Fetcher

DEFAULT_CLUBS = Path("config/clubs.toml")
HOME_HELP = f"the folder with the lake and every private file (default: {DEFAULT_HOME})"


def _uvicorn_run(app: Any, *, host: str, port: int, log_level: str) -> None:
    """Serve `app` until stopped (`serve --http`)."""
    serve_http(app, host=host, port=port, log_level=log_level)


def _serve(args: argparse.Namespace) -> int:
    if not args.http:
        server = build_advisor(
            _stores(args),
            allowed_hosts=load_allowed_hosts(Path(args.sources)),
            clubs=_clubs(),
            reading=load_reading_list(),
            user=args.user,
            clock=utc_now,
            instructions=load_instructions(),
            collector=load_collector(),
        )
        server.run("stdio")
        return 0
    where = Path(args.keys)
    keys = Keys(load=file_hashes(LocalFiles(where.parent), where.name), clock=utc_now)
    server = build_server(
        _stores(args),
        allowed_hosts=load_allowed_hosts(Path(args.sources)),
        clubs=_clubs(),
        reading=load_reading_list(),
        user_of=user_of(keys),
        clock=utc_now,
        instructions=load_instructions(),
        collector=load_collector(),
    )
    _uvicorn_run(http_app(server, keys, public=False), host="127.0.0.1", port=args.port, log_level="warning")
    return 0


def _page_lines(page: PageReport) -> list[str]:
    line = f"{page.url}: {page.outcome}"
    if page.stored:
        line += " " + ", ".join(f"{table} {rows}" for table, rows in page.stored.items())
    if page.reason:
        line += f" ({page.reason})"
    if page.outcome == "failed":  # no answer from the site: not a refusal (mvp-fixes R1.5)
        line += ": tried again at the next run"
    lines = [line, *(f"  left out: {problem}" for problem in page.problems)]
    if page.for_claude:
        lines.append("  for Claude, through read_page: " + ", ".join(page.for_claude))
    return lines


def _run_lines(report: CollectReport) -> list[str]:
    return [line for page in report.pages for line in _page_lines(page)]


def _stores(args: argparse.Namespace) -> Stores:
    """Every store of the home the command was given: a folder, or one on S3 (mvp-app C2; mvp-online C3)."""
    try:
        return open_home(args.home, args.command)
    except HomeError as error:
        raise SystemExit(str(error)) from error


def _collector(args: argparse.Namespace, stores: Stores) -> Collector:
    hosts = load_allowed_hosts(Path(args.sources))
    return Collector(
        fetcher=lambda: Fetcher(allowed_hosts=hosts, clock=utc_now, robots_cache=stores.robots),
        lake=stores.lake,
        clubs=_clubs(),
        config=load_collector(Path(args.reading_list)),
        allowed_hosts=hosts,
        clock=utc_now,
    )


def _clubs() -> Clubs:
    return Clubs.from_toml(DEFAULT_CLUBS.read_text(encoding="utf-8"))


def _scores(args: argparse.Namespace) -> CalibrationStore:
    """The home's calibration folder."""
    return _stores(args).calibration


def _calibrator(args: argparse.Namespace) -> Calibrator:
    stores = _stores(args)
    return Calibrator(
        lake=stores.lake,
        log=stores.decisions,
        store=stores.calibration,
        clock=utc_now,
        collector=_collector(args, stores),
        collect_log=stores.collect_log,
    )


def _calibrate(args: argparse.Namespace) -> int:
    report = _calibrator(args).report(args.round, again=args.again)
    if report is None:
        print(f"Round {args.round} hasn't finished, or the lake doesn't know it.")
        return 1
    print(render(report))
    return 0


def _recalibrate(args: argparse.Namespace) -> int:
    """The proposal, from the stored sets, the latest table and the statistics read that goes with it. It
    reads no page and changes no constant: it keeps the proposal beside the sets."""
    stores = _stores(args)
    scores = _scores(args)
    asked = args.rounds or scores.set_rounds()
    sets = {round: kept.rows for round in asked if (kept := scores.calibration_set(round)) is not None}
    if not sets:
        print("No calibration set is stored: score a round first, with `fantadamus calibrate --round N`.")
        return 1
    now = utc_now()
    lake = stores.lake
    players, teams = season_read(
        read_silver(lake, SEASON_STATS, None, now), read_silver(lake, TEAM_SEASONS, None, now), as_of=now
    )
    calibrator = Calibrator(lake=lake, log=stores.decisions, store=scores, clock=utc_now)  # it reads no page
    proposal = propose(
        sets,
        players,
        teams,
        made_at=now,
        missing=[round for round in asked if round not in sets],
        scorelines=scoreline_rows(read_silver(lake, MATCH_RATINGS)),
        kickoff=[vote for round in sorted(sets) for vote in calibrator.kickoff_votes(round)],
    )
    scores.keep_proposal(proposal)
    print(render_proposal(proposal))
    return 0


def _counted(count: int, thing: str) -> str:
    return f"{count} {thing}" if count == 1 else f"{count} {thing}s"


def _rebuild(args: argparse.Namespace) -> int:
    """Each silver table, or the one asked for, written again from its bronze records (mvp-store C4). It
    builds no fetcher, so it can't read a page."""
    lake = _stores(args).lake
    clubs = _clubs()
    for domain in DOMAINS if args.table is None else [BY_TABLE[args.table]]:
        rows = rebuild(lake, domain, clubs)
        records = len(lake.bronze_files(domain.source))
        months = len(lake.months(domain.table))
        counts = [_counted(records, "bronze record"), _counted(rows, "row"), _counted(months, "month")]
        print(f"{domain.table.name}: " + ", ".join(counts))
    return 0


def _check(args: argparse.Namespace, report: CollectReport, stores: Stores) -> None:
    """After a scheduled run, whether what it stored changes the user's call; an error here is printed, and
    never fails the run (mvp-alerts C7)."""
    enabled, note = alerts_enabled()
    if note is not None:
        print(note)
    try:
        config = Config(
            load_allowed_hosts(Path(args.sources)),
            _clubs(),
            load_reading_list(Path(args.reading_list)),
            load_collector(Path(args.reading_list)),
        )
        # Offline, and without scoring a round first: the run before it just did (mvp-alerts C7).
        app = build_app(stores, config, utc_now, transport=None, calibrating=False)
        checked = check_player(
            app.advisor, stores.leagues, args.user, stores.alerts, report, notify, enabled=enabled
        )
    except Exception as error:  # the run's facts are stored whatever happens here
        print(f"Alerts: the check failed ({type(error).__name__}: {error})")
        return
    for key, message in checked.items():  # a league by its key, never its name, when there are several
        print(f"Alerts: {message}" if len(checked) == 1 else f"Alerts ({key}): {message}")


def _alert_log(args: argparse.Namespace) -> int:
    if args.test:
        reason = notify(
            "Fantadamus", "Alerts are on", "A change of your lineup's call will reach you like this."
        )
        print("Sent: look at the top right of your screen." if reason is None else f"Not shown: {reason}")
        return 0 if reason is None else 1
    lines = _stores(args).alerts.read()[-args.last :]
    if not lines:
        print("No alert yet, and no call kept to compare with.")
    for line in lines:
        when = f"{line.logged_at:%Y-%m-%d %H:%M} UTC, round {line.round}"
        if line.kind == "baseline":
            print(f"{when}: call kept to compare with ({line.reason})")
        else:
            shown = "shown" if line.delivered else f"not shown: {line.reason}"
            print(f"{when}: {line.subtitle}. {line.text} ({shown})")
    return 0


def _collect(args: argparse.Namespace) -> int:
    stores = _stores(args)
    log = stores.collect_log
    if args.report:
        last = log.last()
        if last is None:
            print("No collection has run yet.")
            return 0
        which = f"round {last.round}" if last.round is not None else "the current round"
        print(f"Last run: {last.started_at:%Y-%m-%d %H:%M} UTC, {which}")
        print("\n".join(_run_lines(last)))
        print("Last worked:")
        for url, when in sorted(log.last_worked().items()):
            print(f"  {url}: {when:%Y-%m-%d %H:%M} UTC")
        return 0
    collector = _collector(args, stores)
    if args.scores:
        reports = collector.collect_scores()
        for report in reports:
            log.append(report)
            print(f"Round {report.round}:")
            print("\n".join(_run_lines(report)))
        if not reports:
            print("Every stored round has its scores.")
        return 0
    if args.due:
        due = collect_due(collector, log)
        calibrator = _calibrator(args)
        scored = calibrator.if_due(calibrator.clock())
        if scored is not None:
            print(f"Round {scored.round} scored.")
        if due is None:
            print("Nothing due.")
            return 0
        report = due
        print("Due: " + ", ".join(report.due))
    else:
        report = collector.collect(args.round, [args.fact] if args.fact else None)
        log.append(report)
    print("\n".join(_run_lines(report)))
    if args.due:
        _check(args, report, stores)
    return 0 if all(page.outcome in {"stored", "unchanged", "switched off"} for page in report.pages) else 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fantadamus", description="Fantadamus, a Fantacalcio advisor.")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="run the MCP server on stdio")
    serve.add_argument("--sources", default=str(DEFAULT_SOURCES), help="allowlist (TOML)")
    serve.add_argument("--home", default=str(DEFAULT_HOME), help=HOME_HELP)
    serve.add_argument(
        "--user", default="owner", help="pseudonymous user ID: whose league rules, who submitted"
    )
    serve.add_argument(
        "--http",
        action="store_true",
        help="serve over HTTP on 127.0.0.1, behind the players' keys (mvp-online)",
    )
    serve.add_argument("--port", type=int, default=8787, help="the HTTP port (with --http)")
    serve.add_argument(
        "--keys", default="data/private/keys.json", help="the players' key hashes (with --http)"
    )
    serve.set_defaults(handler=_serve)

    collect = commands.add_parser(
        "collect", help="read the round and statistics pages now and store their facts"
    )
    which = collect.add_mutually_exclusive_group()
    which.add_argument("--round", type=int, help="the round to read (default: the next round)")
    which.add_argument("--due", action="store_true", help="read only if a fact is past its cadence (launchd)")
    which.add_argument("--fact", choices=FACTS, help="read only the page that carries this fact")
    which.add_argument(
        "--scores",
        action="store_true",
        help="read once more each stored round's ratings page that lacks a match's score (mvp-scoreline)",
    )
    collect.add_argument("--report", action="store_true", help="show the last run instead of collecting")
    collect.add_argument("--home", default=str(DEFAULT_HOME), help=HOME_HELP)
    collect.add_argument("--sources", default=str(DEFAULT_SOURCES), help="allowlist (TOML)")
    collect.add_argument("--reading-list", default=str(DEFAULT_READING_LIST), help="reading list (TOML)")
    collect.add_argument(
        "--user", default="owner", help="pseudonymous user ID: whose squad an alert is about"
    )
    collect.set_defaults(handler=_collect)

    alerts = commands.add_parser("alerts", help="print the alerts sent and the calls kept to compare with")
    alerts.add_argument("--test", action="store_true", help="send a sample notification")
    alerts.add_argument("--last", type=int, default=10, help="how many lines to print (default 10)")
    alerts.add_argument("--home", default=str(DEFAULT_HOME), help=HOME_HELP)
    alerts.set_defaults(handler=_alert_log)

    calibrate = commands.add_parser("calibrate", help="print a finished round's report on the forecasts")
    calibrate.add_argument("--round", type=int, required=True, help="the round")
    calibrate.add_argument("--again", action="store_true", help="score it again, reading the page again")
    calibrate.add_argument("--home", default=str(DEFAULT_HOME), help=HOME_HELP)
    calibrate.add_argument("--sources", default=str(DEFAULT_SOURCES), help="allowlist (TOML)")
    calibrate.add_argument("--reading-list", default=str(DEFAULT_READING_LIST), help="reading list (TOML)")
    calibrate.set_defaults(handler=_calibrate)

    recalibrate = commands.add_parser(
        "recalibrate", help="propose new starting values from the scored rounds, changing nothing"
    )
    recalibrate.add_argument("--rounds", type=int, nargs="+", help="the rounds (default: every one stored)")
    recalibrate.add_argument("--home", default=str(DEFAULT_HOME), help=HOME_HELP)
    recalibrate.set_defaults(handler=_recalibrate)

    again = commands.add_parser("rebuild", help="write the silver tables again from bronze, reading no page")
    again.add_argument("--table", choices=sorted(BY_TABLE), help="only this table (default: every one)")
    again.add_argument("--home", default=str(DEFAULT_HOME), help=HOME_HELP)
    again.set_defaults(handler=_rebuild)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    code: int = args.handler(args)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
