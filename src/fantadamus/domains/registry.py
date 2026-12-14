"""Every fact and every page, once (mvp-app design C7; R5.1).

A fact is one kind of information the tools read or are given; a page is one page the collector reads, which
carries one or more facts. The freshness targets, the schedule's cadences, the collector's pages and the facts
the `collect` tool and the command line offer all come from these two tables; a new page is its contract, its
reader, its entries here and its line in the reading list.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any, Literal

from fantadamus.domains.availability.silver import (
    INJURIES,
    LINEUP_VIEWS,
    OFFICIAL_LINEUPS,
    OUTLET_VIEWS,
    SUSPENSIONS,
)
from fantadamus.domains.facts import Domain
from fantadamus.domains.fixtures.silver import FIXTURES, OTHER_FIXTURES
from fantadamus.domains.odds.silver import ODDS
from fantadamus.domains.ratings.silver import MATCH_RATINGS
from fantadamus.domains.season.silver import PENALTY_TAKERS, PLAYER_SEASONS, TEAM_SEASONS

_HOUR = dt.timedelta(hours=1)

PageKind = Literal[
    "round",
    "statistics",
    "finished_round",
    "takers",
    "table",
    "other_fixtures",
    "injuries",
    "suspensions",
    "ratings",
]
"""A kind of page, as the collection log names it; `PAGES` lists the same kinds, which a test keeps."""


@dataclass(frozen=True)
class Cadence:
    """When the schedule reads a fact again (mvp-collect C7; mvp-sources R7.2): each interval applies in its
    own situation, and a fact has only those it needs."""

    always: dt.timedelta | None = None
    """Whatever the matches."""
    match_week: dt.timedelta | None = None
    """Instead, when one of the fact's own matches is in the coming week."""
    near_round: dt.timedelta | None = None
    """Instead, in the 48 hours before the round's first kickoff."""
    morning_after: dt.timedelta | None = None
    """Once a round, this long after its last kickoff."""
    window: dt.timedelta | None = None
    """How long before a match it's read for that match at all."""
    every: dt.timedelta | None = None
    """How often within the window."""
    last_day: dt.timedelta | None = None
    """How often within the last day before the match."""


@dataclass(frozen=True)
class FactSpec:
    name: str
    page: PageKind
    """The page the collector reads it from."""
    cadence: Cadence
    fresh_hours: float | None = None
    """How long it counts for an answer, if an answer asks for it (R7.3)."""
    near_match_hours: float | None = None
    """The tighter target within a day of the match."""


FACTS: tuple[FactSpec, ...] = (
    FactSpec("fixtures", "round", Cadence(always=24 * _HOUR), fresh_hours=7 * 24),
    FactSpec(
        "probable_lineups",
        "round",
        Cadence(window=72 * _HOUR, every=12 * _HOUR, last_day=3 * _HOUR),
        fresh_hours=12,
        near_match_hours=3,
    ),
    FactSpec(
        "official_lineups", "round", Cadence(window=dt.timedelta(minutes=75), every=dt.timedelta(minutes=15))
    ),
    FactSpec(
        "match_odds",
        "round",
        Cadence(window=72 * _HOUR, every=24 * _HOUR, last_day=3 * _HOUR),
        fresh_hours=24,
        near_match_hours=6,
    ),
    # A round's ratings count before the next round (mvp-roles R1.4).
    FactSpec("player_season", "statistics", Cadence(always=24 * _HOUR), fresh_hours=48),
    # Read daily, so that a change is noticed (mvp-lineup R10.3).
    FactSpec("penalty_takers", "takers", Cadence(always=24 * _HOUR), fresh_hours=48),
    FactSpec("team_season", "table", Cadence(always=24 * _HOUR), fresh_hours=7 * 24),
    # The new sources' (mvp-sources R7.1): tighter near a match, when a midweek kickoff may have moved or a
    # player's return changed.
    FactSpec(
        "other_fixtures",
        "other_fixtures",
        Cadence(always=7 * 24 * _HOUR, match_week=24 * _HOUR),
        fresh_hours=7 * 24,
        near_match_hours=24,
    ),
    FactSpec(
        "injuries",
        "injuries",
        Cadence(always=24 * _HOUR, near_round=12 * _HOUR),
        fresh_hours=24,
        near_match_hours=12,
    ),
    FactSpec(
        "suspensions",
        "suspensions",
        Cadence(always=24 * _HOUR, near_round=12 * _HOUR),
        fresh_hours=24,
        near_match_hours=12,
    ),
    FactSpec("match_ratings", "ratings", Cadence(morning_after=12 * _HOUR)),
)
"""In the order the collector, the `collect` tool and the schedule list them."""


@dataclass(frozen=True)
class PageSpec:
    kind: PageKind
    name: str | None
    """For people, in the `collect` tool's description (mvp-fixes R2.1); None for a page only read to score a
    round."""
    on_demand_every: dt.timedelta
    """The shortest interval of its facts: how soon an answer may ask for it again."""
    refreshed: bool = False
    """Read by a run that names no fact; the other pages keep to their own cadence (ADR-0007)."""
    carries: PageKind | None = None
    """Another kind's facts, when it carries the same: a finished round's page is the round page."""


