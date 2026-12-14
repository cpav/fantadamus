"""The endpoint as the Lambda runs it (mvp-online design C4, C5): the app, built once per container from its
environment, served by `uvicorn` through the Lambda Web Adapter.

- The home is on S3 (`FANTADAMUS_BUCKET`, under `FANTADAMUS_PREFIX`, `home` by default): the private files
  through `S3Files`, the lake through its copy in `/tmp`, which each request refreshes if the collector has
  written since.
- The players' keys are the hashes under `/fantadamus/keys` in SSM (ADR-0009).
- No page is read from AWS (R5.1): the application has no collector and no page reader, so `collect` and
  `read_page` aren't served, and a missing fact goes into the refresh plan, for Claude to read in its own app.
  Calibration is the collector's (design C5).

Run: `uvicorn --factory fantadamus.mcp.endpoint:app`.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from fantadamus.advice.advisor import load_reading_list
from fantadamus.advice.app import Config, build_app
from fantadamus.core.clock import Clock, utc_now
from fantadamus.core.clubs import Clubs
from fantadamus.lake.home import Stores
from fantadamus.lake.s3_lake import LakeCopy
from fantadamus.mcp.http import ASGIApp, Receive, Scope, Send, http_app, user_of
from fantadamus.mcp.keys import PATH, Keys, ssm_hashes
from fantadamus.mcp.server import AdvisorServer, load_allowed_hosts, load_instructions
from fantadamus.mcp.tools import register_tools
from fantadamus.web.collector import load_collector

ROOT = Path(__file__).resolve().parents[3]
LAKE_COPY = Path(tempfile.gettempdir()) / "home" / "lake"
"""On the Lambda, `/tmp`: its own disk, private to its container."""


def refreshing(app: ASGIApp, copy: LakeCopy) -> ASGIApp:
    """`app`, with the lake's copy brought up to date before each request: one small read when nothing
    changed (design C3)."""

    async def refreshed(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            copy.refresh()
        await app(scope, receive, send)

    return refreshed


def build(env: Mapping[str, str], s3: Any, ssm: Any, clock: Clock = utc_now) -> ASGIApp:
    bucket, prefix = env["FANTADAMUS_BUCKET"], env.get("FANTADAMUS_PREFIX", "home")
    root = Path(env.get("FANTADAMUS_ROOT", str(ROOT)))  # where config/ and docs/ are, in the zip on AWS
    copy = LakeCopy(s3, bucket, f"{prefix}/lake", Path(env.get("FANTADAMUS_LAKE_COPY", str(LAKE_COPY))))
    copy.refresh()
    stores = Stores.online(s3, bucket, prefix, copy.local)
    hosts = load_allowed_hosts(root / "config" / "sources.toml")
    clubs = Clubs.from_toml((root / "config" / "clubs.toml").read_text(encoding="utf-8"))
    reading = root / "config" / "reading_list.toml"
    config = Config(hosts, clubs, load_reading_list(reading), load_collector(reading))
    application = build_app(
        stores, config, clock, transport=None, collector=None, collect_log=None, pages=None, calibrating=False
    )
    keys = Keys(load=ssm_hashes(ssm, env.get("FANTADAMUS_KEYS_PATH", PATH)), clock=clock)
    server = AdvisorServer(
        name="fantadamus", instructions=load_instructions(root / "docs" / "agent-prompt.md")
    )
    register_tools(server, application, user_of(keys))
    return refreshing(http_app(server, keys, public=True), copy)


def app() -> ASGIApp:
    """The Lambda's app, as `uvicorn --factory` asks for it."""
    import boto3

    return build(os.environ, boto3.client("s3"), boto3.client("ssm"))
