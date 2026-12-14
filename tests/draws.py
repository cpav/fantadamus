"""`draw_rounds`, which only tests used until mvp-app moved it here (R7.1): each round's scores by player ID
and each match's goals, from the engine's `draw_marked` without marks."""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from fantadamus.engine.simulate import SimPlayer, draw_marked


def draw_rounds(
    players: Sequence[SimPlayer], matches: Sequence[tuple[float, float]], *, rounds: int, seed: int
) -> Iterator[tuple[dict[int, float | None], list[tuple[int, int]]]]:
    for scores, goals, _ in draw_marked(players, matches, rounds=rounds, seed=seed, marking=False):
        yield scores, goals
