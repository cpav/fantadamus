"""The property layer's guard (mvp-gate R3.4, design C3): a property test that writes, makes a folder or
starts a process, or asks for a temporary folder, fails unless it is marked `disk_bound`.

Python's audit hooks report each such operation as it happens; reading is never stopped, so imports, saved
pages and configuration work as they do. The Hypothesis database and Python's own bytecode cache are let
through. The hook is installed once per process and acts only while an unmarked property test runs, and only
on its thread, as pytest-socket blocks the network for this layer."""

from __future__ import annotations

import contextlib
import os
import sys
import threading
from collections.abc import Iterator
from pathlib import PurePath

import pytest

WRITING = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
CHANGES = frozenset(
    {
        "os.mkdir",
        "os.rename",
        "os.remove",
        "os.rmdir",
        "os.link",
        "os.symlink",
        "os.truncate",
        "shutil.copyfile",
        "shutil.copytree",
        "shutil.move",
        "shutil.rmtree",
    }
)
PROCESSES = frozenset({"subprocess.Popen", "os.system", "os.posix_spawn", "os.spawn", "os.exec", "os.fork"})
WATCHED = CHANGES | PROCESSES | {"open"}
LET_THROUGH = (".hypothesis", "__pycache__")
TEMPORARY_FOLDERS = frozenset({"tmp_path", "tmp_path_factory", "tmpdir", "tmpdir_factory"})
MARK = "a property test that reaches the disk is marked `disk_bound` (mvp-gate R3.4)"


class ReachedTheDisk(BaseException):
    """An unmarked property test wrote, made a folder or started a process. Not an `Exception`, so that a
    test's own `except Exception` can't hide it."""


_running: list[tuple[str, int]] = []
"""The unmarked property test now running, and the thread it runs on: only that thread is guarded, so that
another thread of the worker, such as the one waiting for the timing process, can still write."""
_installed: list[bool] = []


def reaches(event: str, args: tuple[object, ...]) -> str | None:
    """What an audited operation writes, changes or starts, or None when it only reads."""
    if event == "open":
        path, mode, flags = args
        if isinstance(path, int):
            return None  # `os.fdopen` creates nothing: the file was judged by its path when it was made
        writes = (
            any(c in mode for c in "wax+")
            if isinstance(mode, str)
            else isinstance(flags, int) and bool(flags & WRITING)
        )
        return _name(path) if writes else None
    if event in CHANGES:
        return _name(args[0])
    if event in PROCESSES:
        return "a process"
    return None


def blocked(event: str, args: tuple[object, ...]) -> str | None:
    """What the guard stops in an unmarked property test: anything `reaches` names, outside the let-through
    folders."""
    if event not in WATCHED:
        return None
    target = reaches(event, args)
    if target is None or any(part in LET_THROUGH for part in PurePath(target).parts):
        return None
    return target


def _asked(item: pytest.Item) -> set[str]:
    """The temporary folders a test asks for, itself or through its own fixtures. Not the session's autouse
    fixtures, which every test inherits (the timing process keeps its folder with `tmp_path_factory`)."""
    info = getattr(item, "_fixtureinfo", None)
    if info is None:
        return set()
    seen: set[str] = set()
    todo = list(info.argnames)
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            for definition in info.name2fixturedefs.get(name, ()):
                todo.extend(definition.argnames)
    return seen & TEMPORARY_FOLDERS


def _name(value: object) -> str:
    return os.fsdecode(value) if isinstance(value, str | bytes | os.PathLike) else repr(value)


def _hook(event: str, args: tuple[object, ...]) -> None:
    if not _running or _running[-1][1] != threading.get_ident():
        return
    target = blocked(event, args)
    if target is None:
        return
    node, _ = _running.pop()  # one offence is enough: the test's own clean-up may write after it
    raise ReachedTheDisk(f"{node} reached the disk ({event}: {target}): {MARK}")


def install() -> None:
    """Install the audit hook once in this process; it can't be removed, and acts only inside `pure`."""
    if not _installed:
        sys.addaudithook(_hook)
        _installed.append(True)


@contextlib.contextmanager
def pure(item: pytest.Item) -> Iterator[None]:
    """Guard one test: a marked one runs as it is; an unmarked one may not ask for a temporary folder, and
    fails if it writes, makes a folder or starts a process."""
    if item.get_closest_marker("disk") is not None:
        yield
        return
    asked = _asked(item)
    if asked:
        pytest.fail(f"{item.nodeid} asks for {', '.join(sorted(asked))}: {MARK}", pytrace=False)
    guarded = (item.nodeid, threading.get_ident())
    _running.append(guarded)
    try:
        yield
    finally:
        if _running and _running[-1] == guarded:
            _running.pop()
