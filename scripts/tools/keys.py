"""Make a player's key and store its hash (mvp-online R4.3; design C4; ADR-0009). The owner's step.

The key is printed once, for the owner to hand over; only its SHA-256 is stored: in a local, git-ignored JSON
file for `serve --http` on the Mac, or as the SecureString `/fantadamus/keys/<user>` for the endpoint (`make
key`). Making a new key for a player replaces their old one.

Usage: python -m scripts.tools.keys <user> [--file data/private/keys.json | --ssm]"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fantadamus.mcp.keys import PATH, make_key
from scripts.tools import private_config

LOCAL = Path("data/private/keys.json")
PLAYER = re.compile(r"(?!.*--)[a-z0-9][a-z0-9_-]{0,35}")
"""A player's name: room for a league's `--<n>` within a key's 40 characters, and never `--` itself."""


def add_to_file(path: Path, user: str) -> str:
    """A new key for `user`, its hash kept in `path` beside the other players'; the key itself."""
    key, digest = make_key()
    stored: dict[str, str] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    stored[user] = digest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(stored, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return key


def add_to_ssm(client: Any, user: str) -> str:
    """A new key for `user`, its hash the SecureString `/fantadamus/keys/<user>`; the key itself."""
    key, digest = make_key()
    client.put_parameter(Name=f"{PATH}/{user}", Value=digest, Type="SecureString", Overwrite=True)
    return key


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.tools.keys")
    parser.add_argument("user", help="the player's pseudonymous user, as the decision log names them")
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--file", type=Path, default=LOCAL, help=f"a local file of hashes (default: {LOCAL})")
    where.add_argument("--ssm", action="store_true", help="the endpoint's parameters, as the deploy profile")
    args = parser.parse_args(argv)
    if not PLAYER.fullmatch(args.user):
        print(
            f"{args.user!r} can't be a player's name: lowercase letters, digits, '-' and '_', at most 36, "
            "and never '--', which marks a league's key (mvp-leagues design C1)",
            file=sys.stderr,
        )
        return 1
    if args.ssm:
        try:
            config = private_config.load()
            profile = private_config.value(config, "aws", "deploy_profile")
            region = private_config.value(config, "aws", "region")
        except private_config.MissingConfigError as error:
            print(error, file=sys.stderr)
            return 1
        import boto3  # here, not at the top: only this owner's step needs AWS

        key = add_to_ssm(boto3.Session(profile_name=profile, region_name=region).client("ssm"), args.user)
    else:
        key = add_to_file(args.file, args.user)
    print(
        f"{args.user}'s key, shown once: give it to them for the connector's header"
        f" Authorization: Bearer {key}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
