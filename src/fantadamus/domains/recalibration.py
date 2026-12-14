"""Recalibrating the method's starting values from scored rounds (mvp-recalibrate design C4 to C8).

Pure. It picks the evidence from the calibration sets and the season's own figures, counts and fits it with
`engine/recalibrate.py`, checks each fitted value where it wasn't fitted, and says what waits. Nothing here
changes a number: the owner approves a proposal first."""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Iterable, Mapping, Sequence

from pydantic import BaseModel, ConfigDict

from fantadamus.contracts.types import Role, UtcDatetime
from fantadamus.core.roles import ROLES
from fantadamus.domains.calibration import RATING, STARTING, Pair, Scored, SetRow, scored_chance
from fantadamus.domains.facts import latest_by
from fantadamus.domains.raters import newest_reads
from fantadamus.domains.ratings.silver import MatchRatingRow
from fantadamus.domains.season.silver import PlayerSeasonRow, TeamSeasonRow
from fantadamus.engine import outfield
from fantadamus.engine.constants import (
    CAMEO_RATED,
    CAMEO_SHARE,
    CAMEO_SHARE_PRICED,
    MINIMUM_SAMPLE,
    PENALTY_CONVERSION,
    PENALTY_RATE,
    PENALTY_SAVED_SHARE,
    RED_RATE,
    START_MAP,
    YELLOW_PRIOR,
)
from fantadamus.engine.outfield import scoreline_values, scoreline_with
from fantadamus.engine.recalibrate import (
    IDENTITY,
    SCORELINE_NAMES,
    Rate,
    ScorelineFit,
    ScoreRow,
    Slope,
    StartMap,
    adjusted,
    cameo_share,
    cameo_share_priced,
    counted,
    fit_start_map,
    mapped,
    scoreline_fit,
)


class Fitted(BaseModel):
    """Rates counted from the evidence, and each one that couldn't be, with why (mvp-recalibrate C4, C5)."""

    rates: list[Rate]
    missing: list[str]


def _benched(rows: Iterable[SetRow]) -> list[SetRow]:
    """Players who didn't start, whose rating is known, and to whom the model gave a chance of coming on."""
    return [
        row
        for row in rows
        if row.outcome.started is False
        and isinstance(row.outcome.rated, bool)
        and row.p_rating is not None
        and row.p_rating > row.p_start
    ]


def _flat(rows: Iterable[SetRow]) -> list[SetRow]:
    """The benched defenders and midfielders whose cameo is flat (mvp-cameos C3)."""
    return [row for row in _benched(rows) if row.priced_cameo is False and row.role in ("D", "C")]


def _priced(rows: Iterable[SetRow]) -> list[tuple[SetRow, float]]:
    """The benched forwards and attacking midfielders whose cameo is priced, each with his chance of scoring
    once on, held before kickoff (mvp-cameos C3)."""
    return [
        (row, row.p_scores_cameo)
        for row in _benched(rows)
        if row.priced_cameo is True and row.p_scores_cameo is not None
    ]


def cameo_rates(rows: Sequence[SetRow]) -> Fitted:
    """`CAMEO_SHARE` from the defenders and midfielders whose cameo is flat, and `CAMEO_SHARE_PRICED` from the
    forwards and attacking midfielders whose cameo is priced (mvp-cameos C3). `CAMEO_RATED` stays the
    method's: rated games can't tell it from the priced share."""
    rates, missing = [], []
    share = cameo_share([row.outcome.rated is True for row in _flat(rows)])
    if share is None:
        missing.append("CAMEO_SHARE: no player with a flat cameo who didn't start and could have come on")
    else:
        rates.append(share)
    forwards = [(scoring, row.outcome.rated is True) for row, scoring in _priced(rows)]
    priced = cameo_share_priced(forwards)
    if priced is not None:
        rates.append(priced)
    elif forwards:
        missing.append("CAMEO_SHARE_PRICED: more of them got a rating than any share allows")
    else:
        missing.append(
            "CAMEO_SHARE_PRICED: no player with a priced cameo who didn't start and could have come on"
        )
    return Fitted(rates=rates, missing=missing)


SAME_RUN = dt.timedelta(hours=1)
"""A statistics read this soon after the table's was made in the same collection run."""


