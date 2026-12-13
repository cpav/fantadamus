"""mvp-scoreline task 1.3 (R1.1): the model's inputs carry his club's usual goals against and the league's
average, from the table, for every answer, card, lineup and calibration set."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace
from typing import cast

from fantadamus.advice.advisor import PlayerFacts, model_inputs
from fantadamus.domains.availability.consensus import Availability
from fantadamus.domains.fixtures.silver import FixtureRow
from fantadamus.domains.odds.gold import TeamXg
from fantadamus.domains.players.resolve import KnownPlayer
from fantadamus.domains.season.gold import PenaltyOrder
from fantadamus.domains.season.silver import PlayerSeasonRow, TeamSeasonRow
from fantadamus.engine.outfield import OutfieldInputs


def facts(played: int) -> PlayerFacts:
    form = SimpleNamespace(
        role="D",
        mantra_role=None,
        appearances=10,
        rated_appearances=10,
        average_rating=6.1,
        goals=0,
        assists=1,
        yellow_cards=2,
        penalties_scored=0,
        goals_conceded=None,
    )
    return PlayerFacts(
        player=cast(KnownPlayer, SimpleNamespace(name="Uno", club="alfa")),
        form=cast(PlayerSeasonRow, form),
        table=cast(TeamSeasonRow, SimpleNamespace(goals_for=18, goals_against=12, played=played)),
        order=cast(PenaltyOrder, SimpleNamespace()),
        match=cast(
            FixtureRow,
            SimpleNamespace(home="alfa", away="beta", kickoff_at=dt.datetime(2026, 12, 4, tzinfo=dt.UTC)),
        ),
        present=cast(Availability, SimpleNamespace(p_start=0.9, p_cameo=0.05)),
        xg=cast(TeamXg, SimpleNamespace(home_xg=1.6, away_xg=1.2, p_home_win=0.45, p_away_win=0.28)),
        disagreements=[],
        penalty_share=0.0,
    )


def test_model_inputs_carry_the_clubs_usual() -> None:
    inputs = model_inputs(facts(played=12), 1.35)
    assert isinstance(inputs, OutfieldInputs)
    assert inputs.club_goals_per_match == 1.5
    assert inputs.club_conceded_per_match == 1.0
    assert inputs.league_goals_per_match == 1.35
    assert (inputs.team_xg, inputs.opponent_xg) == (1.6, 1.2)
    unplayed = model_inputs(facts(played=0), 1.35)
    assert isinstance(unplayed, OutfieldInputs)
    assert unplayed.club_conceded_per_match is None, (
        "a table without matches says nothing of his club's usual"
    )
