"""Recalibrating the starting values from scored rounds (mvp-recalibrate design C2, C4, C5; method §A8).

Pure: a fit works on the pairs a calibration set holds and proposes values. `engine/constants.py` changes only
when the owner approves them."""

from __future__ import annotations

import bisect
import math
import statistics
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from fantadamus.contracts.types import Role
from fantadamus.engine.constants import CAMEO_RATED, GOAL_VOTE_LIFT, START_MAP_WEIGHT

StartMap = tuple[tuple[float, float], ...]
"""The knots of a map from the outlets' consensus to the chance of starting, from (0, 0) to (1, 1)."""
IDENTITY: StartMap = ((0.0, 0.0), (1.0, 1.0))
_BUCKETS = 10
"""The calibration report's."""
_Z = statistics.NormalDist().inv_cdf(0.95)
"""A 90% interval's."""


def mapped(chance: float, knots: StartMap) -> float:
    """The chance through the map, on the straight line between the knots either side."""
    raws = [raw for raw, _ in knots]
    at = bisect.bisect_right(raws, chance)
    if at == len(knots):
        return knots[-1][1]
    (low, below), (high, above) = knots[at - 1], knots[at]
    return below + (chance - low) / (high - low) * (above - below)


def fit_start_map(pairs: Sequence[tuple[float, bool]], *, weight: float = START_MAP_WEIGHT) -> StartMap:
    """A map from (consensus, started) pairs (C2). Each bucket's rate is shrunk toward its mean consensus with
    the weight of `weight` players, then buckets that go down are pooled with the ones before them, each
    weighing its players plus `weight`. The knots are each bucket's mean consensus and fitted rate, between
    (0, 0) and (1, 1)."""
    groups: dict[int, list[tuple[float, bool]]] = {}
    for pair in pairs:
        groups.setdefault(min(int(pair[0] * _BUCKETS), _BUCKETS - 1), []).append(pair)
    blocks: list[tuple[float, float, list[float]]] = []
    """Pooled buckets: their weight, their fitted rate, and each one's mean consensus."""
    for _, group in sorted(groups.items()):
        raw = math.fsum(chance for chance, _ in group) / len(group)
        started = sum(happened for _, happened in group)
        block = (len(group) + weight, (started + weight * raw) / (len(group) + weight), [raw])
        while blocks and blocks[-1][1] > block[1]:
            before = blocks.pop()
            total = before[0] + block[0]
            block = (total, (before[0] * before[1] + block[0] * block[1]) / total, [*before[2], *block[2]])
        blocks.append(block)
    inside = [(raw, rate) for _, rate, raws in blocks for raw in raws if 0.0 < raw < 1.0]
    return (IDENTITY[0], *inside, IDENTITY[-1])


class Rate(BaseModel):
    """A value counted from the evidence, with its sample and a 90% interval (C4, C5)."""

    name: str
    """The constant's, as `engine/constants.py` writes it."""
    value: float
    count: int
    """What it's counted over: players, games or matches."""
    events: int
    """How many of them it counts happening."""
    low: float
    high: float


def counted(name: str, events: int, count: int) -> Rate:
    """How often, of `count`, with the Wilson score interval. More events than chances count as all."""
    share = min(events / count, 1.0)
    spread = _Z * _Z / count
    middle = (share + spread / 2) / (1 + spread)
    half = _Z * math.sqrt(share * (1 - share) / count + spread / (4 * count)) / (1 + spread)
    low, high = min(max(middle - half, 0.0), share), max(min(middle + half, 1.0), share)
    return Rate(name=name, value=share, count=count, events=events, low=low, high=high)


def cameo_share(rated: Sequence[bool]) -> Rate | None:
    """`CAMEO_SHARE` (C4): how often a defender or midfielder who didn't start, and could have come on, got a
    rating. The statistics page counts rated games only, so a cameo without one can't be seen."""
    return counted("CAMEO_SHARE", sum(rated), len(rated)) if rated else None


def cameo_share_priced(forwards: Sequence[tuple[float, bool]]) -> Rate | None:
    """`CAMEO_SHARE_PRICED` (mvp-cameos C3), from the players with a priced cameo who didn't start and could
    have come on: each one's chance of scoring once on, and whether he got a rating. Once on, his cameo is
    rated if he scores or, if not, `CAMEO_RATED` of the time, the method's 60%: so the share is how often they
    got a rating over how often one who comes on does, and its interval is scaled the same way. None when
    that's above 1: more of them got a rating than any share allows."""
    if not forwards:
        return None
    scoring = math.fsum(chance for chance, _ in forwards) / len(forwards)
    once_on = scoring + (1 - scoring) * CAMEO_RATED
    seen = counted("CAMEO_SHARE_PRICED", sum(rated for _, rated in forwards), len(forwards))
    if seen.value > once_on:
        return None
    return seen.model_copy(
        update={
            "value": seen.value / once_on,
            "low": seen.low / once_on,
            "high": min(seen.high / once_on, 1.0),
        }
    )


class ScoreRow(BaseModel):
    """A starter's league rating in one match, with his side's goals each way and his own goals (mvp-scoreline
    C6)."""

    model_config = ConfigDict(frozen=True)

    round: int
    role: Role
    player: str
    """His club and the name the page gives him: who he is from one round to the next."""
    rating: float
    conceded: int
    scored: int
    goals: int = 0