def season_read(
    stats: Sequence[PlayerSeasonRow], tables: Sequence[TeamSeasonRow], *, as_of: dt.datetime
) -> tuple[list[PlayerSeasonRow], list[TeamSeasonRow]]:
    """The latest table, and the statistics read that goes with it (C5): the one stored last before the
    table's, or in the same run just after it, so that both count the same matches. A page unchanged since is
    stored once, so an older read still holds. Without a table, the latest read."""
    teams = list(latest_by(tables, as_of, key=lambda row: row.club).values())
    until = min(row.captured_at for row in teams) + SAME_RUN if teams else as_of
    read = max((row.captured_at for row in stats if row.captured_at <= until), default=None)
    return [row for row in stats if row.captured_at == read], teams


def season_rates(players: Sequence[PlayerSeasonRow], teams: Sequence[TeamSeasonRow]) -> Fitted:
    """The rates the season counts itself, league-wide, from one statistics read and the table (C5): penalties
    per team match, how many are scored, how many of the missed ones were saved, yellow cards per outfield
    appearance, and red cards per rated game by role."""
    rates: list[Rate] = []
    missing: list[str] = []
    taken = sum(row.penalties_taken for row in players)
    scored = sum(row.penalties_scored for row in players)
    matches = sum(row.played for row in teams)
    if matches:
        rates.append(counted("PENALTY_RATE", taken, matches))
    else:
        missing.append("PENALTY_RATE: no team matches in the table")
    if taken:
        rates.append(counted("PENALTY_CONVERSION", scored, taken))
    else:
        missing.append("PENALTY_CONVERSION: no penalty taken")
    if any(row.penalties_saved is None for row in players):
        missing.append("PENALTY_SAVED_SHARE: the statistics read doesn't count saved penalties")
    elif taken > scored:
        saved = sum(row.penalties_saved or 0 for row in players)
        rates.append(counted("PENALTY_SAVED_SHARE", saved, taken - scored))
    else:
        missing.append("PENALTY_SAVED_SHARE: no penalty missed")
    outfield = [row for row in players if row.role != "P"]
    appearances = sum(row.appearances for row in outfield)
    if appearances:
        rates.append(counted("YELLOW_PRIOR", sum(row.yellow_cards for row in outfield), appearances))
    else:
        missing.append("YELLOW_PRIOR: no outfield appearance")
    if any(row.red_cards is None for row in players):
        missing.append("RED_RATE: the statistics read doesn't count red cards")
        return Fitted(rates=rates, missing=missing)
    for role in ROLES:
        mine = [row for row in players if row.role == role]
        games = sum(row.rated_appearances for row in mine)
        name = f'RED_RATE["{role}"]'
        if games:
            rates.append(counted(name, sum(row.red_cards or 0 for row in mine), games))
        else:
            missing.append(f"{name}: no rated game")
    return Fitted(rates=rates, missing=missing)


class Fold(BaseModel):
    """One held-out check (C6): what was held out, and its chances scored before and after the change."""

    held_out: str
    before: Scored
    after: Scored


class Check(BaseModel):
    """A value checked before it's proposed (C6): its sample against its minimum and, where it's fitted, each
    held-out check. It's proposed only with enough evidence and only if it helps wherever it wasn't fitted."""

    name: str
    count: int
    minimum: int
    folds: list[Fold]
    proposed: bool
    why: str


def held_out(sets: Mapping[int, Sequence[SetRow]]) -> list[tuple[str, list[SetRow], list[SetRow]]]:
    """What's held out, what's fitted on and what's scored: each round in turn or, with one round, each half
    of its matches, alternating in the set's order."""
    rounds = sorted(sets)
    if len(rounds) > 1:
        return [
            (
                f"round {round}",
                [row for other in rounds if other != round for row in sets[other]],
                [*sets[round]],
            )
            for round in rounds
        ]
    rows = [row for round in rounds for row in sets[round]]
    if not rows:
        return []
    matches = sorted({(row.home, row.away) for row in rows})
    splits = []
    for half in (1, 2):
        out = set(matches[half - 1 :: 2])
        splits.append(
            (
                f"half {half} of round {rounds[0]}'s matches",
                [row for row in rows if (row.home, row.away) not in out],
                [row for row in rows if (row.home, row.away) in out],
            )
        )
    return splits


