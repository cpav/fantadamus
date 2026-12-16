"""mvp-online R5.1, R5.2 (design C5; ADR-0010): the sites read from AWS are the approved ones the owner names,
by their approved domain or by a host under it, as the probe reads them. A name that matches no approved site
is read nowhere, and `make deploy` refuses it."""

from __future__ import annotations

from fantadamus.web.sites import sites, unapproved

APPROVED = ("fantacalcio.it", "fantacalcio-online.com", "en.wikipedia.org")


def test_a_host_under_an_approved_domain_is_read() -> None:
    named = {"FANTADAMUS_READ_FROM_AWS": "www.fantacalcio-online.com, www.fantacalcio.it,en.wikipedia.org"}
    assert set(sites(named, APPROVED)) == {
        "www.fantacalcio-online.com",
        "www.fantacalcio.it",
        "en.wikipedia.org",
    }


def test_an_approved_domain_named_whole_is_read() -> None:
    assert sites({"FANTADAMUS_READ_FROM_AWS": "fantacalcio-online.com"}, APPROVED) == (
        "fantacalcio-online.com",
    )


def test_nothing_is_read_from_aws_until_a_site_is_named() -> None:
    assert sites({}, APPROVED) == ()
    assert sites({"FANTADAMUS_READ_FROM_AWS": ""}, APPROVED) == ()


def test_a_name_that_matches_no_approved_site_is_read_nowhere_and_reported() -> None:
    named = {
        "FANTADAMUS_READ_FROM_AWS": "www.fantacalcio.it,www.example.com,evilfantacalcio.it,wikipedia.org"
    }
    assert sites(named, APPROVED) == ("www.fantacalcio.it",)
    assert unapproved(named, APPROVED) == ["evilfantacalcio.it", "wikipedia.org", "www.example.com"]
