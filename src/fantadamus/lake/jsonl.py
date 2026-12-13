"""Reading a JSON-lines log: one model per line, in `<YYYY-MM>.jsonl`, the oldest file first, through `Files`.

A file is parsed once while its text is unchanged (mvp-store C6): an answer asks the collection log several
times, and a season of it is thousands of runs. An appended line changes the text, so it's seen."""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any, cast

from pydantic import BaseModel, ValidationError

from fantadamus.lake.months import MONTH, month_of

if TYPE_CHECKING:
    from fantadamus.lake.files import Files

_LOG = logging.getLogger(__name__)
_PARSED: dict[tuple[str, type[BaseModel]], tuple[tuple[int, int], list[Any]]] = {}
"""Each file's lines as parsed, by its name and model, with the length and hash its text had then: the same
text always parses to the same lines, whichever folder it came from."""


def _parse[M: BaseModel](name: str, text: str, model: type[M]) -> list[M]:
    """Every line of the file it can read. A line it can't, half-written or written by a newer version, is
    skipped with a warning naming where it is, never what it says: one bad line mustn't stop every answer."""
    found: list[M] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            found.append(model.model_validate_json(line))
        except ValidationError:
            _LOG.warning("Skipped %s line %d: it can't be read", name, number)
    return found


def _lines[M: BaseModel](files: Files, name: str, model: type[M]) -> list[M]:
    """The file's lines, parsed again only if its text changed since they were kept."""
    text = files.read(name)
    if text is None:
        return []
    mark, key = (len(text), hash(text)), (name, model)
    kept = _PARSED.get(key)
    if kept is not None and kept[0] == mark:
        return cast("list[M]", kept[1])
    found = _parse(name, text, model)
    _PARSED[key] = (mark, found)
    return found


def read_lines[M: BaseModel](files: Files, model: type[M], since: dt.datetime | None = None) -> list[M]:
    """Every line it can read, in order, in a list of its own: the models in it are shared, and never to be
    changed. With `since`, only the files from the month of the day before it on: a line goes to the file of
    the month it began in, and what began late on a month's last day may have gone on after midnight."""
    first = month_of(since - dt.timedelta(days=1)) if since is not None else None
    found: list[M] = []
    for name in files.list(""):
        stem = name.removesuffix(".jsonl")
        if name.endswith(".jsonl") and (first is None or not MONTH.fullmatch(stem) or stem >= first):
            found.extend(_lines(files, name, model))
    return found
