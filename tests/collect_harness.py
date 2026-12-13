"""Shared by the `mvp-collect` tests: a fake web for unit tests, a real local site for acceptance tests, and
the submit tools with `read_page` on an in-process client."""

from __future__ import annotations

import datetime as dt
import itertools
import threading
import time
from collections.abc import AsyncIterator, Iterator, Mapping, Sequence
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from mcp import Client

from fantadamus.advice.advisor import ReadingItem
from fantadamus.advice.pages import PageReader
from fantadamus.core.clock import Clock, fixed_clock
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.mcp.server import AdvisorServer
from fantadamus.mcp.tools import pages, submit
from fantadamus.web.collector import Collector, CollectorConfig
from fantadamus.web.fetch import Fetcher, Response, Transport, http_transport
from tests.xy_harness import CLUBS, NOW

HTML = {"Content-Type": "text/html; charset=utf-8"}
ROUND_ROUTE = "/probabili-formazioni/ultima-giornata"
STATS_ROUTE = "/statistiche-serie-a"
TAKERS_ROUTE = "/rigoristi-serie-a"
TABLE_ROUTE = "/serie-a/classifica"
INJURIES_ROUTE = "/infortunati-serie-a"
SUSPENSIONS_ROUTE = "/squalificati-e-diffidati-campionato-serie-a"
RATINGS_ROUTE = "/voti/{round}-giornata"


@dataclass
class FakeTime:
    """A monotonic clock and a sleep that advances it, so rate limits cost no real time."""

    now: float = 1000.0
    slept: list[float] = field(default_factory=list)

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@dataclass
class FakeWeb:
    """A transport answering from `routes` (a Response, or an exception to raise), recording each call."""

    routes: Mapping[str, Response | Exception]
    time: FakeTime | None = None
    calls: list[tuple[str, dict[str, str], float]] = field(default_factory=list)

    def __call__(self, url: str, headers: Mapping[str, str], timeout: float) -> Response:
        self.calls.append((url, dict(headers), self.time.now if self.time else 0.0))
        answer = self.routes.get(url, Response(404, {}, b""))
        if isinstance(answer, Exception):
            raise answer
        return answer


@dataclass
class LocalSite:
    """A real HTTP server on 127.0.0.1: `routes` maps a path to (status, headers, body)."""

    routes: Mapping[str, tuple[int, dict[str, str], bytes]]
    requests: list[tuple[str, float]] = field(default_factory=list)
    base_url: str = ""


@contextmanager
def local_site(routes: Mapping[str, tuple[int, dict[str, str], bytes]]) -> Iterator[LocalSite]:
    site = LocalSite(routes)

    def get(handler: BaseHTTPRequestHandler) -> None:
        site.requests.append((handler.path, time.monotonic()))
        status, headers, body = site.routes.get(handler.path, (404, {}, b""))
        handler.send_response(status)
        for name, value in headers.items():
            handler.send_header(name, value)
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)

    def quiet(handler: BaseHTTPRequestHandler, *args: object) -> None:
        pass

    # http.server calls a method named do_GET; building the class this way keeps that name a plain string.
    handler = type("Handler", (BaseHTTPRequestHandler,), {"do_GET": get, "log_message": quiet})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    site.base_url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield site
    finally:
        server.shutdown()
        server.server_close()


@asynccontextmanager
async def page_tools(
    store: LakeStore, reading: dict[str, ReadingItem], fetcher: Fetcher, hosts: Sequence[str]
) -> AsyncIterator[Client]:
    """`read_page` over `reading` and `fetcher`, and the submit tools accepting `hosts`, as user `user-1`."""
    server = AdvisorServer(name="fantadamus-test")
    submit.register(
        server, store, allowed_hosts=hosts, clock=fixed_clock(NOW), submitted_by="user-1", clubs=CLUBS
    )
    pages.register(server, PageReader(reading, fetcher))
    async with Client(server) as client:
        yield client


def ticking(start: dt.datetime = NOW, step: dt.timedelta = dt.timedelta(minutes=1)) -> Clock:
    """A clock that moves on by `step` each time it is read."""
    times = itertools.count()
    return lambda: start + next(times) * step


def round_collector(
    store: LakeStore,
    base_url: str,
    robots: Path,
    *,
    transport: Transport = http_transport,
    hosts: Sequence[str] = ("127.0.0.1",),
    enabled: bool = True,
    clock: Clock | None = None,
    statistics: bool = False,
    statistics_enabled: bool = True,
    takers: bool = False,
    takers_enabled: bool = True,
    table: bool = False,
    table_enabled: bool = True,
    other_competitions: Sequence[str] = (),
    other_competitions_enabled: bool = True,
    unavailable: bool = False,
    injuries_enabled: bool = True,
    suspensions_enabled: bool = True,
    ratings: bool = False,
    ratings_enabled: bool = True,
) -> Collector:
    """The collector over `store`, reading the round page at `base_url` + `ROUND_ROUTE` (or round n's page),
    with `statistics` the statistics page at `base_url` + `STATS_ROUTE`, with `takers` the penalty takers at
    `base_url` + `TAKERS_ROUTE`, with `table` the table at `base_url` + `TABLE_ROUTE`, and the other
    competitions' pages at `other_competitions`, with `unavailable` the injured and suspended pages at
    `base_url` + `INJURIES_ROUTE` and `SUSPENSIONS_ROUTE`, with `ratings` the round ratings page at `base_url`
    + `RATINGS_ROUTE`, with a fake monotonic clock so the rate limit costs no time."""
    clock = clock or ticking()
    time = FakeTime()

    def fetcher() -> Fetcher:
        return Fetcher(
            allowed_hosts=hosts,
            clock=clock,
            monotonic=time.monotonic,
            sleep=time.sleep,
            transport=transport,
            robots_cache=robots,
        )

    config = CollectorConfig(
        enabled=enabled,
        current_round=base_url + ROUND_ROUTE,
        round=base_url + "/probabili-formazioni/{round}-giornata",
        statistics=base_url + STATS_ROUTE if statistics else None,
        statistics_enabled=statistics_enabled,
        takers=base_url + TAKERS_ROUTE if takers else None,
        takers_enabled=takers_enabled,
        table=base_url + TABLE_ROUTE if table else None,
        table_enabled=table_enabled,
        other_competitions=list(other_competitions),
        other_competitions_enabled=other_competitions_enabled,
        injuries=base_url + INJURIES_ROUTE if unavailable else None,
        injuries_enabled=injuries_enabled,
        suspensions=base_url + SUSPENSIONS_ROUTE if unavailable else None,
        suspensions_enabled=suspensions_enabled,
        ratings=base_url + RATINGS_ROUTE if ratings else None,
        ratings_enabled=ratings_enabled,
    )
    return Collector(
        fetcher=fetcher, lake=store, clubs=CLUBS, config=config, allowed_hosts=tuple(hosts), clock=clock
    )
