"""mvp-scoreline AT-4 (R3.1): each match's final score and each player's goals, read from the ratings page's
header and marks, stored beside the ratings; a match still being played, or with a score that can't be read,
keeps its ratings."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from pydantic import ValidationError

from fantadamus.contracts.xy.ratings import RatingsPayload
from fantadamus.core.clock import fixed_clock
from fantadamus.domains.facts import read_silver, submit_many
from fantadamus.domains.ratings.silver import MATCH_RATINGS
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.web.collector import ratings_submissions
from fantadamus.web.readers.fco_ratings import read_ratings
from tests.sources_pages import Rated, ratings_page
from tests.xy_harness import CLUBS

HOST = "www.fantacalcio-online.com"
URL = f"https://{HOST}/it/serie-a/2026-2027/voti/11-giornata"
AT = dt.datetime(2026, 11, 10, 8, tzinfo=dt.UTC)

GOAL = ("fantaicon-gol-fatto", "1 Goal Segnato su Azione")
BRACE = ("fantaicon-gol-fatto", "2 Goal Segnati su Azione")
PENALTY = ("fantaicon-rigore-segnato", "1 Rigore Segnato")
WINNER = ("fantaicon-gol-vittoria", "Goal della Vittoria")
ASSIST = ("fantaicon-assist", "1 Assist Intenzionale su Azione")
OWN_GOAL = ("fantaicon-autogol", "Autorete")
CONCEDED_TWO = ("fantaicon-2-goal", "2 Goal Subiti")
CONCEDED_ONE = ("fantaicon-gol-subito", "1 Goal Subito")
CLEAN = ("fantaicon-glove-blue", "Portiere Imbattuto (90 Minuti disputati)")

ALFA = [
    Rated("UNO", "A", "P", marks=(CONCEDED_ONE,)),
    Rated("DUE", "A", "D", marks=(OWN_GOAL,)),
    Rated("TRE", "A", "A", marks=(BRACE, PENALTY, WINNER)),
    Rated("SEI", "A", "C", came_on=20, marks=(GOAL,)),
]
BETA = [
    Rated("OTTO", "B", "P", marks=(CONCEDED_TWO,)),
    Rated("NOVE", "B", "A", marks=(ASSIST, GOAL)),
]


def goals(payload: RatingsPayload) -> dict[str, int | None]:
    return {player.name: player.goals for match in payload.matches for player in match.players}


def test_at4_score_and_goals(tmp_path: Path) -> None:
    """A 4-1 win: the score from the header; a forward's brace and penalty are 3, a substitute's goal 1, and
    a defender's own goal, an assist or a winning-goal mark add nothing. Stored, every row has them."""
    facts = read_ratings(ratings_page(11, [("Alfa", "Beta", ALFA, BETA)], [(4, 1)]), 11)
    [match] = facts.payload.matches
    assert (match.home_goals, match.away_goals) == (4, 1)
    assert goals(facts.payload) == {
        "UNO A.": 0,
        "DUE A.": 0,
        "TRE A.": 3,
        "SEI A.": 1,
        "OTTO B.": 0,
        "NOVE B.": 1,
    }
    assert facts.problems == []
    assert RatingsPayload.__version__ == "1.1.0"
    store = LakeStore(tmp_path / "lake")
    submit_many(
        store,
        MATCH_RATINGS,
        ratings_submissions(facts)[MATCH_RATINGS],
        source_url=URL,
        captured_at=AT,
        allowed_hosts=[HOST],
        clock=fixed_clock(AT),
        submitted_by="fantadamus",
        clubs=CLUBS,
    )
    rows = read_silver(store, MATCH_RATINGS)
    assert {(row.name, row.goals, row.home_goals, row.away_goals) for row in rows} == {
        ("UNO A.", 0, 4, 1),
        ("DUE A.", 0, 4, 1),
        ("TRE A.", 3, 4, 1),
        ("SEI A.", 1, 4, 1),
        ("OTTO B.", 0, 4, 1),
        ("NOVE B.", 1, 4, 1),
    }
    assert {row.club for row in rows} == {CLUBS.key("Alfa"), CLUBS.key("Beta")}


def test_at4_a_match_not_over(tmp_path: Path) -> None:
    """A match still being played has no score and keeps its ratings, without a problem; one over whose
    score can't be read has none either, and says so."""
    page = ratings_page(
        11, [("Alfa", "Beta", ALFA, BETA), ("Gamma", "Delta", ALFA, BETA)], ["live", "unreadable"]
    )
    facts = read_ratings(page, 11)
    assert [(match.home_goals, match.away_goals) for match in facts.payload.matches] == [(None, None)] * 2
    assert all(match.players for match in facts.payload.matches)
    assert facts.problems == ["Gamma v Delta: the page says it's over, but its score can't be read"]


def test_at4_a_keepers_goals_conceded_dont_count() -> None:
    """A keeper's "2 Goal Subiti" carries an icon that reads like a brace, and a clean sheet a mark of its
    own: neither is a goal. A payload read before 1.1.0 still holds, with no score and no goals."""
    keepers = [
        Rated("UNO", "A", "P", marks=(CONCEDED_TWO,)),
        Rated("DUE", "A", "P", came_on=10, marks=(CLEAN,)),
    ]
    facts = read_ratings(ratings_page(11, [("Alfa", "Beta", keepers, BETA)], [(0, 2)]), 11)
    assert goals(facts.payload)["UNO A."] == 0
    assert goals(facts.payload)["DUE A."] == 0
    earlier = RatingsPayload.model_validate(
        {
            "round": 3,
            "matches": [
                {
                    "home": "Alfa",
                    "away": "Beta",
                    "players": [
                        {
                            "club": "Alfa",
                            "name": "UNO A.",
                            "role": "P",
                            "ratings": [{"desk": "Roma", "rating": 6}],
                        }
                    ],
                }
            ],
        }
    )
    [match] = earlier.matches
    assert (match.home_goals, match.away_goals, match.players[0].goals) == (None, None, None)


def test_at4_a_score_needs_both_sides() -> None:
    """A score is both sides' goals, or neither."""
    with pytest.raises(ValidationError, match="both"):
        RatingsPayload.model_validate(
            {"round": 3, "matches": [{"home": "Alfa", "away": "Beta", "home_goals": 1, "players": []}]}
        )
