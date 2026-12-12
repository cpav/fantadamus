"""The property layer is pure (mvp-gate R3.4, design C3): a property test that writes, makes a folder or
starts a process, or asks for a temporary folder, fails unless it is marked `disk_bound`."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from tests import disk_guard

disk_guard.install()


@pytest.fixture(autouse=True)
def _pure(request: pytest.FixtureRequest) -> Iterator[None]:
    with disk_guard.pure(request.node):
        yield
