"""Hypothesis profiles (R7.3, R7.5; mvp-gate R3).

`ci` is used by `make check`, locally and in CI: a pure property test runs `hypothesis_ci_examples` examples
and a disk-bound one, marked `disk_bound`, `hypothesis_disk_examples`; both counts are gate thresholds in
config/thresholds.toml, so the ratchet protects them. `thorough` runs every property test with
`hypothesis_ci_examples` (`make check-thorough`, weekly and at phase gates). `dev` is fast and used by `make
test-fast`. All print the `@reproduce_failure` blob when a property fails."""

from __future__ import annotations

import os
from collections.abc import Callable

import pytest
from hypothesis import settings
from scripts.checks import thresholds

DEV_EXAMPLES = 50
PROFILES = ("ci", "thorough", "dev")
DISK_PROFILE = "ci-disk"
"""The `ci` profile with the disk-bound count, for a disk-bound test that builds its `@given` while it runs.
"""

_loaded = ["dev"]


def _threshold(name: str) -> int:
    value = thresholds.load_current()[name]["value"]
    if not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {value!r}")
    return value


def examples(*, disk: bool, profile: str | None = None) -> int:
    """How many examples a property test runs under `profile`, the loaded one by default."""
    profile = profile or _loaded[0]
    if profile == "dev":
        return DEV_EXAMPLES
    if profile == "ci" and disk:
        return _threshold("hypothesis_disk_examples")
    return _threshold("hypothesis_ci_examples")


def register() -> None:
    # No per-example deadline in any profile: with tests running in parallel, wall-clock deadlines fail at
    # random. Slow tests are caught by the per-test timeout instead (pyproject.toml).
    for name in PROFILES:
        settings.register_profile(
            name, max_examples=examples(disk=False, profile=name), deadline=None, print_blob=True
        )
    settings.register_profile(
        DISK_PROFILE, max_examples=examples(disk=True, profile="ci"), deadline=None, print_blob=True
    )


def load(name: str | None = None) -> None:
    """Register the profiles and load `name`, else $HYPOTHESIS_PROFILE, else `dev`."""
    register()
    _loaded[0] = name or os.environ.get("HYPOTHESIS_PROFILE", "dev")
    settings.load_profile(_loaded[0])


def loaded() -> str:
    return _loaded[0]


def disk_bound[T: Callable[..., object]](test: T) -> T:
    """A property test that reaches the disk, the lake or the tools (mvp-gate R3): marked `disk`, so that
    `make test-fast` leaves it out and the property layer's guard lets it write. A Hypothesis test gets the
    disk-bound count here; one that builds its `@given` while it runs gets it from the root conftest's
    `_disk_examples`. Put it above `@given`, and give the test no `@settings` of its own."""
    if hasattr(test, "hypothesis"):
        test = settings(max_examples=examples(disk=True))(test)
    marked: T = pytest.mark.disk(test)
    return marked
