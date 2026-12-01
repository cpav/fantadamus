"""mvp-scoreline P5 (R3.1): whatever score and marks a page shows, the reader gives them back, and no keeper's
goals-conceded mark ever counts as a goal."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from fantadamus.web.readers.fco_ratings import read_ratings
from tests.sources_pages import Rated, ratings_page

SCORED = {
    "open": ("fantaicon-gol-fatto", "{n} Goal Segnat{o} su Azione"),
    "penalty": ("fantaicon-rigore-segnato", "{n} Rigor{e} Segnat{o}"),
}
NOTHING = [
    ("fantaicon-2-goal", "2 Goal Subiti"),
    ("fantaicon-3-goal", "3 Goal Subiti"),
    ("fantaicon-gol-subito", "1 Goal Subito"),
    ("fantaicon-autogol", "Autorete"),
    ("fantaicon-assist", "1 Assist Intenzionale su Azione"),
    ("fantaicon-ammonizione", "Ammonizione"),
    ("fantaicon-gol-vittoria", "Goal della Vittoria"),
    ("fantaicon-glove-blue", "Portiere Imbattuto (90 Minuti disputati)"),
]


def mark(kind: str, n: int) -> tuple[str, str]:
    icon, title = SCORED[kind]
    return icon, title.format(n=n, o="o" if n == 1 else "i", e="e" if n == 1 else "i")


players = st.lists(
    st.tuples(
        st.sampled_from(["P", "D", "C", "A"]),
        st.integers(0, 3),
        st.integers(0, 2),
        st.lists(st.sampled_from(NOTHING), max_size=3),
    ),
    min_size=1,
    max_size=6,
)


@given(st.integers(0, 9), st.integers(0, 9), players)
def test_p5_marks_read_back(
    home: int, away: int, drawn: list[tuple[str, int, int, list[tuple[str, str]]]]
) -> None:
    rated = []
    for index, (role, open_play, penalties, others) in enumerate(drawn):
        scored = [mark("open", open_play)] if open_play else []
        scored += [mark("penalty", penalties)] if penalties else []
        rated.append(Rated(f"P{index}", "A", role, marks=(*scored, *others)))
    facts = read_ratings(
        ratings_page(11, [("Alfa", "Beta", rated, [Rated("X", "B", "D")])], [(home, away)]), 11
    )
    [match] = facts.payload.matches
    assert (match.home_goals, match.away_goals) == (home, away)
    found = {player.name: player.goals for player in match.players}
    for index, (_, open_play, penalties, _) in enumerate(drawn):
        assert found[f"P{index} A."] == open_play + penalties
