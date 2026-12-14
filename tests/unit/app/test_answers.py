"""mvp-app R8.1 (design C12): the answers' comparison, on synthetic answers. It gives counts and the first
differing field's path, never a value, and allows only the renames it is told."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts.tools import answers


def _write(path: Path, items: list[dict[str, object]]) -> Path:
    path.write_text(json.dumps(items), encoding="utf-8")
    return path


def _answer(key: str, text: object) -> dict[str, object]:
    return {"key": key, "tool": key.split(" ")[0], "answer": text}


def test_identical_answers_are_counted(tmp_path: Path) -> None:
    items = [_answer("player_outlook A", {"x": 1}), _answer("round_overview", {"y": [1, 2]})]
    result = answers.compare(_write(tmp_path / "a.json", items), _write(tmp_path / "b.json", items))
    assert (result.total, result.identical, result.differences) == (2, 2, [])


def test_a_difference_names_its_tool_and_path_not_its_value(tmp_path: Path) -> None:
    before = [_answer("match_card X", {"card": {"players": [{"p": 0.31}, {"p": 0.2}]}})]
    after = [_answer("match_card X", {"card": {"players": [{"p": 0.31}, {"p": 0.25}]}})]
    result = answers.compare(_write(tmp_path / "a.json", before), _write(tmp_path / "b.json", after))
    assert result.differences == ["match_card: card.players[1].p"]
    assert "0.25" not in answers.summary(result)


def test_a_missing_or_new_answer_is_a_difference(tmp_path: Path) -> None:
    before = [_answer("best_lineup mine", {"a": 1}), _answer("player_outlook B", {"a": 1})]
    after = [_answer("best_lineup mine", {"a": 1}), _answer("player_outlook C", {"a": 1})]
    result = answers.compare(_write(tmp_path / "a.json", before), _write(tmp_path / "b.json", after))
    assert result.differences == ["player_outlook: only before", "player_outlook: only after"]


def test_a_rename_it_is_told_is_allowed(tmp_path: Path) -> None:
    before = [_answer("match_card X", {"scorers": [{"p_scores": 0.4}]})]
    after = [_answer("match_card X", {"scorers": [{"p_scores_in_match": 0.4}]})]
    a, b = _write(tmp_path / "a.json", before), _write(tmp_path / "b.json", after)
    assert answers.compare(a, b).differences == ["match_card: scorers[0]"]
    assert answers.compare(a, b, renames={"p_scores": "p_scores_in_match"}).differences == []


def test_the_command_line_says_how_to_use_it(capsys: pytest.CaptureFixture[str]) -> None:
    assert answers.main([]) == 2
    assert "usage: python -m scripts.tools.answers" in capsys.readouterr().err


def test_a_rename_can_name_its_tool(tmp_path: Path) -> None:
    """mvp-app R7.2: the card's `p_scores` is renamed, the lineup's keeps its name and its meaning."""
    before = [
        _answer("match_card X", {"scorers": [{"p_scores": 0.4}]}),
        _answer("best_lineup mine", {"eleven": [{"p_scores": 0.3}]}),
    ]
    after = [
        _answer("match_card X", {"scorers": [{"p_scores_in_match": 0.4}]}),
        _answer("best_lineup mine", {"eleven": [{"p_scores": 0.3}]}),
    ]
    a, b = _write(tmp_path / "a.json", before), _write(tmp_path / "b.json", after)
    assert answers.compare(a, b, renames={"match_card:p_scores": "p_scores_in_match"}).differences == []
    assert answers.compare(a, b, renames={"p_scores": "p_scores_in_match"}).differences == [
        "best_lineup: eleven[0]"
    ]
