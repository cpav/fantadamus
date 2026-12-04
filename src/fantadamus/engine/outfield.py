"""The outfield model: what a defender, midfielder or forward is worth if he starts and if he comes on, his
key, and how two of one role compare (mvp-x-or-y design C8; method §A3, §A4; R9, R10; mvp-roles C6, R2).

One function per formula, each with its inputs passed in. The forward model carries over to every outfield
player: only the priors change, by his first Mantra role, and a defender's shares shrink with more weight. A
forward listed first as `Pc`, `A`, `W` or with no Mantra role is valued exactly as before (mvp-roles R2.6).
"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict

from fantadamus.contracts.types import Role
from fantadamus.engine import constants
from fantadamus.engine.constants import (
    CAMEO_FLAT,
    CAMEO_GOAL_VOTE,
    CAMEO_RATED,
    CAMEO_RATING,
    DEFENDER_SHARE_WEIGHT,
    LEAGUE_GOALS_PER_MATCH,
    MINUTES_CAMEO,
    PENALTY_CONVERSION,
    PENALTY_RATE,
    ROLE_PRIORS,
    SHARE_WEIGHT,
    USUAL_MANTRA_ROLE,
    VOTE_BASELINE,
    VOTE_WEIGHT,
    XG_RANGE,
    YELLOW_PRIOR,
    YELLOW_WEIGHT,
    RolePriors,
)
from fantadamus.engine.points import event_points, rare_points
from fantadamus.engine.rank import Option, Scoring, Verdict, flip, key, no_cover, verdict


class OutfieldInputs(BaseModel):
    """Everything the model needs about one outfield player for one match."""

    model_config = ConfigDict(frozen=True)

    name: str
    role: Role
    """His Classic role: a defender's shares shrink with more weight (mvp-roles R2.3)."""
    mantra_role: str | None
    appearances: int
    rated_appearances: int
    average_rating: float | None
    goals: int
    assists: int
    yellow_cards: int
    club_goals_per_match: float
    penalty_share: float
    """His share of his club's penalties: all of them if he's listed first, and what those ahead of him leave
    otherwise (mvp-lineup R10.1)."""
    penalties_scored: int = 0
    """Among his goals. They stay out of his goal share: his penalty term prices them (mvp-lineup R8.4)."""
    team_xg: float
    p_win: float
    p_loss: float
    p_start: float
    p_cameo: float
    """His chance of coming on, from the outlets. His value's `p_cameo` is his chance of a rating that way."""
    opponent_xg: float | None = None
    """What his opponents are expected to score: it counts where the league scores his role's clean
    sheets, and in his scoreline term (mvp-scoreline C2)."""
    club_conceded_per_match: float | None = None
    """His club's usual goals against, from the table; None when the table has no match of it, and then
    his club's usual counts as the league's (mvp-scoreline C2)."""
    league_goals_per_match: float = LEAGUE_GOALS_PER_MATCH
    """Each team's goals per match across the league, from the table, as a keeper's (mvp-scoreline C2)."""


class OutfieldValue(Option):
    """An option with every intermediate value, for the answer's breakdown (R9.8)."""

    kind: Literal["outfield"] = "outfield"
    expected_vote: float
    scoreline: float = 0.0
    """What his match's expected goals, measured from his club's usual, add to or take from his expected
    vote: 0 with his role's values at 0 (mvp-scoreline C2)."""
    goal_share: float
    assist_share: float
    e_goals: float
    e_assists: float
    p_scores: float
    p_yellow: float
    cameo_e_goals: float
    p_scores_cameo: float
    key: float
    no_cover: float


class Comparison(BaseModel):
    values: list[OutfieldValue]
    """Both players, in the order asked."""
    verdict: Verdict
    flip_p_start: float | None
    """The leader's p_start below which the order changes; None if only not playing would change it."""
    flip_team_xg: float | None
    """His team xG below which the order changes, his vote following it; None if no team xG would."""
    flip_opponent_xg: float | None = None
    """His opponent's xG above which the order changes, his vote following it; searched only once his role
    has a value per goal conceded, so None until then (mvp-scoreline C8)."""


def priors(role: Role, mantra_role: str | None) -> RolePriors:
    """His first Mantra role's priors, or his Classic role's usual one's (mvp-roles R2.1, R2.2)."""
    return ROLE_PRIORS.get(mantra_role or "") or ROLE_PRIORS[USUAL_MANTRA_ROLE.get(role, "A")]


def cameo_share(role: Role, mantra_role: str | None) -> float:
    """How often he comes on when he doesn't start, by his kind of cameo (mvp-cameos C1):
    `CAMEO_SHARE_PRICED` for a priced cameo, `CAMEO_SHARE` for a flat one. A keeper has no cameo to price. The
    constants are read when it's called, so that a recalibration or a test sets them in one place."""
    if role != "P" and priors(role, mantra_role).priced_cameo:
        return constants.CAMEO_SHARE_PRICED
    return constants.CAMEO_SHARE


