"""mvp-online AT-6 (R7.2, R7.4; design C7): the stack's plan, made offline and normalised, is committed and
compared; every resource in it carries the project's tags and the `fantadamus-` prefix."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.checks import infra

STACK = Path(__file__).resolve().parents[2] / "infra" / "stack"
TAGS = {
    "Project": "fantadamus",
    "Environment": "online",
    "Spec": "mvp-online",
    "ManagedBy": "terraform/stack",
}
NAMES = ("name", "bucket", "function_name")


def _snapshot() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((STACK / "plan.snapshot.json").read_text(encoding="utf-8"))
    return loaded


def test_the_plan_is_normalised_without_what_changes_each_build() -> None:
    plan = {
        "planned_values": {
            "root_module": {
                "resources": [
                    {
                        "address": "b.x",
                        "type": "b",
                        "values": {"name": "fantadamus-b", "source_code_hash": "x"},
                    },
                    {
                        "address": "a.y",
                        "type": "a",
                        "values": {"filename": "dist/lambda.zip", "tags_all": {}},
                    },
                ]
            }
        }
    }
    assert infra.normalise(plan) == {
        "resources": [
            {"address": "a.y", "type": "a", "values": {"tags_all": {}}},
            {"address": "b.x", "type": "b", "values": {"name": "fantadamus-b"}},
        ]
    }


def test_at6_every_resource_is_tagged() -> None:
    for resource in _snapshot()["resources"]:
        tags = resource["values"].get("tags_all")
        if tags is None:  # a resource AWS can't tag: a policy, a permission, a setting of the bucket
            continue
        assert TAGS.items() <= tags.items(), resource["address"]


def test_at6_every_name_has_the_prefix() -> None:
    for resource in _snapshot()["resources"]:
        for key in NAMES:
            name = resource["values"].get(key)
            if isinstance(name, str):
                plain = name.removeprefix("/aws/lambda/")
                assert plain.startswith("fantadamus-"), (resource["address"], name)


def test_at6_the_snapshot_holds_the_stack() -> None:
    addresses = {resource["address"] for resource in _snapshot()["resources"]}
    assert {"aws_lambda_function.mcp", "aws_lambda_function.collect", "aws_s3_bucket.home"} <= addresses
    assert 'aws_sns_topic_subscription.player["owner"]' in addresses