def _decided(name: str, count: int, minimum: int, folds: list[Fold]) -> Check:
    missed = [fold.held_out for fold in folds if not fold.after.brier < fold.before.brier]
    if count < minimum:
        proposed, why = False, f"below its minimum sample: {count} of {minimum}"
    elif not folds:
        proposed, why = False, "nothing to check it on where it wasn't fitted"
    elif missed:
        proposed, why = False, "it doesn't improve where it wasn't fitted: " + ", ".join(missed)
    else:
        proposed, why = True, "it improves the Brier score wherever it wasn't fitted"
    return Check(name=name, count=count, minimum=minimum, folds=folds, proposed=proposed, why=why)


def start_pairs(rows: Iterable[SetRow]) -> list[Pair]:
    """Each player's consensus and whether he started, where that's known: what the starting map fits on."""
    return [(row.consensus, row.outcome.started) for row in rows if isinstance(row.outcome.started, bool)]


def check_start_map(
    sets: Mapping[int, Sequence[SetRow]], *, minimum: int = MINIMUM_SAMPLE["starting"]
) -> Check:
    """The starting map (C2), fitted without each round or half and scored on it against today's map."""
    folds = []
    known = {round: rows for round, rows in sets.items() if start_pairs(rows)}
    for label, fitted_on, scored_on in held_out(known):
        test = start_pairs(scored_on)
        if not test:
            continue
        knots = fit_start_map(start_pairs(fitted_on))
        folds.append(
            Fold(
                held_out=label,
                before=scored_chance(STARTING, [(mapped(raw, START_MAP), started) for raw, started in test]),
                after=scored_chance(STARTING, [(mapped(raw, knots), started) for raw, started in test]),
            )
        )
    count = len(start_pairs(row for rows in sets.values() for row in rows))
    return _decided("START_MAP", count, minimum, folds)


def rerated(row: SetRow, rating: float, flat: float, priced: float) -> float:
    """His chance of a rating with these shares: his chance of starting, and his kind's share of the rest
    (mvp-cameos C4). It's worked out from him rather than scaled from the chance he was scored with, because
    a stored round may have been scored with an older share. One with no chance of coming on stays as he was,
    and so does a row from before the kinds were kept."""
    if row.priced_cameo is None or rating <= row.p_start:
        return rating
    if not row.priced_cameo:
        coming_on = flat
    elif row.p_scores_cameo is not None:
        coming_on = priced * (row.p_scores_cameo + (1 - row.p_scores_cameo) * CAMEO_RATED)
    else:
        return rating
    return min(row.p_start + (1 - row.p_start) * coming_on, 1.0)


def _ratings(rows: Iterable[SetRow]) -> list[tuple[SetRow, float, bool]]:
    """Each player's chance of a rating and whether he got one, where both are known."""
    return [
        (row, row.p_rating, row.outcome.rated)
        for row in rows
        if row.p_rating is not None and isinstance(row.outcome.rated, bool)
    ]


def check_cameos(
    sets: Mapping[int, Sequence[SetRow]], *, minimum: int = MINIMUM_SAMPLE["cameos"]
) -> list[Check]:
    """Each share (mvp-cameos C4), fitted without each round or half, and the known chances of a rating of
    its own kind there scored with it against today's, each decided against its own minimum."""
    known = {round: rows for round, rows in sets.items() if _ratings(rows)}
    everyone = [row for rows in sets.values() for row in rows]
    checks = []
    for name, priced, kind in (("CAMEO_SHARE", False, _flat), ("CAMEO_SHARE_PRICED", True, _priced)):
        folds = []
        for label, fitted_on, scored_on in held_out(known):
            fitted = {rate.name: rate.value for rate in cameo_rates(fitted_on).rates}
            test = [found for found in _ratings(scored_on) if found[0].priced_cameo is priced]
            if name not in fitted or not test:
                continue
            flat, share = (CAMEO_SHARE, fitted[name]) if priced else (fitted[name], CAMEO_SHARE_PRICED)
            folds.append(
                Fold(
                    held_out=label,
                    before=scored_chance(
                        RATING,
                        [
                            (rerated(row, rating, CAMEO_SHARE, CAMEO_SHARE_PRICED), happened)
                            for row, rating, happened in test
                        ],
                    ),
                    after=scored_chance(
                        RATING,
                        [(rerated(row, rating, flat, share), happened) for row, rating, happened in test],
                    ),
                )
            )
        checks.append(_decided(name, len(kind(everyone)), minimum, folds))
    return checks