def scoreline_values(role: Role) -> tuple[float, float]:
    """What each goal his team concedes takes from his vote, and what each goal it scores adds beyond his
    own goals' lift, by his Classic role (mvp-scoreline C1). A keeper's are `KEEPER_BETA` and nothing
    (method §A6). They're read when it's called, so that a recalibration or a test sets them in one
    place."""
    if role == "P":
        return constants.KEEPER_BETA, 0.0
    conceded = {
        "D": constants.CONCEDED_VOTE_D,
        "C": constants.CONCEDED_VOTE_C,
        "A": constants.CONCEDED_VOTE_A,
    }
    scored = {"D": constants.SCORED_VOTE_D, "C": constants.SCORED_VOTE_C, "A": constants.SCORED_VOTE_A}
    return conceded[role], scored[role]


def fixture_effect(role: Role) -> float:
    """What P(win) - P(loss) adds to his vote: `FIXTURE_EFFECT` for a role whose values per goal are 0, and
    nothing for a role whose values are set, whose vote follows the score instead (mvp-scoreline R1.2, the
    owner's amendment of 2026-12-01). Read when it's called."""
    conceded, scored = scoreline_values(role)
    return 0.0 if conceded or scored else constants.FIXTURE_EFFECT


def vote_weight(rated: int, average: float | None) -> float:
    """How much of his own average his expected vote takes: n / (n + 10), and nothing without ratings
    (R9.2)."""
    return 0.0 if average is None or not rated else rated / (rated + VOTE_WEIGHT)


def scoreline_term(player: OutfieldInputs) -> float:
    """What his match's expected goals add to or take from his expected vote, measured from his club's usual
    and shrunk as his average is: -c x ((a - L) - w x (A - L)) + s x ((f - L) - w x (F - L)), with c and s his
    role's values, a and f the goals expected against and for, A and F his club's usual, L the league's
    (mvp-scoreline C2). His average less his club's usual, shrunk, then this match: the keepers' shape (§A6).
    A club's usual that the table doesn't give counts as the league's, and so does a missing opponent's xG."""
    conceded, scored = scoreline_values(player.role)
    known = player.club_conceded_per_match is not None
    return scoreline_with(
        conceded,
        scored,
        rated=player.rated_appearances,
        average=player.average_rating,
        team_xg=player.team_xg,
        opponent_xg=player.opponent_xg,
        club_scored=player.club_goals_per_match if known else None,
        club_conceded=player.club_conceded_per_match,
        league=player.league_goals_per_match,
    )


def scoreline_with(
    conceded: float,
    scored: float,
    *,
    rated: int,
    average: float | None,
    team_xg: float,
    opponent_xg: float | None,
    club_scored: float | None,
    club_conceded: float | None,
    league: float,
) -> float:
    """The scoreline term at the values given, for a recalibration's check as much as for an answer
    (mvp-scoreline C2, C7). A club's usual that isn't known counts as the league's, and so does a missing
    opponent's xG."""
    if not conceded and not scored:
        return 0.0
    usual_against = club_conceded if club_conceded is not None else league
    usual_for = club_scored if club_scored is not None else league
    against = opponent_xg if opponent_xg is not None else league
    w = vote_weight(rated, average)
    return -conceded * ((against - league) - w * (usual_against - league)) + scored * (
        (team_xg - league) - w * (usual_for - league)
    )


def expected_vote(
    rated: int,
    average: float | None,
    *,
    p_win: float,
    p_loss: float,
    scoreline: float = 0.0,
    fixture: float | None = None,
) -> float:
    """6.0 shrunk toward his average by n / (n + 10), plus `fixture` x (P(win) - P(loss)) (R9.2), plus his
    scoreline term (mvp-scoreline C2). `fixture` is his role's `fixture_effect`; `FIXTURE_EFFECT` if not
    given."""
    form = 0.0 if average is None else rated / (rated + VOTE_WEIGHT) * (average - VOTE_BASELINE)
    effect = constants.FIXTURE_EFFECT if fixture is None else fixture
    return VOTE_BASELINE + form + effect * (p_win - p_loss) + scoreline


def share(prior: float, *, events: int, team_goals: float, weight: float = SHARE_WEIGHT) -> float:
    """His share of the team's goals (or assists), shrunk toward the prior (R9.4; mvp-roles R2.3)."""
    return (prior * weight + events) / (weight + team_goals)


def expected_goals(team_xg: float, share: float, *, minutes: float) -> float:
    """Open-play goals (or assists) expected in his minutes (R9.3)."""
    return team_xg * share * minutes


def penalty_misses(*, minutes: float, share: float) -> float:
    """Penalties expected to be missed in his minutes, for his share of them (mvp-rules R1.3)."""
    return PENALTY_RATE * (1 - PENALTY_CONVERSION) * minutes * share