PAGES: tuple[PageSpec, ...] = (
    PageSpec(
        "round",
        "Fantacalcio-Online's round page (the fixtures, four outlets' chances of starting, the official "
        "lineups once out, and the odds)",
        dt.timedelta(minutes=15),
        refreshed=True,
    ),
    PageSpec(
        "statistics",
        "Fantacalcio.it's statistics page (every player's season figures)",
        24 * _HOUR,
        refreshed=True,
    ),
    PageSpec("finished_round", None, dt.timedelta(minutes=15), carries="round"),
    PageSpec("takers", "Fantacalcio.it's penalty-takers page", 24 * _HOUR, refreshed=True),
    PageSpec("table", "Fantacalcio.it's table", 24 * _HOUR, refreshed=True),
    PageSpec(
        "other_fixtures",
        "Wikipedia's pages of the Champions, Europa and Conference Leagues and the Coppa Italia",
        24 * _HOUR,
    ),
    PageSpec("injuries", "Fantacalcio.it's injured players page", 12 * _HOUR),
    PageSpec("ratings", "Fantacalcio-Online's ratings of the round just played", 12 * _HOUR),
    PageSpec("suspensions", "Fantacalcio.it's suspended players page", 12 * _HOUR),
)
"""In the order a run reads them, which its report keeps; `PageKind` lists the same kinds."""


def facts_of(kind: PageKind) -> tuple[str, ...]:
    """The facts a kind of page carries, in `FACTS`' order."""
    spec = next(page for page in PAGES if page.kind == kind)
    carried = spec.carries or kind
    return tuple(fact.name for fact in FACTS if fact.page == carried)


FACT_NAMES: tuple[str, ...] = tuple(fact.name for fact in FACTS)
FRESH_FOR_HOURS: dict[str, float] = {
    fact.name: fact.fresh_hours for fact in FACTS if fact.fresh_hours is not None
}
FRESH_NEAR_MATCH_HOURS: dict[str, float] = {
    fact.name: fact.near_match_hours for fact in FACTS if fact.near_match_hours is not None
}


@dataclass(frozen=True)
class SubmitSpec:
    """One submit tool, through which Claude gives a fact the collector couldn't read (ADR-0005)."""

    tool: str
    fact: str
    domain: Domain[Any, Any]
    """Its payload is the domain's contract."""
    description: str


PROVENANCE = (
    "`source_url` is the page you read, which must be on the reading list; `captured_at` is when you read it "
    "and `published_at` when the page was published, if it says, both with a time zone. Write names as the "
    "page writes them. A rejected submission stores nothing and the error says why."
)

