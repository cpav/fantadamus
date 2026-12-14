"""Which sites Fantadamus may read, and from where (ADR-0004, ADR-0006, ADR-0010; mvp-online design C5).

`config/sources.toml` lists the approved sites, whose pages are read from the player's Mac (ADR-0006). From
AWS only those ADR-0010's result names are read, listed in `FANTADAMUS_READ_FROM_AWS`: none before the probe.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
"""Where `config/` and `docs/` are, beside `src/`; in the Lambdas' zip, `FANTADAMUS_ROOT` says."""
DEFAULT_SOURCES = Path("config/sources.toml")
_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")


def load_allowed_hosts(path: Path = DEFAULT_SOURCES) -> tuple[str, ...]:
    """The allowlist from `config/sources.toml`: a non-empty list of lower-case host names."""
    hosts = tomllib.loads(path.read_text(encoding="utf-8")).get("allowed_hosts")
    if not isinstance(hosts, list) or not hosts:
        raise ValueError(f"{path}: allowed_hosts must be a non-empty list")
    bad = [host for host in hosts if not isinstance(host, str) or not _HOST.fullmatch(host)]
    if bad:
        raise ValueError(f"{path}: allowed_hosts entries must be lower-case host names, got {bad}")
    return tuple(hosts)


def sites(env: Mapping[str, str], approved: Sequence[str]) -> tuple[str, ...]:
    """The approved sites ADR-0010 lets Fantadamus read from AWS: none until its result names them."""
    named = {host.strip() for host in env.get("FANTADAMUS_READ_FROM_AWS", "").split(",") if host.strip()}
    return tuple(host for host in approved if host in named)
