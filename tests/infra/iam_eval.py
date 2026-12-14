"""A small deny-wins IAM evaluator, for checking the deploy policy and the boundary offline (mvp-online R2.3,
design C2). Adapted from the owner's gamegusto `infra/bootstrap/verify_policy.py`.

It models what these policies use: an explicit Deny wins, else an Allow must match, else the request is denied
implicitly; `Action` and `NotAction`; `*` and `?` wildcards (actions matched whatever their case, as IAM does;
resources exactly); and string conditions (`StringEquals`, `StringNotEquals`, `StringLike`, `ArnLike`,
`ArnNotLike`). It is no substitute for IAM Access Analyzer."""

from __future__ import annotations

import re
from typing import Any, Literal

Decision = Literal["ALLOW", "DENY", "implicit-deny"]
Policy = dict[str, Any]


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [value]


def _matches(pattern: str, value: str, *, case: bool) -> bool:
    """IAM's wildcards: `*` any run of characters, `?` one; nothing else is special."""
    expression = "".join(".*" if char == "*" else "." if char == "?" else re.escape(char) for char in pattern)
    return re.fullmatch(expression, value, 0 if case else re.IGNORECASE) is not None


def _any(patterns: Any, value: str, *, case: bool) -> bool:
    return any(_matches(str(pattern), value, case=case) for pattern in _as_list(patterns))


def _conditions_hold(condition: dict[str, Any], context: dict[str, str]) -> bool:
    for operator, pairs in condition.items():
        for key, expected in pairs.items():
            actual = context.get(key)
            if operator == "StringEquals" and actual not in _as_list(expected):
                return False
            if operator == "StringNotEquals" and actual in _as_list(expected):
                return False
            if operator in ("StringLike", "ArnLike") and (
                actual is None or not _any(expected, actual, case=True)
            ):
                return False
            if operator == "ArnNotLike" and actual is not None and _any(expected, actual, case=True):
                return False
    return True


def evaluate(policy: Policy, action: str, resource: str, context: dict[str, str] | None = None) -> Decision:
    """The policy's decision for one request."""
    context = context or {}
    allowed = False
    for statement in policy["Statement"]:
        if "Resource" in statement:
            if not _any(statement["Resource"], resource, case=True):
                continue
        elif _any(statement["NotResource"], resource, case=True):
            continue
        if "Action" in statement:
            matched = _any(statement["Action"], action, case=False)
        else:
            matched = not _any(statement["NotAction"], action, case=False)
        if not matched or not _conditions_hold(statement.get("Condition", {}), context):
            continue
        if statement["Effect"] == "Deny":
            return "DENY"
        allowed = True
    return "ALLOW" if allowed else "implicit-deny"
