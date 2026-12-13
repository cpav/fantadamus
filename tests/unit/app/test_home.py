"""mvp-app R2.1 (design C2): each store sits where it always has under the home, so an existing home's files
are found."""

from __future__ import annotations

from pathlib import Path

from fantadamus.lake.files import LocalFiles
from fantadamus.lake.home import Stores


def test_each_store_keeps_its_folder() -> None:
    home = Path("some/home")
    stores = Stores.at(home)
    folders = {
        "lake": stores.lake.root,
        "rules": stores.rules.root,
        "squads": stores.squads.root,
        "fielded": stores.fielded.root,
        "decisions": stores.decisions.root,
        "collect_log": stores.collect_log.root,
        "reviews": stores.reviews.root,
        "alerts": stores.alerts.root,
        "calibration": stores.calibration.root,
    }
    assert {name: folder.relative_to(home).as_posix() for name, folder in folders.items()} == {
        "lake": "lake",
        "rules": "league",
        "squads": "league",
        "fielded": "league",
        "decisions": "decisions",
        "collect_log": "collect",
        "reviews": "reviews",
        "alerts": "alerts",
        "calibration": "calibration",
    }
    assert isinstance(stores.robots, LocalFiles)
    assert stores.robots.root == home / "collect" / "robots"
