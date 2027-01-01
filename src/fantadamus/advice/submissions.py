"""A submission that another process stores (mvp-submissions design C1): online, the endpoint hands each one
to the collection Lambda, the lake's one writer, and waits for its receipt. On the Mac the tool stores it
itself."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from pydantic import AwareDatetime, BaseModel, ConfigDict, JsonValue

from fantadamus.core.clock import Clock
from fantadamus.core.clubs import Clubs
from fantadamus.core.hashing import canonical_json
from fantadamus.domains.facts import Receipt, submit_once
from fantadamus.domains.registry import SUBMITS
from fantadamus.lake.duckdb_store import LakeStore

_DOMAINS = {spec.tool: spec.domain for spec in SUBMITS}


class Submitted(BaseModel):
    """One call of a submit tool, as it travels to the collector."""

    model_config = ConfigDict(frozen=True)

    tool: str
    payload: JsonValue
    source_url: str
    captured_at: AwareDatetime
    published_at: AwareDatetime | None = None
    submitted_by: str


class Handled(BaseModel):
    """What the collector did with it: a receipt once it's published, or why it was refused."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    receipt: Receipt | None = None
    refused: str | None = None


class NotStoredError(ValueError):
    """A submission that isn't known to be stored; the message tells Claude what to do."""


HandOverTo = Callable[[Submitted], Receipt]
"""Who stores a submission for this application; it raises `ValueError` with the reason when it isn't."""


def store_submitted(
    lake: LakeStore, submitted: Submitted, *, allowed_hosts: Iterable[str], clock: Clock, clubs: Clubs
) -> Handled:
    """Store a submission once, checked as the submit tool checks one on the Mac."""
    try:
        domain = _DOMAINS[submitted.tool]
        receipt = submit_once(
            lake,
            domain,
            domain.contract.model_validate_json(canonical_json(submitted.payload)),
            source_url=submitted.source_url,
            captured_at=submitted.captured_at,
            published_at=submitted.published_at,
            allowed_hosts=allowed_hosts,
            clock=clock,
            submitted_by=submitted.submitted_by,
            clubs=clubs,
        )
    except ValueError as rejection:  # as the tool does: the reason reaches Claude, other errors don't
        return Handled(refused=str(rejection))
    return Handled(receipt=receipt)
