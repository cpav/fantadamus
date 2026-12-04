"""mvp-scoreline AT-6 (R3.3, R3.4): each role's values fitted by hand within its players' own matches, with
their starts, players and 90% intervals; checked one round at a time where they weren't fitted, and before
kickoff against today's fixture term; proposed only with enough rated players."""

from __future__ import annotations

import datetime as dt

import pytest

from fantadamus.contracts.types import Role
from fantadamus.domains.recalibration import KickoffVote, check_scoreline, scoreline_rows
from fantadamus.engine.recalibrate import scoreline_fit
from tests.scoreline_rows import VALUES, page_rows, starts

pytestmark = pytest.mark.usefixtures("start_values")  # numbers worked out by hand on the starting values

AT = dt.datetime(2026, 11, 10, 8, tzinfo=dt.UTC)


def test_at6_values_by_hand() -> None:
    """Ratings made without noise from known values give them back, a forward's own goals taken out first,
    with an interval of nothing; the keepers' value per goal conceded is `KEEPER_BETA`."""
    fitted = {slope.name: slope for slope in scoreline_fit(starts(noisy=False)).slopes}
    for role in ("D", "C", "A"):
        conceded, scored = VALUES[role]
        assert fitted[f"CONCEDED_VOTE_{role}"].value == pytest.approx(conceded)
        assert fitted[f"SCORED_VOTE_{role}"].value == pytest.approx(scored)
        assert fitted[f"CONCEDED_VOTE_{role}"].high - fitted[f"CONCEDED_VOTE_{role}"].low == pytest.approx(
            0, abs=1e-9
        )
    assert fitted["KEEPER_BETA"].value == pytest.approx(VALUES["P"][0])
    assert (fitted["CONCEDED_VOTE_D"].count, fitted["CONCEDED_VOTE_D"].players) == (8 * 12, 12)


def test_at6_the_rows_from_the_page() -> None:
    """From the ratings page: each starter with the Fantacalcio.it desk's rating whose match has its score,
    his side's goals each way and his own goals; a substitute, another desk and a match without its score
    give nothing."""
    rows = scoreline_rows(
        [
            *page_rows(5, home_goals=2, away_goals=1, at=AT),
            *page_rows(6, home_goals=None, away_goals=None, at=AT),
        ]
    )
    assert {(row.round, row.player, row.role, row.conceded, row.scored, row.goals) for row in rows} == {
        (5, "alfa|UNO A.", "D", 1, 2, 0),
        (5, "alfa|DUE A.", "A", 1, 2, 1),
        (5, "beta|TRE B.", "D", 2, 1, 0),
    }


def test_at6_a_role_too_small_to_fit() -> None:
    """A role with fewer than two players with two starts gives no value, and says why."""
    few = [row for row in starts(noisy=False) if row.role != "C" or row.player.endswith("C0")]
    fit = scoreline_fit(few)
    assert not any(slope.name.endswith("_C") for slope in fit.slopes)
    assert any("CONCEDED_VOTE_C" in reason and "two players" in reason for reason in fit.missing)


CLEAR = {"P": (0.10, 0.0), "D": (0.35, 0.10), "C": (0.20, 0.25), "A": (0.15, 0.30)}
"""Values far enough from today's (0, and 0.35 for keepers) to show in every round of 60 players a role."""


def test_at6_held_out_by_round() -> None:
    """Each role's values, fitted without each round in turn, predict that round's ratings better than
    today's: no value for outfield players, 0.35 for keepers."""
    checks = {
        check.name: check for check in check_scoreline(starts(range(1, 9), 60, values=CLEAR), minimum=100)
    }
    for name in ("defenders", "midfielders", "forwards", "keepers"):
        check = checks[name]
        assert [fold.held_out for fold in check.folds] == [f"round {round_}" for round_ in range(1, 9)]
        assert all(fold.after < fold.before for fold in check.folds), name
        assert check.proposed, check.why


