"""Readers: code that turns one specific page into facts (mvp-collect design C3.1). Each page Fantadamus
reads itself has one: Fantacalcio-Online's round page (`fco`) and ratings page (`fco_ratings`);
Fantacalcio.it's statistics (`fcit_stats`), table (`fcit_table`), penalty takers (`fcit_takers`), and
injured and suspended pages (`fcit_unavailable`, with `injury_rules`); and Wikipedia's fixture pages
(`wiki_fixtures`). When one of them can't be used, Claude reads the page through `read_page` and submits
its facts (C3.2)."""

from __future__ import annotations

from typing import Any, Protocol

from fantadamus.domains.facts import Domain, Submission

Submissions = dict[Domain[Any, Any], list[Submission[Any]]]
"""Each kind of fact a page gave, ready to store."""


class Read(Protocol):
    """What every reader gives (mvp-app R5.2): the facts it found, ready to store, and what it left out."""

    @property
    def problems(self) -> list[str]: ...

    def submissions(self) -> Submissions: ...


class UnreadablePageError(Exception):
    """The page lacks what the reader relies on, so nothing from it may be stored (R3.4)."""
