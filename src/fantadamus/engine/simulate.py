"""Simulating a round under the league's real rules (mvp-lineup design C7; R4; method §A2, §A7).

Pure, seeded and standard library only. Each round is drawn once for the whole squad and scored for every
arrangement, so comparisons between formations share their luck. A match's goals are drawn once, which is what
links a striker's goal to the keeper who concedes it. The simulation adds spread, not value: a player's mean
over many rounds is what his model says (P4)."""

from __future__ import annotations

import bisect
import math
import random
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from fantadamus.contracts.types import Role
from fantadamus.contracts.xy.league import FormulaRule, LineupRules, formation_lines
from fantadamus.engine.constants import (
    CAMEO_FLAT,
    CAMEO_GOAL_VOTE,
    CAMEO_RATED,
    CAMEO_RATING,
    CAPTAIN_CANDIDATES,
    GOAL_VOTE_LIFT,
    KEEPER_BETA,
    KEEPER_VOTE_NOISE,
    MINUTES_CAMEO,
    SIMULATION_SEED,
    SIMULATIONS,
    THRESHOLDS_SHOWN,
    VOTE_NOISE,
)
from fantadamus.engine.formula import Mark, choose_captain, formula_points
from fantadamus.engine.keepers import KeeperInputs, KeeperValue
from fantadamus.engine.lineup import Arrangement
from fantadamus.engine.outfield import (
    OutfieldInputs,
    OutfieldValue,
    penalty_goals,
    penalty_misses,
    priors,
    scoreline_values,
)
from fantadamus.engine.points import PENALTIES_SAVED, event_points, rare_points
from fantadamus.engine.rank import Scoring

Side = tuple[int, int]
"""A match's place in the list of matches, and which team: 0 at home, 1 away."""
Move = tuple[int, int]
"""The player without a rating, and who replaces him."""
Scores = Mapping[int, float | None]
"""By player ID; None without a rating."""
_NOT_PLAYING, _STARTS, _COMES_ON = 0, 1, 2
_LINE = {"D": 0, "C": 1, "A": 2}


@dataclass(frozen=True, slots=True)
class Outfielder:
    """What a simulated round needs about an outfield player."""

    player_id: int
    side: Side | None
    p_start: float
    p_cameo: float
    """His chance of coming on: whether he then gets a rating is drawn in the round."""
    lowered_vote: float
    """His expected vote less the lift his expected goals will add back, so that it doesn't change."""
    per_goal: float
    """His chance of scoring a given goal of his team if he starts."""
    per_assist: float
    cameo_per_goal: float
    penalties: float
    """Penalty goals expected if he starts."""
    cameo_penalties: float
    p_yellow: float
    priced_cameo: bool
    scoring: Scoring
    rare: float = 0.0
    """What the rare events are worth in a start, on average."""
    defends: bool = False
    """Whether the league scores his role's clean sheets or goals conceded."""
    role: Role = "A"
    conceded_vote: float = 0.0
    """What each goal his team concedes in a drawn round takes from his vote (mvp-scoreline C3)."""
    scored_vote: float = 0.0
    """And what each goal it scores adds, beyond his own goals' lift."""
    vote_noise: float = VOTE_NOISE
    """His own noise: today's spread less the drawn score's share of it, never below 0."""


@dataclass(frozen=True, slots=True)
class Keeper:
    """What a simulated round needs about a keeper."""

    player_id: int
    club: str
    side: Side | None
    p_start: float
    skill: float
    scoring: Scoring
    rare: float = 0.0
    """What the rare events are worth in a start, on average."""


SimPlayer = Outfielder | Keeper