def season_checks(fitted: Fitted) -> list[Check]:
    """The season's rates (C5) are counts, not forecasts: no held-out check, only their minimum sample. The
    penalties per match are as sure as the penalties they count, not the matches."""
    checks = []
    for rate in fitted.rates:
        minimum = MINIMUM_SAMPLE["penalties" if rate.name.startswith("PENALTY") else "cards"]
        sample = rate.events if rate.name == "PENALTY_RATE" else rate.count
        enough = sample >= minimum
        why = (
            "counted, not forecast: no held-out check"
            if enough
            else f"below its minimum sample: {sample} of {minimum}"
        )
        checks.append(
            Check(name=rate.name, count=sample, minimum=minimum, folds=[], proposed=enough, why=why)
        )
    return checks


class Wait(BaseModel):
    """Starting values this slice doesn't fit, and the evidence they need (R5.1)."""

    names: list[str]
    needs: str
    have: int | None = None
    """How much of it the calibration sets hold; None when no source gives it yet."""
    minimum: int | None = None


def _scoring(row: SetRow) -> bool:
    return row.outcome.started is True and isinstance(row.outcome.scored, bool) and row.p_scores is not None


def _clean_sheet(row: SetRow) -> bool:
    return (
        row.outcome.started is True
        and isinstance(row.outcome.clean_sheet, bool)
        and row.p_clean_sheet is not None
    )


def waiting(rows: Sequence[SetRow]) -> list[Wait]:
    """Every starting value of the method this slice doesn't fit, with what it needs and how much there is."""
    return [
        Wait(
            names=[
                "ROLE_PRIORS",
                "SHARE_WEIGHT",
                "DEFENDER_SHARE_WEIGHT",
                "MINUTES_CAMEO",
                "DECISIVE_GOAL_SHARE",
                "SET_PIECE_ASSIST_SHARE",
            ],
            needs="started outfield players whose goals are known",
            have=sum(_scoring(row) for row in rows),
            minimum=MINIMUM_SAMPLE["scoring"],
        ),
        Wait(
            names=["KEEPER_SKILL_WEIGHT", "DIXON_COLES_RHO", "TEAM_FORM_WEIGHT", "LEAGUE_GOALS_PER_MATCH"],
            needs="started keepers whose clean sheet is known",
            have=sum(_clean_sheet(row) for row in rows),
            minimum=MINIMUM_SAMPLE["clean_sheets"],
        ),
        Wait(
            names=[
                "VOTE_BASELINE",
                "VOTE_WEIGHT",
                "VOTE_NOISE",
                "KEEPER_VOTE_NOISE",
                "GOAL_VOTE_LIFT",
                "CAMEO_GOAL_VOTE",
                "CAMEO_RATING",
                "CAMEO_FLAT",
                "YELLOW_WEIGHT",
            ],
            needs="rated players with the league's rating, and cards in each match",
            have=sum(row.rating is not None for row in rows),
            minimum=MINIMUM_SAMPLE["ratings"],
        ),
        Wait(
            names=["P_START_STARTER", "P_START_BENCH"],
            needs="each outlet's own views against who started, which the sets don't keep yet",
        ),
        Wait(names=["OWN_GOAL_RATE"], needs="own goals, which the statistics page doesn't count"),
        Wait(names=["CAMEO_RATED"], needs="held at the method's 60% (mvp-cameos R1.4)"),
        Wait(
            names=["START_MAP_WEIGHT", "MINIMUM_SAMPLE"],
            needs="how this slice's proposals hold up on the rounds after them",
        ),
    ]


Value = float | StartMap
"""A constant's value: a rate, or the starting map's knots."""
_TODAY: dict[str, float] = {
    "CAMEO_SHARE": CAMEO_SHARE,
    "CAMEO_SHARE_PRICED": CAMEO_SHARE_PRICED,
    "PENALTY_RATE": PENALTY_RATE,
    "PENALTY_CONVERSION": PENALTY_CONVERSION,
    "PENALTY_SAVED_SHARE": PENALTY_SAVED_SHARE,
    "YELLOW_PRIOR": YELLOW_PRIOR,
    **{f'RED_RATE["{role}"]': rate for role, rate in RED_RATE.items()},
}
_EVIDENCE = {
    "START_MAP": "players whose start is known",
    "CAMEO_SHARE": "players with a flat cameo who didn't start and could have come on",
    "CAMEO_SHARE_PRICED": "players with a priced cameo who didn't start and could have come on",
    "PENALTY_RATE": "penalties taken",
    "PENALTY_CONVERSION": "penalties taken",
    "PENALTY_SAVED_SHARE": "penalties missed",
    "YELLOW_PRIOR": "outfield appearances",
}
"""What each check counts; a red-card rate counts rated games."""