SUBMITS: tuple[SubmitSpec, ...] = (
    SubmitSpec(
        "submit_fixtures",
        "fixtures",
        FIXTURES,
        "Submit one round's matches and kickoff times from Fantacalcio.it's Serie A calendar "
        "(or Wikipedia's season page). Pages show Italian time: give each kickoff with its offset, +01:00 in "
        'winter and +02:00 in summer. Shape: {"round": 10, "matches": [{"home": "Milan", '
        '"away": "Inter", "kickoff_at": "2026-10-31T20:45:00+01:00"}, ...]}. ' + PROVENANCE,
    ),
    SubmitSpec(
        "submit_other_fixtures",
        "other_fixtures",
        OTHER_FIXTURES,
        "Submit one competition's matches from its Wikipedia page: the Champions League's, "
        "Europa League's or Conference League's, or the Coppa Italia's. Give every match with a fixed date, "
        "a kickoff and both clubs; leave out one still waiting for a draw. Kickoffs are in Italian time: "
        'give each with its offset. Shape: {"competition": "Champions League", "matches": [{"home": "Inter", '
        '"away": "Ajax", "kickoff_at": "2026-09-16T21:00:00+02:00"}, ...]}. ' + PROVENANCE,
    ),
    SubmitSpec(
        "submit_injuries",
        "injuries",
        INJURIES,
        "Submit the whole of Fantacalcio.it's injured page at once (only the newest submission "
        "counts): each club's injured players. For each, read "
        "his sentence into: the kind (muscle, knock, fracture, ligament, surgery, illness, 'national team' "
        "for an injury with his national team, else other), the body part where it says (thigh, calf, knee, "
        "ankle, adductor, hamstring, foot, shoulder, back, other), and when he's back: a window, as "
        "back_from and back_until ('dalla fine di novembre' is the 21st to the 30th), or to_be_assessed for "
        "'da valutare'. Leave out what the sentence doesn't say; never copy the sentence. Shape: "
        '{"clubs": [{"club": "Inter", "players": [{"name": "Rossi", "kind": "muscle", "body_part": '
        '"hamstring", "back_from": "2026-11-21", "back_until": "2026-11-30"}]}, ...]}. ' + PROVENANCE,
    ),
    SubmitSpec(
        "submit_suspensions",
        "suspensions",
        SUSPENSIONS,
        "Submit the whole page at once (only the newest submission counts): each club's banned "
        "players, with the rounds they miss where the page names them, "
        "and those one booking from a ban (diffidati), from Fantacalcio.it's squalificati-e-diffidati page. "
        'Shape: {"clubs": [{"club": "Inter", "banned": [{"name": "Rossi", "rounds": [12]}], "one_booking": '
        '["Bianchi"]}, ...]}. ' + PROVENANCE,
    ),
    SubmitSpec(
        "submit_ratings",
        "match_ratings",
        MATCH_RATINGS,
        "Submit a round's ratings from Fantacalcio-Online's round ratings page: for each match, "
        "each player who played with his club, role, whether he came on, his minutes where the page says, "
        "and each desk's base rating without bonuses (Fantacalcio.it, Roma, Torino): a number, or null for "
        '\'s.v.\'; leave out a desk that shows a dash. Shape: {"round": 11, "matches": [{"home": '
        '"Inter", "away": "Milan", "players": [{"club": "Inter", "name": "ROSSI M.", "role": "D", '
        '"ratings": [{"desk": "Fantacalcio.it", "rating": 6.5}]}]}]}. ' + PROVENANCE,
    ),
    SubmitSpec(
        "submit_player_season",
        "player_season",
        PLAYER_SEASONS,
        "Submit a player's Serie A season so far from his Fantacalcio.it profile: appearances, "
        "rated appearances, media voto, goals, assists, yellow cards, penalties and roles. " + PROVENANCE,
    ),
    SubmitSpec(
        "submit_team_season",
        "team_season",
        TEAM_SEASONS,
        "Submit the Serie A table from Fantacalcio.it's classifica (or Wikipedia's season page): "
        "each club's matches played and goals for and against, and its wins, draws and losses (V, P, S) when "
        'the page shows them. Shape: {"teams": [{"club": "Inter", "played": 9, "goals_for": 25, '
        '"goals_against": 10, "wins": 8, "draws": 1, "losses": 0}, ...]}. ' + PROVENANCE,
    ),
    SubmitSpec(
        "submit_penalty_takers",
        "penalty_takers",
        PENALTY_TAKERS,
        "Submit each club's penalty takers, first choice first, from Fantacalcio.it's "
        'rigoristi page. Shape: {"clubs": [{"club": "Inter", "takers": [first choice, second, '
        "...]}, ...]}. " + PROVENANCE,
    ),
    SubmitSpec(
        "submit_probable_lineups",
        "probable_lineups",
        LINEUP_VIEWS,
        "Submit one outlet's probable lineups for one match, from Fantacalcio.it's probabili "
        "formazioni, Fantacalcio-Online's or SOS Fanta's page: each team's 11 expected starters, the "
        "ballottaggi with their percentages, the bench and the unavailable players. Submit each outlet "
        'separately, naming it in `outlet`. Shape: {"outlet": "Fantacalcio.it", "home": "Milan", '
        '"away": "Inter", "home_team": {"starters": [the 11 names], "ballottaggi": [{"players": '
        '[{"name": "A", "percent": 60}, {"name": "B", "percent": 40}]}], "bench": [names], '
        '"unavailable": [names]}, "away_team": {the same}}. A percentage next to a starter is his '
        "ballottaggio share: keep him among the 11 and add the ballottaggio with the rival the page names. "
        + PROVENANCE,
    ),
    SubmitSpec(
        "submit_official_lineup",
        "official_lineups",
        OFFICIAL_LINEUPS,
        "Submit the official lineups of one match, from Fantacalcio.it's or SOS Fanta's "
        "formazioni ufficiali article, out about an hour before kickoff: both teams' starters and "
        'benches. Shape: {"home": "Milan", "away": "Inter", "home_team": {"starters": '
        '[the 11 names], "bench": [names]}, "away_team": {the same}}. ' + PROVENANCE,
    ),
    SubmitSpec(
        "submit_match_odds",
        "match_odds",
        ODDS,
        "Submit one bookmaker's decimal odds for one match from a betting preview "
        "(livetipsportal, Jamma): 1X2 and, if shown, over/under 2.5 and goal/no goal. " + PROVENANCE,
    ),
    SubmitSpec(
        "submit_outlet_lineup",
        "probable_lineups",
        OUTLET_VIEWS,
        "Submit one outlet's chance of starting for each player of one match, as a page shows "
        "it, e.g. Fantacalcio-Online's round page with Fantacalcio.it, Gazzetta, SOS Fanta and Sky side by "
        'side: submit each outlet separately, never the page\'s own average. Shape: {"outlet": "Gazzetta", '
        '"home": "Milan", "away": "Inter", "home_team": {"players": [{"name": "A", "role": "A", "percent": '
        '90}, ...], "unavailable": [names]}, "away_team": {the same}}. ' + PROVENANCE,
    ),
)
"""In the order the tools are registered."""
