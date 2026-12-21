"""Private files kept in a dict, for tests that shouldn't reach the disk (`lake/files.py`'s `Files`)."""

from __future__ import annotations


class MemoryFiles:
    """Files by path, in memory. `list` gives one folder's file names, as `LocalFiles` does."""

    def __init__(self) -> None:
        self.texts: dict[str, str] = {}

    def read(self, path: str) -> str | None:
        return self.texts.get(path)

    def write(self, path: str, text: str) -> None:
        self.texts[path] = text

    def append(self, path: str, line: str) -> None:
        self.texts[path] = self.texts.get(path, "") + line + "\n"

    def list(self, folder: str) -> list[str]:
        prefix = f"{folder}/" if folder else ""
        inside = (path.removeprefix(prefix) for path in self.texts if path.startswith(prefix))
        return sorted(name for name in inside if "/" not in name)
