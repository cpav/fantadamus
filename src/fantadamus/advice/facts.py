"""What several answers say the same way: what the collector tried, and the likeliest scorers (mvp-app R7.1,
R7.2)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import TYPE_CHECKING

from fantadamus.engine.constants import SCORERS

if TYPE_CHECKING:  # the advisor imports this module
    from fantadamus.advice.advisor import RefreshItem


def noted(items: Sequence[RefreshItem], tried: Mapping[str, str]) -> list[RefreshItem]:
    """Each refresh item with what Fantadamus's collector tried for its fact, where it tried (mvp-collect
    R8.1)."""
    return [
        item.model_copy(update={"collector": tried[item.fact]}) if item.fact in tried else item
        for item in items
    ]


def likeliest[S](scorers: Iterable[S], chance: Callable[[S], float], name: Callable[[S], str]) -> list[S]:
    """The likeliest scorers, by the chance given, the first `SCORERS` of them, a tie by name (mvp-app R7.2):
    a card ranks by the chance of scoring in the match, a lineup by the chance if he starts."""
    return sorted(scorers, key=lambda scorer: (-chance(scorer), name(scorer)))[:SCORERS]
