"""`make package`: the Lambdas' zip (mvp-online design C7; ADR-0003).

The runtime dependencies are those the lock pins, installed as wheels built for Linux on arm64, so no compiler
is needed. Beside them, the `fantadamus` package with its metadata (the code reads its own version),
`config/`, the agent prompt and `run.sh`, the endpoint's start script. The entries are sorted and dated alike,
so two builds of the same tree are the same bytes, and Terraform redeploys only what changed. Nothing private
goes in: no `data/`, no environment, no tests.

Usage: python -m scripts.tools.package [--out dist]"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import tomllib
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path

from scripts.checks._common import run_command

ROOT = Path(__file__).resolve().parents[2]
NAME = "fantadamus-lambda.zip"
PLATFORM = "aarch64-manylinux_2_28"
"""Lambda's Python 3.12 runs on Amazon Linux 2023, glibc 2.34: DuckDB 2.0 has no older arm64 wheel."""
CONFIG = ("sources.toml", "clubs.toml", "reading_list.toml")
STAMP = (2026, 1, 1, 0, 0, 0)
"""Every entry's date: a fixed one, so the bytes depend on the files alone."""

Run = Callable[[Sequence[str]], int]


def _uv(args: Sequence[str]) -> int:
    return run_command(args, cwd=ROOT, capture=False).returncode


def _files(base: Path) -> list[Path]:
    kept = (path for path in base.rglob("*") if path.is_file())
    return sorted(path for path in kept if "__pycache__" not in path.parts and path.suffix != ".pyc")


def _metadata(staging: Path) -> None:
    """Fantadamus's own `dist-info`, as an install writes it: `importlib.metadata` finds its version there."""
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    info = staging / f"fantadamus-{version}.dist-info"
    info.mkdir()
    metadata = f"Metadata-Version: 2.1\nName: fantadamus\nVersion: {version}\n"
    (info / "METADATA").write_text(metadata, encoding="utf-8")


def build(out: Path, run: Run = _uv) -> Path:
    """The zip, in `out`: its path."""
    with tempfile.TemporaryDirectory() as folder:
        staging, requirements = Path(folder) / "lambda", Path(folder) / "requirements.txt"
        export = ["uv", "export", "--frozen", "--no-dev", "--no-emit-project", "--no-hashes"]
        if run([*export, "--format", "requirements.txt", "--output-file", str(requirements)]) != 0:
            raise RuntimeError("uv export failed")
        install = ["uv", "pip", "install", "--target", str(staging), "--python-version", "3.12"]
        install += [
            "--python-platform",
            PLATFORM,
            "--only-binary",
            ":all:",
            "--no-deps",
            "-r",
            str(requirements),
        ]
        if run(install) != 0:
            raise RuntimeError("uv pip install failed")
        shutil.copytree(ROOT / "src" / "fantadamus", staging / "fantadamus", dirs_exist_ok=True)
        _metadata(staging)
        for name in CONFIG:
            (staging / "config").mkdir(exist_ok=True)
            shutil.copy2(ROOT / "config" / name, staging / "config" / name)
        (staging / "docs").mkdir(exist_ok=True)
        shutil.copy2(ROOT / "docs" / "agent-prompt.md", staging / "docs" / "agent-prompt.md")
        shutil.copy2(ROOT / "infra" / "lambda" / "run.sh", staging / "run.sh")
        out.mkdir(parents=True, exist_ok=True)
        target = out / NAME
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in _files(staging):
                entry = zipfile.ZipInfo(path.relative_to(staging).as_posix(), date_time=STAMP)
                entry.external_attr = (0o100755 if path.name == "run.sh" else 0o100644) << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(entry, path.read_bytes())
    return target


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.tools.package")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    built = build(args.out)
    print(f"{built.relative_to(ROOT) if built.is_relative_to(ROOT) else built}: {built.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
