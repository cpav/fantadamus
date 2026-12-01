"""Readers: code that turns one specific page into facts (mvp-collect design C3.1). Each page Fantadamus
reads itself has one: Fantacalcio-Online's round page (`fco`) and ratings page (`fco_ratings`);
Fantacalcio.it's statistics (`fcit_stats`), table (`fcit_table`), penalty takers (`fcit_takers`), and
injured and suspended pages (`fcit_unavailable`, with `injury_rules`); and Wikipedia's fixture pages
(`wiki_fixtures`). When one of them can't be used, Claude reads the page through `read_page` and submits
its facts (C3.2)."""

from __future__ import annotations


class UnreadablePageError(Exception):
    """The page lacks what the reader relies on, so nothing from it may be stored (R3.4)."""