def outfield_player(
    player_id: int, inputs: OutfieldInputs, value: OutfieldValue, scoring: Scoring, side: Side | None
) -> Outfielder:
    prior = priors(inputs.role, inputs.mantra_role)
    conceded, scored = scoreline_values(inputs.role) if side is not None else (0.0, 0.0)
    against = inputs.opponent_xg if inputs.opponent_xg is not None else inputs.league_goals_per_match
    # Each side's goals are a Poisson count: the drawn score's share of his vote's spread (mvp-scoreline C3).
    share = conceded * conceded * against + scored * scored * inputs.team_xg
    return Outfielder(
        player_id=player_id,
        side=side,
        p_start=value.p_start,
        p_cameo=inputs.p_cameo,
        lowered_vote=value.expected_vote
        - GOAL_VOTE_LIFT * value.e_goals
        + conceded * against
        - scored * inputs.team_xg,
        per_goal=value.goal_share * prior.minutes,
        per_assist=value.assist_share * prior.minutes,
        cameo_per_goal=value.goal_share * MINUTES_CAMEO if prior.priced_cameo else 0.0,
        penalties=penalty_goals(minutes=prior.minutes, share=inputs.penalty_share),
        cameo_penalties=penalty_goals(minutes=MINUTES_CAMEO, share=inputs.penalty_share),
        p_yellow=value.p_yellow,
        priced_cameo=prior.priced_cameo,
        scoring=scoring,
        rare=rare_points(
            scoring,
            inputs.role,
            penalties_missed=penalty_misses(minutes=prior.minutes, share=inputs.penalty_share),
        ),
        defends=inputs.opponent_xg is not None and bool(scoring.clean_sheet or scoring.goal_conceded),
        role=inputs.role,
        conceded_vote=conceded,
        scored_vote=scored,
        vote_noise=math.sqrt(max(VOTE_NOISE**2 - share, 0.0)) if share else VOTE_NOISE,
    )


def keeper_player(
    player_id: int, inputs: KeeperInputs, value: KeeperValue, scoring: Scoring, side: Side | None
) -> Keeper:
    return Keeper(
        player_id=player_id,
        club=inputs.club,
        side=side,
        p_start=value.p_start,
        skill=value.skill,
        scoring=scoring,
        rare=rare_points(scoring, "P", penalties_saved=PENALTIES_SAVED),
    )


def outfield_points(
    player: Outfielder,
    noise: float,
    open_goals: int,
    penalties: int,
    assists: int,
    yellow: bool,
    conceded: int | None = None,
    *,
    against: int = 0,
    team_goals: int = 0,
) -> float:
    """A starter's score: his vote plus noise, lifted by each goal, and his events. `conceded` is his team's
    goals against, where the league scores them for his role; `against` and `team_goals` are his match's drawn
    score, which his vote follows (mvp-scoreline C3)."""
    return (
        _outfield_vote(player, noise, open_goals + penalties, against, team_goals)
        + player.rare
        + event_points(
            player.scoring,
            goals=open_goals,
            penalties=penalties,
            assists=assists,
            yellows=1.0 if yellow else 0.0,
            clean_sheets=1.0 if conceded == 0 else 0.0,
            conceded=conceded or 0,
        )
    )


def keeper_points(keeper: Keeper, noise: float, conceded: int) -> float:
    """A starter's score: his skill less what each goal conceded costs his vote, plus noise and his events."""
    return (
        _keeper_vote(keeper, noise, conceded)
        + keeper.rare
        + event_points(keeper.scoring, clean_sheets=0.0 if conceded else 1.0, conceded=conceded)
    )


def _outfield_vote(
    player: Outfielder, noise: float, scored: int, against: int = 0, team_goals: int = 0
) -> float:
    """His pure vote: his rating without bonuses or maluses, lifted by each goal he scores, and moved by his
    match's drawn score at his role's values (mvp-scoreline C3)."""
    return (
        player.lowered_vote
        + noise
        + GOAL_VOTE_LIFT * scored
        - player.conceded_vote * against
        + player.scored_vote * team_goals
    )


def _keeper_vote(keeper: Keeper, noise: float, conceded: int) -> float:
    return keeper.skill - KEEPER_BETA * conceded + noise