SCORELINE_GROUPS: dict[Role, str] = {"D": "defenders", "C": "midfielders", "A": "forwards", "P": "keepers"}
"""Each role's check of its values per goal (mvp-scoreline C7)."""
SCORELINE_EVIDENCE = "rated players whose match's score is known"


class KickoffVote(BaseModel):
    """A rated starter as the model saw him at his match's kickoff, with the league's rating he got: what the
    check before kickoff scores (mvp-scoreline C7)."""

    model_config = ConfigDict(frozen=True)

    round: int
    role: Role
    rating: float
    rated: int
    average: float | None
    p_win: float
    p_loss: float
    team_xg: float
    opponent_xg: float
    club_scored: float | None
    club_conceded: float | None
    league: float


def scoreline_rows(rows: Sequence[MatchRatingRow]) -> list[ScoreRow]:
    """Every starter with the Fantacalcio.it desk's rating whose match has its score, from each round's newest
    read of the ratings page: his side's goals each way and his own goals (mvp-scoreline C6)."""
    found = []
    for row in newest_reads(rows):
        if (
            row.desk != "Fantacalcio.it"
            or row.rating is None
            or row.came_on
            or row.home_goals is None
            or row.away_goals is None
            or row.role not in SCORELINE_GROUPS
        ):
            continue
        home = row.club == row.home
        found.append(
            ScoreRow(
                round=row.round,
                role=SCORELINE_ROLES[row.role],
                player=f"{row.club}|{row.name}",
                rating=row.rating,
                conceded=row.away_goals if home else row.home_goals,
                scored=row.home_goals if home else row.away_goals,
                goals=row.goals or 0,
            )
        )
    return found


SCORELINE_ROLES: dict[str, Role] = {"P": "P", "D": "D", "C": "C", "A": "A"}


def held_out_fits(rows: Sequence[ScoreRow]) -> dict[int, ScorelineFit]:
    """For each round, the values fitted on every other round: what its held-out checks use (mvp-scoreline
    C7)."""
    rounds = sorted({row.round for row in rows})
    return {round_: scoreline_fit([row for row in rows if row.round != round_]) for round_ in rounds}


def _today(role: Role) -> tuple[float, float]:
    """A role's values per goal as they stand: `engine/constants.py`'s, `KEEPER_BETA` for keepers."""
    return scoreline_values(role)


def _values(fit: ScorelineFit, role: Role) -> tuple[float, float]:
    """A role's fitted values per goal, or today's where the fit couldn't give them."""
    today = _today(role)
    names = SCORELINE_NAMES[role]
    return fit.value(names[0], today[0]), fit.value(names[1], today[1]) if len(names) > 1 else 0.0


def _deviation_error(
    train: Sequence[ScoreRow], test: Sequence[ScoreRow], values: tuple[float, float]
) -> tuple[float, int]:
    """The mean squared error, over the held-out starts of players seen in `train`, of each one's adjusted
    rating less his mean there, against what the values make of his side's goals less his means there."""
    by_player: dict[str, list[ScoreRow]] = {}
    for row in train:
        by_player.setdefault(row.player, []).append(row)
    conceded, scored = values
    errors = []
    for row in test:
        games = by_player.get(row.player)
        if not games:
            continue
        mean = math.fsum(adjusted(game) for game in games) / len(games)
        mean_conceded = math.fsum(game.conceded for game in games) / len(games)
        mean_scored = math.fsum(game.scored for game in games) / len(games)
        predicted = -conceded * (row.conceded - mean_conceded) + scored * (row.scored - mean_scored)
        errors.append((adjusted(row) - mean - predicted) ** 2)
    return (math.fsum(errors) / len(errors), len(errors)) if errors else (math.nan, 0)