def kickoff(round_: int, *, follows_the_score: bool, role: Role = "D") -> list[KickoffVote]:
    """A round's starters of a role before kickoff: their ratings follow either their match's expected goals
    from their club's usual, at the role's values, or today's fixture term."""
    votes = []
    for player in range(12):
        against, usual = 0.8 + (player % 5) * 0.4, 1.3
        p_win, p_loss = 0.6 - (player % 5) * 0.1, 0.15 + (player % 5) * 0.1
        if follows_the_score:
            rating = 6.1 - VALUES[role][0] * (against - usual)
        else:
            rating = 6.1 + 0.3 * (p_win - p_loss)
        votes.append(
            KickoffVote(
                round=round_,
                role=role,
                rating=rating,
                rated=10**6,
                average=6.1,
                p_win=p_win,
                p_loss=p_loss,
                team_xg=usual,
                opponent_xg=against,
                club_scored=usual,
                club_conceded=usual,
                league=usual,
            )
        )
    return votes


def test_at6_before_kickoff_against_today() -> None:
    """Before kickoff, on rounds 7 and 8: when the defenders' ratings follow the expected score, their values
    beat today's term and are proposed; when they follow today's term, they aren't (the owner's amendment of
    2026-12-01: each role on its own)."""
    better = {
        check.name: check
        for check in check_scoreline(
            starts(),
            kickoff=[*kickoff(7, follows_the_score=True), *kickoff(8, follows_the_score=True)],
            minimum=100,
        )
    }["defenders"]
    assert [fold.held_out for fold in better.folds][-2:] == [
        "before kickoff, round 7",
        "before kickoff, round 8",
    ]
    assert better.proposed, better.why
    assert better.why == "it improves wherever it was held out, before kickoff"
    worse = {
        check.name: check
        for check in check_scoreline(
            starts(),
            kickoff=[*kickoff(7, follows_the_score=False), *kickoff(8, follows_the_score=False)],
            minimum=100,
        )
    }["defenders"]
    assert not worse.proposed
    assert worse.why == (
        "it doesn't improve where it wasn't fitted: before kickoff, round 7, before kickoff, round 8"
    )


def test_at6_each_role_before_kickoff_on_its_own() -> None:
    """The defenders' ratings follow the score before kickoff and the midfielders' follow today's term: the
    defenders' values are proposed and the midfielders' aren't, though both pass held out; the forwards and
    keepers, with nothing before kickoff, keep their held-out checks alone."""
    checks = {
        check.name: check
        for check in check_scoreline(
            starts(range(1, 9), 60, values=CLEAR),
            kickoff=[
                *kickoff(8, follows_the_score=True),
                *kickoff(8, follows_the_score=False, role="C"),
                *kickoff(8, follows_the_score=True, role="P"),
            ],
            minimum=100,
        )
    }
    assert set(checks) == {"defenders", "midfielders", "forwards", "keepers"}, "no set any more"
    assert checks["defenders"].proposed, checks["defenders"].why
    assert not checks["midfielders"].proposed
    assert checks["midfielders"].folds[-1].held_out == "before kickoff, round 8"
    assert checks["midfielders"].why == "it doesn't improve where it wasn't fitted: before kickoff, round 8"
    for name in (
        "forwards",
        "keepers",
    ):  # a keeper's vote isn't the outfield one: his kickoff votes don't count
        assert not any(fold.held_out.startswith("before kickoff") for fold in checks[name].folds), name
    assert checks["defenders"].folds[-1].after < 0.002, "the fitted vote drops the fixture term"


def test_at6_before_kickoff_never_fitted_on_its_round() -> None:
    """Round 8's own ratings, made to follow ten times the values, would pull a fit that kept them; the
    check before kickoff on round 8 uses the values fitted without it, which its ratings at the true values
    match."""
    rows = [
        *starts(range(1, 8), 60, values=CLEAR),
        *starts(range(8, 9), 60, values={role: (10 * c, 10 * s) for role, (c, s) in CLEAR.items()}),
    ]
    defenders = {
        check.name: check
        for check in check_scoreline(rows, kickoff=kickoff(8, follows_the_score=True), minimum=100)
    }["defenders"]
    assert defenders.folds[-1].held_out == "before kickoff, round 8"
    assert defenders.folds[-1].after < 0.002


def test_at6_below_the_minimum() -> None:
    """Below 1,500 rated players whose match's score is known, nothing is proposed, and it says how far."""
    checks = check_scoreline(starts(), kickoff=kickoff(8, follows_the_score=True))
    assert all(not check.proposed for check in checks)
    assert all(check.why == f"below its minimum sample: {4 * 12 * 8} of 1500" for check in checks)