def _poisson(limit: float, draw: Callable[[], float]) -> int:
    """A Poisson count, given e^(-rate): Knuth's method, quick at the small rates of a football match."""
    count, product = 0, draw()
    while product > limit:
        count += 1
        product *= draw()
    return count


def _cameo_points(player: Outfielder, open_goals: int, draw: Callable[[], float]) -> float | None:
    """As the model prices it: a flat rating, or an attacker's goal, or else a rating some of the time."""
    if not player.priced_cameo:
        return CAMEO_FLAT
    if open_goals or _poisson(math.exp(-player.cameo_penalties), draw):
        return CAMEO_GOAL_VOTE + player.scoring.goal
    return CAMEO_RATING if draw() < CAMEO_RATED else None


def _cameo_mark(player: Outfielder, score: float) -> Mark:
    """A cameo's pure vote: a flat one, a rated one, or one with a goal."""
    if not player.priced_cameo:
        return Mark(player.role, CAMEO_FLAT, False)
    if score == CAMEO_RATING:
        return Mark(player.role, CAMEO_RATING, False)
    return Mark(player.role, CAMEO_GOAL_VOTE, True)


def draw_rounds(
    players: Sequence[SimPlayer], matches: Sequence[tuple[float, float]], *, rounds: int, seed: int
) -> Iterator[tuple[dict[int, float | None], list[tuple[int, int]]]]:
    """Each round's scores by player ID, and each match's goals."""
    for scores, goals, _ in draw_marked(players, matches, rounds=rounds, seed=seed, marking=False):
        yield scores, goals


def draw_marked(
    players: Sequence[SimPlayer],
    matches: Sequence[tuple[float, float]],
    *,
    rounds: int,
    seed: int,
    marking: bool,
) -> Iterator[tuple[dict[int, float | None], list[tuple[int, int]], dict[int, Mark]]]:
    """Each round's scores and goals, and with `marking` each rated player's mark for the formula rules
    (mvp-rules C5). Marking draws nothing, so the rounds are the same either way."""
    # reason: a seeded generator makes a lineup repeatable (R4.6); nothing here is a secret
    generator = random.Random(seed)  # noqa: S311
    draw, gauss = generator.random, generator.gauss
    limits = [(math.exp(-home), math.exp(-away)) for home, away in matches]
    outfield = [player for player in players if isinstance(player, Outfielder)]
    clubs: dict[str, list[Keeper]] = {}
    for player in players:
        if isinstance(player, Keeper):
            clubs.setdefault(player.club, []).append(player)
    keeper_units = [(unit, max(sum(keeper.p_start for keeper in unit), 1.0)) for unit in clubs.values()]
    sides: dict[Side, list[tuple[int, Outfielder]]] = {}
    for index, player in enumerate(outfield):
        if player.side is not None:
            sides.setdefault(player.side, []).append((index, player))
    state = [_NOT_PLAYING] * len(outfield)
    open_goals = [0] * len(outfield)
    assists = [0] * len(outfield)
    penalty_limits = [math.exp(-player.penalties) for player in outfield]
    unmarked: dict[int, Mark] = {}
    for _ in range(rounds):
        marks: dict[int, Mark] = {} if marking else unmarked
        goals = [(_poisson(home, draw), _poisson(away, draw)) for home, away in limits]
        for index, player in enumerate(outfield):
            chance = draw()
            state[index] = (
                _STARTS
                if chance < player.p_start
                else _COMES_ON
                if chance < player.p_start + player.p_cameo
                else _NOT_PLAYING
            )
            open_goals[index] = assists[index] = 0
        for (match, team), members in sides.items():
            for _ in range(goals[match][team]):
                chance, reach = draw(), 0.0
                for index, player in members:
                    if state[index]:
                        reach += player.per_goal if state[index] == _STARTS else player.cameo_per_goal
                        if chance < reach:
                            open_goals[index] += 1
                            break
                chance, reach = draw(), 0.0
                for index, player in members:
                    if state[index] == _STARTS:
                        reach += player.per_assist
                        if chance < reach:
                            assists[index] += 1
                            break
        scores: dict[int, float | None] = {}
        for index, player in enumerate(outfield):
            if state[index] == _STARTS:
                penalties = _poisson(penalty_limits[index], draw) if player.penalties else 0
                noise = gauss(0.0, player.vote_noise)
                team_goals, against = (
                    (goals[player.side[0]][player.side[1]], goals[player.side[0]][1 - player.side[1]])
                    if player.side is not None
                    else (0, 0)
                )
                scores[player.player_id] = outfield_points(
                    player,
                    noise,
                    open_goals[index],
                    penalties,
                    assists[index],
                    draw() < player.p_yellow,
                    against if player.defends and player.side is not None else None,
                    against=against,
                    team_goals=team_goals,
                )
                if marking:
                    scored = open_goals[index] + penalties
                    marks[player.player_id] = Mark(
                        player.role, _outfield_vote(player, noise, scored, against, team_goals), scored > 0
                    )
            elif state[index] == _COMES_ON:
                cameo = _cameo_points(player, open_goals[index], draw)
                scores[player.player_id] = cameo
                if marking and cameo is not None:
                    marks[player.player_id] = _cameo_mark(player, cameo)
            else:
                scores[player.player_id] = None
        for unit, total in keeper_units:
            chance, reach, starter = draw() * total, 0.0, None
            for keeper in unit:
                reach += keeper.p_start
                if chance < reach:
                    starter = keeper
                    break
            for keeper in unit:
                if keeper is starter and keeper.side is not None:
                    conceded = goals[keeper.side[0]][1 - keeper.side[1]]
                    noise = gauss(0.0, KEEPER_VOTE_NOISE)
                    scores[keeper.player_id] = keeper_points(keeper, noise, conceded)
                    if marking:
                        marks[keeper.player_id] = Mark(
                            "P", _keeper_vote(keeper, noise, conceded), conceded > 0
                        )
                else:
                    scores[keeper.player_id] = None
        yield scores, goals, marks