def _decided_error(
    name: str, count: int, minimum: int, folds: list[RatingFold], *, before_kickoff: bool
) -> ErrorCheck:
    where = "where it wasn't fitted"
    missed = [fold.held_out for fold in folds if not fold.after < fold.before]
    if count < minimum:
        proposed, why = False, f"below its minimum sample: {count} of {minimum}"
    elif not folds:
        proposed, why = False, f"nothing to check it on {where}"
    elif missed:
        proposed, why = False, f"it doesn't improve {where}: " + ", ".join(missed)
    else:
        proposed = True
        why = "it improves wherever it was held out" + (", before kickoff" if before_kickoff else "")
    return ErrorCheck(name=name, count=count, minimum=minimum, folds=folds, proposed=proposed, why=why)


def _vote(vote: KickoffVote, values: tuple[float, float], *, fixture: bool) -> float:
    """His expected vote at kickoff at `values` per goal, with today's fixture term or without it."""
    term = scoreline_with(
        *values,
        rated=vote.rated,
        average=vote.average,
        team_xg=vote.team_xg,
        opponent_xg=vote.opponent_xg,
        club_scored=vote.club_scored,
        club_conceded=vote.club_conceded,
        league=vote.league,
    )
    win, loss = (vote.p_win, vote.p_loss) if fixture else (0.0, 0.0)
    return outfield.expected_vote(vote.rated, vote.average, p_win=win, p_loss=loss, scoreline=term)


def check_scoreline(
    rows: Sequence[ScoreRow],
    *,
    kickoff: Sequence[KickoffVote] = (),
    minimum: int = MINIMUM_SAMPLE["ratings"],
) -> list[ErrorCheck]:
    """Each role's values held out one round at a time, against today's; then, for each outfield role on its
    own, before kickoff on the rounds `kickoff` gives, against today's expected vote with its fixture term. A
    role's values are proposed only if every one of its checks improves; a role whose values are approved
    drops the fixture term (mvp-scoreline C7, the owner's amendment of 2026-12-01)."""
    count = len(rows)
    fits = held_out_fits(rows)
    checks: dict[str, ErrorCheck] = {}
    for role, group in SCORELINE_GROUPS.items():
        mine = [row for row in rows if row.role == role]
        folds = []
        for round_, fit in fits.items():
            test = [row for row in mine if row.round == round_]
            train = [row for row in mine if row.round != round_]
            before, scored = _deviation_error(train, test, _today(role))
            after, _ = _deviation_error(train, test, _values(fit, role))
            if scored:
                folds.append(RatingFold(held_out=f"round {round_}", count=scored, before=before, after=after))
        held_out = len(folds)
        if role != "P":
            folds += _before_kickoff(rows, fits, [vote for vote in kickoff if vote.role == role], role)
        checks[group] = _decided_error(group, count, minimum, folds, before_kickoff=len(folds) > held_out)
    return list(checks.values())


def _before_kickoff(
    rows: Sequence[ScoreRow], fits: Mapping[int, ScorelineFit], votes: Sequence[KickoffVote], role: Role
) -> list[RatingFold]:
    """A role's starters before kickoff, round by round: today's expected vote, fixture term and all, against
    the values fitted without that round, which drop it."""
    folds = []
    for round_ in sorted({vote.round for vote in votes}):
        fit = fits[round_] if round_ in fits else scoreline_fit(rows)
        mine = [vote for vote in votes if vote.round == round_]
        today = [(vote.rating - _vote(vote, _today(role), fixture=True)) ** 2 for vote in mine]
        new = [(vote.rating - _vote(vote, _values(fit, role), fixture=False)) ** 2 for vote in mine]
        folds.append(
            RatingFold(
                held_out=f"before kickoff, round {round_}",
                count=len(mine),
                before=math.fsum(today) / len(mine),
                after=math.fsum(new) / len(mine),
            )
        )
    return folds


def scoreline_proposed(
    rows: Sequence[ScoreRow], kickoff: Sequence[KickoffVote]
) -> tuple[list[Proposed], list[str]]:
    """The vote follows the score, as the proposal lists it: each outfield role's two values, at 0 where its
    checks fail, then `KEEPER_BETA` on its own. `FIXTURE_EFFECT` isn't listed: a role whose values are
    approved drops it, and the others keep it (mvp-scoreline C7, the owner's amendment of 2026-12-01)."""
    if not rows:
        return [], []
    fit = scoreline_fit(rows)
    checks = {check.name: check for check in check_scoreline(rows, kickoff=kickoff)}
    slopes = {slope.name: slope for slope in fit.slopes}
    listed = []
    for role in ("D", "C", "A"):
        check = checks[SCORELINE_GROUPS[role]]
        for index, name in enumerate(SCORELINE_NAMES[role]):
            slope = slopes.get(name)
            new = slope.value if slope is not None and check.proposed else 0.0
            listed.append(Proposed(name=name, old=_today(role)[index], new=new, slope=slope, check=check))
    keepers, beta, today = checks[SCORELINE_GROUPS["P"]], slopes.get("KEEPER_BETA"), _today("P")[0]
    new = beta.value if beta is not None and keepers.proposed else today
    listed.append(Proposed(name="KEEPER_BETA", old=today, new=new, slope=beta, check=keepers))
    return listed, fit.missing


