"""mvp-app R1 (design C1): private files through one interface, and the JSON file and the log built on it."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from pydantic import BaseModel

from fantadamus.lake.files import JsonFile, JsonlLog, LocalFiles


class Note(BaseModel):
    at: dt.datetime
    text: str


def _at(month: int, day: int = 1) -> dt.datetime:
    return dt.datetime(2026, month, day, 12, tzinfo=dt.UTC)


def test_a_missing_file_reads_as_none_and_a_missing_folder_lists_nothing(tmp_path: Path) -> None:
    files = LocalFiles(tmp_path / "home")
    assert files.read("league/owner.json") is None
    assert files.list("league") == []


def test_write_replaces_the_whole_file_and_makes_its_folder(tmp_path: Path) -> None:
    files = LocalFiles(tmp_path)
    files.write("league/owner.json", "first\n")
    files.write("league/owner.json", "second\n")
    assert files.read("league/owner.json") == "second\n"
    assert files.list("league") == ["owner.json"]  # no temporary file left behind


def test_append_adds_one_line_each(tmp_path: Path) -> None:
    files = LocalFiles(tmp_path)
    files.append("log/2026-12.jsonl", "one")
    files.append("log/2026-12.jsonl", "two")
    assert files.read("log/2026-12.jsonl") == "one\ntwo\n"


def test_list_gives_the_folders_files_sorted(tmp_path: Path) -> None:
    files = LocalFiles(tmp_path)
    for name in ("b.json", "a.json", "sub/c.json"):
        files.write(name, "x")
    assert files.list("") == ["a.json", "b.json"]


@pytest.mark.parametrize("path", ["../outside.json", "/etc/passwd", "league/../../x"])
def test_a_path_cant_leave_the_folder(tmp_path: Path, path: str) -> None:
    with pytest.raises(ValueError, match="stays inside"):
        LocalFiles(tmp_path / "home").write(path, "x")


def test_an_interrupted_write_leaves_the_old_file_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = LocalFiles(tmp_path)
    files.write("rules.json", "old\n")

    def broken(self: Path, target: Path) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", broken)
    with pytest.raises(OSError, match="disk full"):
        files.write("rules.json", "new\n")
    monkeypatch.undo()
    assert files.read("rules.json") == "old\n"


def test_a_json_file_keeps_its_model(tmp_path: Path) -> None:
    note = JsonFile(LocalFiles(tmp_path), "note.json", Note)
    assert note.load() is None
    note.save(Note(at=_at(3), text="hello"))
    assert note.load() == Note(at=_at(3), text="hello")
    # Indented and ending with a newline, as the stores wrote it.
    assert (tmp_path / "note.json").read_text(encoding="utf-8").endswith("}\n")


def test_a_log_files_each_line_by_its_month(tmp_path: Path) -> None:
    log = JsonlLog(LocalFiles(tmp_path), Note, lambda note: note.at)
    assert log.append(Note(at=_at(11, 30), text="a")) == "2026-11.jsonl"
    log.append(Note(at=_at(12, 2), text="b"))
    log.append(Note(at=_at(12, 3), text="c"))
    assert [note.text for note in log.read()] == ["a", "b", "c"]
    # From the month of the day before `since` on.
    assert [note.text for note in log.read(since=_at(12, 10))] == ["b", "c"]
    assert [note.text for note in log.read(since=_at(12, 1))] == ["a", "b", "c"]


def test_a_log_skips_a_line_it_cant_read(tmp_path: Path) -> None:
    files = LocalFiles(tmp_path)
    log = JsonlLog(files, Note, lambda note: note.at)
    log.append(Note(at=_at(12), text="kept"))
    files.append("2026-12.jsonl", '{"half": ')
    assert [note.text for note in log.read()] == ["kept"]


def test_a_log_sees_a_line_appended_after_it_was_read(tmp_path: Path) -> None:
    log = JsonlLog(LocalFiles(tmp_path), Note, lambda note: note.at)
    log.append(Note(at=_at(12), text="a"))
    assert len(log.read()) == 1
    log.append(Note(at=_at(12), text="b"))
    assert [note.text for note in log.read()] == ["a", "b"]
