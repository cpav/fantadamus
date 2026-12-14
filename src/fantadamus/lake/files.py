"""Private files through one interface: read, write atomically, append a line, list a folder (mvp-app design
C1).

Every private file (the league's rules, squads and fielded lineups, the logs, the calibration store, the
robots cache) is read and written here, and nowhere else. `LocalFiles` keeps them under a folder on disk; the
online server's version keeps them on S3 with the same four operations. `JsonFile` and `JsonlLog` are what the
stores are built from: one model in one file, and one model a line in a file for each month."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Protocol

from pydantic import BaseModel

from fantadamus.core.files import temporary_beside
from fantadamus.lake.jsonl import read_lines


class ConflictError(RuntimeError):
    """Another writer changed the file since it was read: read it again and redo the change (mvp-online
    R3.2)."""


UPDATE_TRIES = 5


class Files(Protocol):
    def read(self, path: str) -> str | None:
        """The file's text, or None when it isn't there."""
        ...

    def write(self, path: str, text: str) -> None:
        """Replace the file's text whole: a write that fails leaves the old text."""
        ...

    def append(self, path: str, line: str) -> None:
        """Add one line, with its newline."""
        ...

    def list(self, folder: str) -> list[str]:
        """The folder's file names, sorted; none when it isn't there."""
        ...


class LocalFiles:
    """Files under one folder on disk. Paths are relative, with `/`, and can't leave the folder."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def _at(self, path: str) -> Path:
        relative = PurePosixPath(path)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"a private file's path stays inside its folder, got {path!r}")
        return self.root.joinpath(*relative.parts)

    def read(self, path: str) -> str | None:
        try:
            return self._at(path).read_text(encoding="utf-8", errors="replace")  # a bad byte costs its line
        except FileNotFoundError:
            return None

    def write(self, path: str, text: str) -> None:
        target = self._at(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = temporary_beside(target)
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(target)

    def append(self, path: str, line: str) -> None:
        target = self._at(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as file:
            file.write(line + "\n")

    def list(self, folder: str) -> list[str]:
        where = self._at(folder) if folder else self.root
        if not where.is_dir():
            return []
        names = (item.name for item in where.iterdir() if item.is_file())
        return sorted(name for name in names if not name.startswith("."))


def update(files: Files, path: str, change: Callable[[str | None], str]) -> str:
    """Read the file, change it and write it back; if another writer got there first, read it again and redo
    the change, up to five times (mvp-online R3.2). On disk a write never conflicts."""
    for attempt in range(UPDATE_TRIES):
        new = change(files.read(path))
        try:
            files.write(path, new)
            return new
        except ConflictError:
            if attempt == UPDATE_TRIES - 1:
                raise
    raise AssertionError("unreachable")  # the loop returns or raises


def files_at(where: Path | Files) -> Files:
    """A store's files: a folder on disk, or the files it was given."""
    return LocalFiles(where) if isinstance(where, Path) else where


class JsonFile[M: BaseModel]:
    """One model in one file, indented, ending with a newline."""

    def __init__(self, files: Files, path: str, model: type[M]) -> None:
        self.files, self.path, self.model = files, path, model

    def load(self) -> M | None:
        text = self.files.read(self.path)
        return None if text is None else self.model.model_validate_json(text)

    def save(self, value: M) -> None:
        self.files.write(self.path, value.model_dump_json(indent=2) + "\n")


class JsonlLog[M: BaseModel]:
    """One model a line, in `<YYYY-MM>.jsonl` by the month of the model's own time, read by `lake.jsonl`."""

    def __init__(self, files: Files, model: type[M], when: Callable[[M], dt.datetime]) -> None:
        self.files, self.model, self.when = files, model, when

    def append(self, item: M) -> str:
        """Add the line to its month's file, and give that file's name."""
        name = f"{self.when(item):%Y-%m}.jsonl"
        self.files.append(name, item.model_dump_json())
        return name

    def read(self, since: dt.datetime | None = None) -> list[M]:
        return read_lines(self.files, self.model, since)
