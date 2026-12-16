"""Which sites Fantadamus may read, and from where (ADR-0004, ADR-0006, ADR-0010; mvp-online design C5).

`config/sources.toml` lists the approved sites, whose pages are read from the player's Mac (ADR-0006). From
AWS only those ADR-0010's result names are read, listed in `FANTADAMUS_READ_FROM_AWS`: none before the
probe. A name is an approved site or a host under one, as the probe reads it (`www.fantacalcio.it` is under
`fantacalcio.it`); a name that is neither is read nowhere, and `make deploy` refuses it.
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


def _named(env: Mapping[str, str]) -> set[str]:
    return {
        host.strip().lower() for host in env.get("FANTADAMUS_READ_FROM_AWS", "").split(",") if host.strip()
    }


def _approved(host: str, approved: Sequence[str]) -> bool:
    """Whether `host` is an approved site or a host under one, as the fetcher's allowlist reads it."""
    return any(host == site or host.endswith(f".{site}") for site in approved)


def sites(env: Mapping[str, str], approved: Sequence[str]) -> tuple[str, ...]:
    """The sites ADR-0010 lets Fantadamus read from AWS, as named: none until its result names them."""
    return tuple(sorted(host for host in _named(env) if _approved(host, approved)))


def unapproved(env: Mapping[str, str], approved: Sequence[str]) -> list[str]:
    """The names given that are no approved site: read nowhere, so `make deploy` refuses them."""
    return sorted(host for host in _named(env) if not _approved(host, approved))
