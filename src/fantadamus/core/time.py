"""Rome's time zone and the month names, written once (mvp-app R7.1)."""

from __future__ import annotations

from zoneinfo import ZoneInfo

ROME = ZoneInfo("Europe/Rome")
"""Kickoffs and deadlines are shown in Rome's time, and the Italian pages write theirs in it (tech.md)."""
MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
"""In English whatever the machine's locale: the answers are, and so are Wikipedia's pages."""
MESI = (
    "gennaio",
    "febbraio",
    "marzo",
    "aprile",
    "maggio",
    "giugno",
    "luglio",
    "agosto",
    "settembre",
    "ottobre",
    "novembre",
    "dicembre",
)
"""In Italian, as the Italian pages write them."""