class RatingFold(BaseModel):
    """One held-out check of values per goal (mvp-scoreline C7): what was held out, how many ratings it
    scored, and their mean squared error with today's values and with the values fitted without it."""

    held_out: str
    count: int
    before: float
    after: float


class ErrorCheck(BaseModel):
    """Values per goal checked before they're proposed (mvp-scoreline C7): their sample against its minimum
    and each held-out check, by the ratings' squared error. Proposed only with enough evidence, and only if
    they help wherever they were held out."""

    name: str
    count: int
    minimum: int
    folds: list[RatingFold]
    proposed: bool
    why: str


class Proposed(BaseModel):
    """One value (C8): today's, the fitted one, its count and interval if it's a rate or a value per goal, and
    its check."""

    name: str
    old: Value
    new: Value
    rate: Rate | None = None
    slope: Slope | None = None
    check: Check | ErrorCheck


class Proposal(BaseModel):
    """What `fantadamus recalibrate` proposes (C8). It changes nothing: the owner approves each value."""

    made_at: UtcDatetime
    rounds: list[int]
    missing_rounds: list[int]
    """Rounds asked for without a calibration set stored: fitted on the rest."""
    read_at: UtcDatetime | None
    """The statistics read the season's rates were counted from."""
    table_at: UtcDatetime | None = None
    """And the table's."""
    fitted: list[Proposed]
    season: list[Proposed]
    not_counted: list[str]
    waits: list[Wait]
    scoreline: list[Proposed] = []
    """The vote follows the score: each outfield role's values per goal, then `KEEPER_BETA` (mvp-scoreline
    C7); none without a match's score beside its ratings."""


def propose(
    sets: Mapping[int, Sequence[SetRow]],
    players: Sequence[PlayerSeasonRow],
    teams: Sequence[TeamSeasonRow],
    *,
    made_at: dt.datetime,
    missing: Iterable[int] = (),
    scorelines: Sequence[ScoreRow] = (),
    kickoff: Sequence[KickoffVote] = (),
) -> Proposal:
    """The proposal from the stored sets, one statistics read and the table; with `scorelines`, the starters
    whose match's score is known, and `kickoff`, them as the model saw them before kickoff, the vote follows
    the score too (mvp-scoreline C7)."""
    rows = [row for round in sorted(sets) for row in sets[round]]
    cameos, cameo_checks = cameo_rates(rows), {check.name: check for check in check_cameos(sets)}
    season = season_rates(players, teams)
    checks = {check.name: check for check in season_checks(season)}
    start = Proposed(
        name="START_MAP", old=START_MAP, new=fit_start_map(start_pairs(rows)), check=check_start_map(sets)
    )
    scoreline, unfitted = scoreline_proposed(scorelines, kickoff)
    return Proposal(
        made_at=made_at,
        rounds=sorted(sets),
        missing_rounds=sorted(missing),
        read_at=max((row.captured_at for row in players), default=None),
        table_at=min((row.captured_at for row in teams), default=None),
        fitted=[
            start,
            *(
                Proposed(
                    name=rate.name,
                    old=_TODAY[rate.name],
                    new=rate.value,
                    rate=rate,
                    check=cameo_checks[rate.name],
                )
                for rate in cameos.rates
            ),
        ],
        season=[
            Proposed(
                name=rate.name, old=_TODAY[rate.name], new=rate.value, rate=rate, check=checks[rate.name]
            )
            for rate in season.rates
        ],
        not_counted=[*cameos.missing, *season.missing, *unfitted],
        waits=waiting(rows),
        scoreline=scoreline,
    )


