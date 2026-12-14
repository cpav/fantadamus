"""The smoke test after each deploy (mvp-online R7.3; design C7).

The endpoint must refuse a request without a key, list the tools and answer `round_overview` with the smoke
key; the home's bucket must be encrypted, versioned and closed to the public; the budget must exist. Each
failure says what failed; nothing is fixed by itself."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx2
from botocore.exceptions import ClientError

BUDGET = "fantadamus-monthly"
TOOLS = 20
"""Fewer listed means the endpoint isn't serving what it should."""
Post = Callable[[str, str | None, dict[str, Any]], tuple[int, dict[str, Any]]]


def _rpc(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}


def _post(url: str, key: str | None, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    if key is not None:
        headers["Authorization"] = f"Bearer {key}"
    answer = httpx2.post(url, json=body, headers=headers, timeout=60.0)
    try:
        found: dict[str, Any] = answer.json()
    except ValueError:
        found = {}
    return answer.status_code, found


def _endpoint(url: str, key: str, post: Post) -> list[str]:
    problems: list[str] = []
    address = url.rstrip("/") + "/mcp"
    status, _ = post(address, None, _rpc("tools/list"))
    if status != 401:
        problems.append(f"the endpoint answered {status} without a key: it must refuse with 401 (ADR-0009)")
    status, listed = post(address, key, _rpc("tools/list"))
    tools = listed.get("result", {}).get("tools", [])
    if status != 200 or len(tools) < TOOLS:
        problems.append(
            f"{len(tools)} tools listed with the smoke key ({status}): fewer than the {TOOLS} served"
        )
    status, answered = post(address, key, _rpc("tools/call", {"name": "round_overview", "arguments": {}}))
    if status != 200 or answered.get("result", {}).get("isError", True):
        problems.append(f"round_overview failed ({status}): read the endpoint's log group")
    return problems


def _bucket(s3: Any, bucket: str) -> list[str]:
    problems: list[str] = []
    rules = s3.get_bucket_encryption(Bucket=bucket)["ServerSideEncryptionConfiguration"]["Rules"]
    if not rules:
        problems.append(f"{bucket} isn't encrypted")
    if s3.get_bucket_versioning(Bucket=bucket).get("Status") != "Enabled":
        problems.append(f"{bucket} isn't versioned")
    closed = s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    if not all(closed.values()):
        problems.append(f"{bucket} doesn't block every public access")
    return problems


def smoke(url: str, key: str, session: Any, account: str, bucket: str, post: Post = _post) -> list[str]:
    """What's wrong after a deploy, or nothing."""
    problems = _endpoint(url, key, post)
    problems += _bucket(session.client("s3"), bucket)
    try:
        session.client("budgets").describe_budget(AccountId=account, BudgetName=BUDGET)
    except ClientError:
        problems.append(f"no budget {BUDGET}: apply the bootstrap first (`make bootstrap`)")
    return problems
