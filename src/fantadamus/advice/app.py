"""The application, built once: its stores, its configuration, a clock, and what reads the web for it (mvp-app
design C4).

`build_app` is the one wiring. `serve`, the command line and every test harness build their application with
it, and the MCP tools are registered on it with `fantadamus.mcp.tools.register_tools`. A use case asks
`App.advisor` for one user's view of it on each call, so that one process can serve several users."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from fantadamus.advice.advisor import Advisor, ReadingItem
from fantadamus.advice.calibrate import Calibrator
from fantadamus.advice.pages import PageReader
from fantadamus.advice.submissions import HandOverTo
from fantadamus.core.clock import Clock
from fantadamus.core.clubs import Clubs
from fantadamus.engine.constants import SIMULATIONS
from fantadamus.lake.collect_log import CollectLog
from fantadamus.lake.home import Stores
from fantadamus.web.collector import Collector, CollectorConfig, Collects
from fantadamus.web.fetch import Fetcher, Transport, http_transport

UserOf = Callable[[Any], str]
"""Who is asking, from a request's context: a tool calls it on each request (mvp-app design C4)."""
COLLECT_BUDGET = 60.0
"""Seconds a collection may take when a question needs it (mvp-collect R1.3)."""
READ_PAGE_BLOCK = 3600.0
"""Seconds `read_page` leaves a host alone after it blocks (mvp-collect R2.3)."""


@dataclass(frozen=True)
class Config:
    """What an installation reads from its configuration."""

    allowed_hosts: tuple[str, ...]
    clubs: Clubs
    reading: dict[str, ReadingItem]
    collector: CollectorConfig
    rounds: int = SIMULATIONS
    """How many rounds the simulation draws; tests draw fewer."""


class _Built:
    """Build it from the stores and the configuration, as `serve` does."""


BUILT: Final = _Built()


@dataclass(frozen=True)
class App:
    stores: Stores
    config: Config
    clock: Clock
    collector: Collects | None
    """Reads the approved pages when an answer needs them; None offline."""
    collect_log: CollectLog | None
    calibrator: Calibrator
    pages: PageReader | None
    """What `read_page` reads with; None offline."""
    calibrating: bool = True
    """Whether an answer first scores a finished round that's due (mvp-recalibrate)."""
    hand_over: HandOverTo | None = None
    """Who stores a submission instead of this application's own lake: online, the collector
    (mvp-submissions)."""

    def advisor(self, user: str) -> Advisor:
        """One user's view of the application: their rules, squads, fielded lineups and decisions."""
        before: Callable[[dt.datetime], object] | None = self.calibrator.if_due if self.calibrating else None
        return Advisor(
            lake=self.stores.lake,
            rules=self.stores.rules,
            log=self.stores.decisions,
            clubs=self.config.clubs,
            reading=self.config.reading,
            user=user,
            clock=self.clock,
            collector=self.collector,
            collect_log=self.collect_log,
            squads=self.stores.squads,
            scores=self.stores.calibration,
            before_answering=before,
        )


def build_app(
    stores: Stores,
    config: Config,
    clock: Clock,
    *,
    transport: Transport | None = http_transport,
    collector: Collects | _Built | None = BUILT,
    collect_log: CollectLog | _Built | None = BUILT,
    pages: PageReader | _Built | None = BUILT,
    calibrating: bool = True,
    hand_over: HandOverTo | None = None,
) -> App:
    """The application on one home. Offline (`transport=None`) it reads no page; a test harness may give its
    own collector, collection log or page reader in place of those `serve` builds."""
    hosts = config.allowed_hosts
    if isinstance(collector, _Built):

        def run_fetcher(given: Transport = transport or http_transport) -> Fetcher:
            # A new one per run: a host that blocks is stopped for that run only.
            return Fetcher(
                allowed_hosts=hosts,
                clock=clock,
                transport=given,
                robots_cache=stores.robots,
                budget=COLLECT_BUDGET,
            )

        collector = (
            None
            if transport is None
            else Collector(
                fetcher=run_fetcher,
                lake=stores.lake,
                clubs=config.clubs,
                config=config.collector,
                allowed_hosts=hosts,
                clock=clock,
            )
        )
    if isinstance(collect_log, _Built):
        collect_log = stores.collect_log
    if isinstance(pages, _Built):
        pages = (
            None
            if transport is None
            else PageReader(
                config.reading,
                Fetcher(
                    allowed_hosts=hosts,
                    clock=clock,
                    transport=transport,
                    robots_cache=stores.robots,
                    block_for=READ_PAGE_BLOCK,
                ),
            )
        )
    calibrator = Calibrator(
        lake=stores.lake,
        log=stores.decisions,
        store=stores.calibration,
        clock=clock,
        collector=collector if isinstance(collector, Collector) else None,  # scoring reads pages itself
        collect_log=collect_log,
    )
    return App(stores, config, clock, collector, collect_log, calibrator, pages, calibrating, hand_over)