class Slope(BaseModel):
    """A value per goal, with the starts and players it was fitted on and its 90% interval (mvp-scoreline
    C6)."""

    name: str
    value: float
    count: int
    """Starts of players with two or more: one start alone says nothing within a player."""
    players: int
    low: float
    high: float


class ScorelineFit(BaseModel):
    """Each role's values per goal, and each that couldn't be fitted, with why (mvp-scoreline C6)."""

    slopes: list[Slope]
    missing: list[str]

    def value(self, name: str, default: float) -> float:
        return next((slope.value for slope in self.slopes if slope.name == name), default)


SCORELINE_NAMES: dict[Role, tuple[str, ...]] = {
    "D": ("CONCEDED_VOTE_D", "SCORED_VOTE_D"),
    "C": ("CONCEDED_VOTE_C", "SCORED_VOTE_C"),
    "A": ("CONCEDED_VOTE_A", "SCORED_VOTE_A"),
    "P": ("KEEPER_BETA",),
}
"""Each role's values per goal: a goal conceded, then a goal scored; a keeper's vote takes only the first."""


def adjusted(row: ScoreRow) -> float:
    """His rating less what his own goals lift it by, which the model prices apart: a keeper scores none."""
    return row.rating - (GOAL_VOTE_LIFT * row.goals if row.role != "P" else 0.0)


def counts(row: ScoreRow) -> list[float]:
    """What his rating is fitted on: his side's goals conceded, and for an outfield player its goals
    scored."""
    return [float(row.conceded)] if row.role == "P" else [float(row.conceded), float(row.scored)]


def _within(rows: Sequence[ScoreRow]) -> tuple[list[list[float]], list[float], int]:
    """Each start's counts and adjusted rating less his own means, for the players with two starts or more."""
    by_player: dict[str, list[ScoreRow]] = {}
    for row in rows:
        by_player.setdefault(row.player, []).append(row)
    xs: list[list[float]] = []
    ys: list[float] = []
    players = 0
    for games in by_player.values():
        if len(games) < 2:
            continue
        players += 1
        values = [counts(game) for game in games]
        ratings = [adjusted(game) for game in games]
        means = [math.fsum(value[i] for value in values) / len(values) for i in range(len(values[0]))]
        mean = math.fsum(ratings) / len(ratings)
        xs += [[value[i] - means[i] for i in range(len(means))] for value in values]
        ys += [rating - mean for rating in ratings]
    return xs, ys, players


def _solve(xs: list[list[float]], ys: list[float], players: int) -> tuple[list[float], list[float]] | None:
    """Least squares of the ratings on the counts, the players' own means already out: each coefficient with
    its standard error; None when the counts don't move within players or there are too few starts."""
    k = len(xs[0]) if xs else 0
    free = len(ys) - players - k
    if not k or free <= 0:
        return None
    a = [[math.fsum(x[i] * x[j] for x in xs) for j in range(k)] for i in range(k)]
    b = [math.fsum(x[i] * y for x, y in zip(xs, ys, strict=True)) for i in range(k)]
    scale = max(a[i][i] for i in range(k))
    if k == 1:
        if a[0][0] <= 1e-12 * max(scale, 1.0):
            return None
        inverse = [[1.0 / a[0][0]]]
    else:
        det = a[0][0] * a[1][1] - a[0][1] * a[1][0]
        if abs(det) <= 1e-12 * max(scale * scale, 1.0):
            return None
        inverse = [[a[1][1] / det, -a[0][1] / det], [-a[1][0] / det, a[0][0] / det]]
    beta = [math.fsum(inverse[i][j] * b[j] for j in range(k)) for i in range(k)]
    residual = math.fsum(
        (y - math.fsum(coefficient * x_i for coefficient, x_i in zip(beta, x, strict=True))) ** 2
        for x, y in zip(xs, ys, strict=True)
    )
    return beta, [math.sqrt(max(residual / free * inverse[i][i], 0.0)) for i in range(k)]


def scoreline_fit(rows: Sequence[ScoreRow]) -> ScorelineFit:
    """Each role's values per goal from its starters' league ratings against their match's score, within
    each player's own matches so that a club's strength isn't taken for the score's effect (mvp-scoreline C6).
    The value per goal conceded is what each one takes from the rating; per goal scored, what each adds beyond
    his own goals' lift. Each comes with its 90% interval; a role that can't be fitted says why."""
    slopes, missing = [], []
    for role, names in SCORELINE_NAMES.items():
        xs, ys, players = _within([row for row in rows if row.role == role])
        solved = _solve(xs, ys, players) if players >= 2 else None
        if solved is None:
            why = (
                "fewer than two players with two starts each"
                if players < 2
                else "their side's goals don't move enough within their own matches to fit them"
            )
            missing.append(f"{', '.join(names)}: {why}")
            continue
        coefficients, errors = solved
        for index, name in enumerate(names):
            value = -coefficients[index] if index == 0 else coefficients[index]
            spread = _Z * errors[index]
            slopes.append(
                Slope(
                    name=name,
                    value=value,
                    count=len(ys),
                    players=players,
                    low=value - spread,
                    high=value + spread,
                )
            )
    return ScorelineFit(slopes=slopes, missing=missing)