@dataclass(frozen=True)
class Plan:
    """An arrangement and the league's rules, ready to score round after round."""

    starters: tuple[int, ...]
    role: Mapping[int, Role]
    options: Mapping[Role, tuple[int, ...]]
    """Who may come on for each role, in the order they're asked."""
    lines: tuple[int, int, int]
    allowed: frozenset[tuple[int, int, int]]
    cap: int
    empty_place: float
    """What a place nobody fills scores."""


def plan(arrangement: Arrangement, rules: LineupRules) -> Plan:
    role = {player.player_id: player.role for player in (*arrangement.starters, *arrangement.bench)}
    bench = [player.player_id for player in arrangement.bench]
    keepers = tuple(player for player in bench if role[player] == "P")
    outfield = [player for player in bench if role[player] != "P"]

    def options(of: Role) -> tuple[int, ...]:
        own = tuple(player for player in outfield if role[player] == of)
        if rules.substitution_mode == "bench_order":
            return tuple(outfield)
        if rules.substitution_mode == "role_first":
            return (*own, *(player for player in outfield if role[player] != of))
        return own

    return Plan(
        starters=tuple(player.player_id for player in arrangement.starters),
        role=role,
        options={"P": keepers, "D": options("D"), "C": options("C"), "A": options("A")},
        lines=formation_lines(arrangement.formation),
        allowed=frozenset(formation_lines(allowed) for allowed in rules.formations or ()),
        cap=rules.substitutions or 0,
        empty_place=rules.no_rating_vote or 0.0,
    )


