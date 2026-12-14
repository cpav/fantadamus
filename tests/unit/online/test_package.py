"""mvp-online R7.1 (design C7): `make package` builds the Lambdas' zip from the lock, for arm64, with the
code, the configuration and the agent prompt, and nothing private; two builds of the same tree are the same
bytes."""

from __future__ import annotations

import hashlib
import stat
import zipfile
from collections.abc import Sequence
from pathlib import Path

from scripts.tools import package


def _fake_install(args: Sequence[str]) -> int:
    """Stands in for `uv`: the export writes requirements, the install a package into the target."""
    if "export" in args:
        Path(args[args.index("--output-file") + 1]).write_text("duckdb==2.0.0\n", encoding="utf-8")
    else:
        target = Path(args[args.index("--target") + 1])
        (target / "duckdb").mkdir(parents=True)
        (target / "duckdb" / "__init__.py").write_text("# duckdb\n", encoding="utf-8")
    return 0


def test_the_zip_holds_the_code_the_configuration_and_the_prompt(tmp_path: Path) -> None:
    built = package.build(tmp_path / "dist", run=_fake_install)
    with zipfile.ZipFile(built) as archive:
        names = set(archive.namelist())
        mode = archive.getinfo("run.sh").external_attr >> 16
    assert "fantadamus/mcp/endpoint.py" in names
    assert "fantadamus/cli/lambda_collect.py" in names
    assert "duckdb/__init__.py" in names
    assert {"config/sources.toml", "config/clubs.toml", "config/reading_list.toml"} <= names
    assert "docs/agent-prompt.md" in names
    assert mode & stat.S_IXUSR, "run.sh is executable"
    assert not any(name.startswith(("data/", ".venv/", "tests/")) or "__pycache__" in name for name in names)


def test_the_install_is_for_arm64_from_wheels_pinned_by_the_lock(tmp_path: Path) -> None:
    asked: list[list[str]] = []

    def recording(args: Sequence[str]) -> int:
        asked.append(list(args))
        return _fake_install(args)

    package.build(tmp_path / "dist", run=recording)
    export, install = asked
    assert {"export", "--frozen", "--no-dev", "--no-emit-project"} <= set(export)
    assert {"--python-platform", "aarch64-manylinux_2_28", "--only-binary", ":all:", "--no-deps"} <= set(
        install
    )


def test_two_builds_are_the_same_bytes(tmp_path: Path) -> None:
    first = package.build(tmp_path / "one", run=_fake_install)
    second = package.build(tmp_path / "two", run=_fake_install)
    assert hashlib.sha256(first.read_bytes()).digest() == hashlib.sha256(second.read_bytes()).digest()
