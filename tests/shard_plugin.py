"""Half the suite, and the halves' times (mvp-split-ci design C1 and C2), as a pytest plugin.

`--shard i/n` keeps the tests of half `i` and deselects the rest, so that each CI job runs its share; without
it, the run is unchanged. `--record-shard-times PATH` times each test file and writes the list `make
shard-times` commits. The split itself is `scripts/checks/shards.py`. Loaded by the root conftest."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import pytest
from scripts.checks import shards

_SHARD = pytest.StashKey[tuple[int, int]]()
_BUDGET = "shard_budget"
"""The property a budget test's report carries while times are recorded, so the list can name its file."""


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("shards", "the suite in halves (mvp-split-ci)")
    group.addoption(
        "--shard", metavar="I/N", help="run part I of N of the test files, shared out by their times"
    )
    group.addoption(
        "--shard-times",
        metavar="PATH",
        default=str(shards.TIMES),
        help="the times the parts are shared out by",
    )
    group.addoption(
        "--record-shard-times", metavar="PATH", help="time each test file and write the list to PATH"
    )


def uses_timings(item: pytest.Item) -> bool:
    """A budget test: one that reads the timing process's result (mvp-store C7)."""
    return isinstance(item, pytest.Function) and "timings" in item.fixturenames


def _file(nodeid: str) -> str:
    return nodeid.split("::")[0]


def pytest_configure(config: pytest.Config) -> None:
    value = config.getoption("shard")
    if value is not None:
        try:
            config.stash[_SHARD] = shards.parse_shard(value)
        except ValueError as error:
            raise pytest.UsageError(f"--shard {value}: {error}") from None
    record = config.getoption("record_shard_times")
    if record is not None and not hasattr(config, "workerinput"):  # the controller, or a run without workers
        config.pluginmanager.register(_Recorder(Path(record)), "shard-times-recorder")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("record_shard_times") is not None:
        for item in items:
            if uses_timings(item):
                item.user_properties.append((_BUDGET, True))
    if _SHARD not in config.stash:
        return
    index, count = config.stash[_SHARD]
    files = list(dict.fromkeys(_file(item.nodeid) for item in items))
    budget = {_file(item.nodeid) for item in items if uses_timings(item)}
    times = shards.load(Path(config.getoption("shard_times")))
    chosen = shards.assign(shards.unit_seconds(files, budget, times.seconds), count)[index - 1]
    keep: list[pytest.Item] = []
    drop: list[pytest.Item] = []
    for item in items:
        unit = shards.BUDGET if _file(item.nodeid) in budget else _file(item.nodeid)
        (keep if unit in chosen else drop).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep


class _Recorder:
    """Sums each file's setup, call and teardown as the workers report them; writes the list at the end."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.seconds: dict[str, float] = defaultdict(float)
        self.budget: set[str] = set()

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        self.seconds[_file(report.nodeid)] += report.duration
        if any(prop[0] == _BUDGET for prop in report.user_properties):
            self.budget.add(_file(report.nodeid))

    def pytest_sessionfinish(self, session: pytest.Session) -> None:
        shards.dump(shards.Times(dict(self.seconds), frozenset(self.budget)), self.path)