def field(scores: Scores, lineup: Plan) -> tuple[float, list[Move]]:
    """The arrangement's score in one round, and the substitutions made: keepers, then defenders, midfielders
    and forwards, each replaced by the first who may come on and has a rating, until the cap (R4.1)."""
    total = 0.0
    missing = []
    for player in lineup.starters:
        score = scores[player]
        if score is None:
            missing.append(player)
        else:
            total += score
    moves: list[Move] = []
    if not missing:
        return total, moves
    used: set[int] = set()
    lines = list(lineup.lines)
    for out in missing:
        replaced = False
        if len(moves) < lineup.cap:
            role = lineup.role[out]
            for player in lineup.options[role]:
                score = scores[player]
                if score is None or player in used:
                    continue
                other = lineup.role[player]
                if other != role:
                    after = list(lines)
                    after[_LINE[role]] -= 1
                    after[_LINE[other]] += 1
                    if tuple(after) not in lineup.allowed:
                        continue
                    lines = after
                used.add(player)
                moves.append((out, player))
                total += score
                replaced = True
                break
        if not replaced:
            total += lineup.empty_place
    return total, moves


def fantasy_goals(score: float, thresholds: Sequence[float] | None) -> int:
    """How many fantasy goals `score` converts to. Past the last threshold, its last step repeats."""
    if not thresholds:
        return 0
    reached = bisect.bisect_right(thresholds, score)
    if reached < len(thresholds):
        return reached
    step = thresholds[-1] - thresholds[-2]
    return reached + math.floor((score - thresholds[-1]) / step)


def _shown(thresholds: Sequence[float] | None) -> list[float]:
    """The thresholds worth a chance in the answer: the league's, and past them, its last step repeated."""
    if not thresholds:
        return []
    shown = list(thresholds)
    step = thresholds[-1] - thresholds[-2]
    while len(shown) < THRESHOLDS_SHOWN:
        shown.append(shown[-1] + step)
    return shown


class Reached(BaseModel):
    points: float
    chance: float


class Simulated(BaseModel):
    """What one arrangement does over the rounds (R4.5)."""

    formation: str
    mean: float
    low: float
    high: float
    """Eight rounds out of ten fall from `low` to `high`; `high` is the ceiling."""
    fantasy_goals: float
    thresholds: list[Reached]
    rules: dict[str, float] = {}
    """What each formula rule added on average (mvp-rules R3.2)."""
    captain: int | None = None
    vice: int | None = None


def summarize(
    formation: str,
    totals: Sequence[float],
    thresholds: Sequence[float] | None,
    rules: Mapping[str, float] | None = None,
    captaincy: tuple[int, int | None] | None = None,
) -> Simulated:
    ordered = sorted(totals)
    count = len(ordered)
    tenth = count // 10
    return Simulated(
        formation=formation,
        mean=math.fsum(ordered) / count,
        low=ordered[tenth],
        high=ordered[count - 1 - tenth],
        fantasy_goals=sum(fantasy_goals(total, thresholds) for total in ordered) / count,
        thresholds=[
            Reached(points=points, chance=(count - bisect.bisect_left(ordered, points)) / count)
            for points in _shown(thresholds)
        ],
        rules={name: total / count for name, total in (rules or {}).items()},
        captain=captaincy[0] if captaincy else None,
        vice=captaincy[1] if captaincy else None,
    )


def ranked(results: Sequence[Simulated], rules: LineupRules) -> list[Simulated]:
    """Best first: the most expected fantasy goals, or in a total-points league the highest expected score
    (R3.4)."""
    if rules.format == "total_points":
        return sorted(results, key=lambda result: (-result.mean, result.formation))
    return sorted(results, key=lambda result: (-result.fantasy_goals, -result.mean, result.formation))


def recommended(results: Sequence[Simulated], rules: LineupRules) -> Simulated:
    return ranked(results, rules)[0]


def _role(player: SimPlayer) -> Role:
    return "P" if isinstance(player, Keeper) else player.role


