"""Readers: code that turns one specific page into facts (mvp-collect design C3.1). Each page Fantadamus
reads itself has one: Fantacalcio-Online's round page (`fco`) and ratings page (`fco_ratings`);
Fantacalcio.it's statistics (`fcit_stats`), table (`fcit_table`), penalty takers (`fcit_takers`), and
injured and suspended pages (`fcit_unavailable`, with `injury_rules`); and Wikipedia's fixture pages
(`wiki_fixtures`). When one of them can't be used, Claude reads the page through `read_page` and submits
its facts (C3.2)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from pydantic import ValidationError

from fantadamus.domains.facts import Domain, Submission
from fantadamus.web.html import Element

Submissions = dict[Domain[Any, Any], list[Submission[Any]]]
"""Each kind of fact a page gave, ready to store."""


class Read(Protocol):
    """What every reader gives (mvp-app R5.2): the facts it found, ready to store, and what it left out."""

    @property
    def problems(self) -> list[str]: ...

    def submissions(self) -> Submissions: ...


class UnreadablePageError(Exception):
    """The page lacks what the reader relies on, so nothing from it may be stored (R3.4)."""


def page_title(tree: Element) -> str:
    """The page's title, or nothing: each reader checks it's the page it knows (mvp-app R7.1)."""
    found = tree.find("title")
    return found.text() if found is not None else ""


def first_problem(error: ValueError) -> str:
    """What a contract or a reading rule says is wrong: a contract's first message, or the rule's own."""
    return error.errors()[0]["msg"] if isinstance(error, ValidationError) else str(error)


def whole[P](build: Callable[[], P], what: str) -> P:
    """The page's payload; if its parts don't hold together, `UnreadablePageError` saying `what` and why."""
    try:
        return build()
    except ValidationError as error:
        raise UnreadablePageError(f"{what}: {first_problem(error)}") from error