def reliability_gap(scored: Scored) -> float:
    """How far each bucket's mean chance is from how often it happened, weighted by its players."""
    return (
        math.fsum(bucket.count * abs(bucket.said - bucket.happened) for bucket in scored.buckets)
        / scored.count
    )


def _rounds(rounds: Sequence[int]) -> str:
    if len(rounds) == 1:
        return f"round {rounds[0]}"
    return "rounds " + ", ".join(str(round) for round in rounds[:-1]) + f" and {rounds[-1]}"


def _knots(knots: Value) -> str:
    if isinstance(knots, float):
        return f"{knots:.3f}"
    if knots == IDENTITY:
        return "the identity"
    return ", ".join(f"{raw:.0%} to {value:.1%}" for raw, value in knots[1:-1])


def _value_lines(value: Proposed) -> list[str]:
    check = value.check
    lines = [f"{value.name}: {'proposed' if check.proposed else 'not proposed'}: {check.why}"]
    if value.slope is not None:
        slope = value.slope
        lines.append(
            f"  today: {_knots(value.old)}; fitted: {slope.value:.3f} over {slope.count} starts of "
            f"{slope.players} players, 90% between {slope.low:.3f} and {slope.high:.3f}"
        )
    elif isinstance(check, ErrorCheck):
        lines.append(f"  today: {_knots(value.old)}; with the set: {_knots(value.new)}")
    elif value.rate is None:
        lines += [f"  today: {_knots(value.old)}", f"  fitted: {_knots(value.new)}"]
    else:
        rate = value.rate
        lines.append(
            f"  today: {_knots(value.old)}; fitted: {rate.value:.3f} over {rate.count}, "
            f"90% between {rate.low:.3f} and {rate.high:.3f}"
        )
    unit = SCORELINE_EVIDENCE if isinstance(check, ErrorCheck) else _EVIDENCE.get(check.name, "rated games")
    lines.append(f"  evidence: {check.count} {unit} (its minimum: {check.minimum})")
    for fold in check.folds:
        if isinstance(fold, RatingFold):
            lines.append(f"  held out {fold.held_out}: squared error {fold.before:.3f} to {fold.after:.3f}")
        else:
            lines.append(
                f"  held out {fold.held_out}: Brier {fold.before.brier:.3f} to {fold.after.brier:.3f}, "
                f"reliability gap {reliability_gap(fold.before):.3f} to {reliability_gap(fold.after):.3f}"
            )
    return lines


def _wait_line(wait: Wait) -> str:
    line = f"  {', '.join(wait.names)}: {wait.needs}"
    if wait.minimum is not None:
        line += f": {wait.have} of the {wait.minimum} it needs"
    return line


def _counted_from(proposal: Proposal) -> str:
    if proposal.read_at is None:
        return "No statistics read is stored."
    read = f"Counted from the statistics read of {proposal.read_at:%Y-%m-%d %H:%M} UTC"
    if proposal.table_at is None:
        return read + ", without a table."
    return read + f" and the table of {proposal.table_at:%Y-%m-%d %H:%M} UTC."


def render_proposal(proposal: Proposal) -> str:
    """The proposal as `fantadamus recalibrate` prints it."""
    lines = [f"Recalibration proposal, {proposal.made_at:%Y-%m-%d %H:%M} UTC, on {_rounds(proposal.rounds)}"]
    lines += [
        f"Round {round} has no calibration set stored: fitted on the rest."
        for round in proposal.missing_rounds
    ]
    lines.append(
        "Nothing changes until the owner approves a value, as a pull request to engine/constants.py."
    )
    lines += [
        "",
        "Fitted on the rounds",
        *(line for value in proposal.fitted for line in _value_lines(value)),
    ]
    lines += ["", "The season's own rates: counts, not forecasts", _counted_from(proposal)]
    lines += [line for value in proposal.season for line in _value_lines(value)]
    if proposal.scoreline:
        lines += [
            "",
            "The vote follows the score (mvp-scoreline)",
            "Each role on its own: a role whose values are approved drops the fixture term, and the others "
            "keep FIXTURE_EFFECT; KEEPER_BETA on its own.",
            *(line for value in proposal.scoreline for line in _value_lines(value)),
        ]
    if proposal.not_counted:
        lines += ["", "Not counted", *(f"  {entry}" for entry in proposal.not_counted)]
    lines += ["", "What waits", *(_wait_line(wait) for wait in proposal.waits)]
    return "\n".join(lines)