def simulate(
    players: Sequence[SimPlayer],
    matches: Sequence[tuple[float, float]],
    arrangements: Sequence[Arrangement],
    rules: LineupRules,
    *,
    formula_rules: Sequence[FormulaRule] = (),
    rounds: int = SIMULATIONS,
    seed: int = SIMULATION_SEED,
) -> list[Simulated]:
    """Each arrangement over the same simulated rounds, with the league's formula rules worked out after
    substitutions on who was fielded (mvp-rules R2.2), and its captain and vice chosen at the end from what
    each candidate brought (C6)."""
    captain_rule = next((rule for rule in formula_rules if rule.who == "captain"), None)
    pools = [_captain_pool(arrangement) for arrangement in arrangements]
    # Each candidate's points as captain by round, None without a rating: no pass per candidate.
    as_captain: dict[int, list[float | None]] = (
        {player: [] for pool in pools for player in pool} if captain_rule is not None else {}
    )
    units = [(rule, rule.who) for rule in formula_rules if isinstance(rule.who, list)]
    counted = [rule for rule, _ in units]
    counts = [
        {player.player_id for player in players if _role(player) in {unit.role for unit in who}}
        for _, who in units
    ]
    plans = [plan(arrangement, rules) for arrangement in arrangements]
    # Who each rule counts in each arrangement when every starter has a rating, as most rounds go.
    usual = [[tuple(filter(members.__contains__, lineup.starters)) for members in counts] for lineup in plans]
    totals: list[list[float]] = [[] for _ in plans]
    worth = [[0.0] * len(counted) for _ in plans]
    marking = bool(counted) or captain_rule is not None
    for scores, _, marks in draw_marked(players, matches, rounds=rounds, seed=seed, marking=marking):
        if captain_rule is not None:
            for player, kept_points in as_captain.items():
                mark = marks.get(player)
                kept_points.append(None if mark is None else formula_points(captain_rule, (), captain=mark))
        unrated = {player for player, score in scores.items() if score is None} if counted else set()
        # Formations often field the same players in a rule's roles: each set is worked out once a round.
        known: list[dict[tuple[int, ...], float]] = [{} for _ in counted]
        for lineup, kept, gained, everyone in zip(plans, totals, worth, usual, strict=True):
            total, moves = field(scores, lineup)
            if counted:
                counting = everyone
                if not unrated.isdisjoint(lineup.starters):
                    fielded = [player for player in lineup.starters if player not in unrated]
                    fielded += [player for _, player in moves]
                    counting = [tuple(filter(members.__contains__, fielded)) for members in counts]
                for which, (rule, who) in enumerate(zip(counted, counting, strict=True)):
                    points = known[which].get(who)
                    if points is None:
                        points = known[which][who] = formula_points(rule, [marks[player] for player in who])
                    gained[which] += points
                    total += points
            kept.append(total)
    results = []
    for arrangement, kept, gained, pool in zip(arrangements, totals, worth, pools, strict=True):
        rules_total = {rule.name: total for rule, total in zip(counted, gained, strict=True)}
        captaincy = None
        if captain_rule is not None:
            chosen = choose_captain(
                pool,
                as_captain,
                fallback=formula_points(captain_rule, (), captain=None),
                named=arrangement.captain,
                named_vice=arrangement.vice,
            )
            kept = [total + points for total, points in zip(kept, chosen.points, strict=True)]
            rules_total[captain_rule.name] = math.fsum(chosen.points)
            captaincy = (chosen.captain, chosen.vice)
        results.append(summarize(arrangement.formation, kept, rules.thresholds, rules_total, captaincy))
    return results


def _captain_pool(arrangement: Arrangement) -> list[int]:
    """The starters a captain and vice come from, best key first, and a named captain and vice wherever they
    rank."""
    best = sorted(arrangement.starters, key=lambda player: player.key, reverse=True)[:CAPTAIN_CANDIDATES]
    pool = [player.player_id for player in best]
    for named in (arrangement.captain, arrangement.vice):
        if named is not None and named not in pool:
            pool.append(named)
    return pool