def penalty_goals(*, minutes: float, share: float) -> float:
    """Penalty goals expected in his minutes, for his share of them (R9.5; mvp-lineup R10.1)."""
    return PENALTY_RATE * PENALTY_CONVERSION * minutes * share


def p_scores(goals: float) -> float:
    return 1 - math.exp(-goals)


def p_yellow(cards: int, *, appearances: int) -> float:
    """Yellow cards per appearance, shrunk toward 0.15 with the weight of 10 appearances (R9.6)."""
    return (YELLOW_PRIOR * YELLOW_WEIGHT + cards) / (YELLOW_WEIGHT + appearances)


def cameo_rating(goals: float, goal_value: float) -> tuple[float, float]:
    """An attacker's cameo: his chance of a rating once he's on, and what it's worth. He gets one with a goal,
    at 6.8 plus the league's goal value, or else 60% of the time, at 5.75 (R9.7; mvp-lineup R8.3)."""
    scored = p_scores(goals)
    rated = scored + (1 - scored) * CAMEO_RATED
    return rated, (
        scored * (CAMEO_GOAL_VOTE + goal_value) + (1 - scored) * CAMEO_RATED * CAMEO_RATING
    ) / rated


def value(player: OutfieldInputs, scoring: Scoring) -> OutfieldValue:
    """Every step of the model for one player (R9.1 to R9.7; mvp-roles R2.1 to R2.5)."""
    prior = priors(player.role, player.mantra_role)
    weight = DEFENDER_SHARE_WEIGHT if player.role == "D" else SHARE_WEIGHT
    team_goals = player.club_goals_per_match * player.appearances
    open_play = max(player.goals - player.penalties_scored, 0)
    goal_share = share(prior.goal, events=open_play, team_goals=team_goals, weight=weight)
    assist_share = share(prior.assist, events=player.assists, team_goals=team_goals, weight=weight)
    open_goals = expected_goals(player.team_xg, goal_share, minutes=prior.minutes)
    penalties = penalty_goals(minutes=prior.minutes, share=player.penalty_share)
    assists = expected_goals(player.team_xg, assist_share, minutes=prior.minutes)
    yellow = p_yellow(player.yellow_cards, appearances=player.appearances)
    term = scoreline_term(player)
    vote = expected_vote(
        player.rated_appearances,
        player.average_rating,
        p_win=player.p_win,
        p_loss=player.p_loss,
        scoreline=term,
        fixture=fixture_effect(player.role),
    )
    conceded = player.opponent_xg or 0.0
    start = (
        vote
        + event_points(
            scoring,
            goals=open_goals,
            penalties=penalties,
            assists=assists,
            yellows=yellow,
            clean_sheets=math.exp(-conceded) if player.opponent_xg is not None else 0.0,
            conceded=conceded,
        )
        + rare_points(
            scoring,
            player.role,
            penalties_missed=penalty_misses(minutes=prior.minutes, share=player.penalty_share),
        )
    )
    cameo_goals = expected_goals(player.team_xg, goal_share, minutes=MINUTES_CAMEO) + penalty_goals(
        minutes=MINUTES_CAMEO, share=player.penalty_share
    )
    rated, cameo = cameo_rating(cameo_goals, scoring.goal) if prior.priced_cameo else (1.0, CAMEO_FLAT)
    p_cameo = player.p_cameo * rated
    return OutfieldValue(
        name=player.name,
        p_start=player.p_start,
        p_cameo=p_cameo,
        e_start=start,
        e_cameo=cameo,
        expected_vote=vote,
        scoreline=term,
        goal_share=goal_share,
        assist_share=assist_share,
        e_goals=open_goals + penalties,
        e_assists=assists,
        p_scores=p_scores(open_goals + penalties),
        p_yellow=yellow,
        cameo_e_goals=cameo_goals,
        p_scores_cameo=p_scores(cameo_goals),
        key=key(player.p_start, start, p_cameo, cameo),
        no_cover=no_cover(player.p_start, start, p_cameo, cameo),
    )


def compare(a: OutfieldInputs, b: OutfieldInputs, scoring: Scoring) -> Comparison:
    """The verdict with both breakdowns and what would flip it (R9.8, R10.1, R10.2, R10.4, R10.6)."""
    values = [value(a, scoring), value(b, scoring)]
    result = verdict(*values)
    leader, trailer = (a, values[1]) if result.first == values[0].name else (b, values[0])

    def worth(player: OutfieldInputs) -> OutfieldValue:
        return value(player, scoring)

    conceded, _ = scoreline_values(leader.role)
    return Comparison(
        values=values,
        verdict=result,
        flip_p_start=flip(leader, worth, "p_start", 0.01, trailer.key),
        flip_team_xg=flip(leader, worth, "team_xg", 0.0, trailer.key),
        flip_opponent_xg=flip(leader, worth, "opponent_xg", XG_RANGE[1], trailer.key)
        if conceded and leader.opponent_xg is not None
        else None,
    )
