"""mvp-app AT-1 (R1.1, R1.2; design C1): no module but the files' own opens a private file. The lake's Parquet
and the configuration the code reads are the only other files touched, each named here with why."""

from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[3] / "src" / "fantadamus"
TOUCHES = re.compile(
    r"\.(write_text|read_text|write_bytes|read_bytes|open|rename|mkdir|unlink|iterdir|glob)\(|"
    r"(?<![\w.])open\(|temporary_beside"
)
READS_CONFIG = {"read_text"}
ALLOWED: dict[str, set[str] | None] = {
    "lake/files.py": None,  # the private files themselves
    "core/files.py": None,  # `temporary_beside`, for the files and the lake
    "lake/duckdb_store.py": None,  # the lake's Parquet, which keeps its own store (design C1)
    "lake/migrate.py": None,  # the lake's folders, moved once to one name per fact (design C9)
    "lake/s3_lake.py": None,  # the lake's copy for DuckDB, from S3 (mvp-online design C3)
    "cli/__main__.py": READS_CONFIG,  # config/clubs.toml
    "cli/notify.py": READS_CONFIG,  # the notification settings
    "mcp/server.py": READS_CONFIG,  # config/sources.toml and the agent prompt
    "mcp/endpoint.py": READS_CONFIG,  # the same configuration, from the Lambda's zip (mvp-online C4)
    "cli/lambda_collect.py": READS_CONFIG,  # config/clubs.toml, from the Lambda's zip (mvp-online C5)
    "web/sites.py": READS_CONFIG,  # config/sources.toml, moved from mcp/server.py (mvp-online)
    "advice/advisor.py": READS_CONFIG,  # config/reading_list.toml
    "web/collector.py": READS_CONFIG,  # config/reading_list.toml's collector
}
LOGS = ["lake/alert_log.py", "lake/collect_log.py", "lake/decision_log.py", "lake/review_log.py"]


def _touches(path: Path) -> set[str]:
    return {
        match[1] or match[0].rstrip("(").lstrip(".") for match in TOUCHES.finditer(path.read_text("utf-8"))
    }


def test_at1_no_module_but_files_opens_a_private_file() -> None:
    found = {}
    for path in sorted(SRC.rglob("*.py")):
        name = path.relative_to(SRC).as_posix()
        touched = _touches(path)
        allowed = ALLOWED.get(name, set())
        if not touched or (name in ALLOWED and (allowed is None or touched <= allowed)):
            continue
        found[name] = sorted(touched)
    assert found == {}


def test_at1_the_writers_and_the_logs_keep_no_file_code() -> None:
    for name in [
        *LOGS,
        "lake/calibration_store.py",
        "league/rules.py",
        "league/squads.py",
        "league/fielded.py",
    ]:
        assert _touches(SRC / name) == set(), name
