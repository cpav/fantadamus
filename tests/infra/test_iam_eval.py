"""mvp-online R2.3 (design C2): the deny-wins evaluator the deploy policy is checked with, on small
policies."""

from __future__ import annotations

from tests.infra.iam_eval import Policy, evaluate

BUCKET = "arn:aws:s3:::fantadamus-home-123456789012"
POLICY: Policy = {
    "Version": "2012-10-17",
    "Statement": [
        {"Effect": "Allow", "Action": ["s3:*"], "Resource": ["arn:aws:s3:::fantadamus-*"]},
        {"Effect": "Allow", "Action": "iam:CreateRole", "Resource": "arn:aws:iam::*:role/fantadamus-*"},
        {
            "Effect": "Deny",
            "Action": "iam:CreateRole",
            "Resource": "*",
            "Condition": {
                "StringNotEquals": {"iam:PermissionsBoundary": "arn:aws:iam::1:policy/fantadamus-b"}
            },
        },
        {
            "Effect": "Deny",
            "NotAction": ["s3:Get*", "s3:List*"],
            "Resource": "arn:aws:s3:::fantadamus-tfstate-*",
        },
    ],
}


def test_an_allow_that_matches_allows() -> None:
    assert evaluate(POLICY, "s3:PutObject", BUCKET + "/home/a.json") == "ALLOW"


def test_nothing_matching_is_an_implicit_deny() -> None:
    assert evaluate(POLICY, "s3:PutObject", "arn:aws:s3:::gamegusto-library") == "implicit-deny"
    assert evaluate(POLICY, "lambda:CreateFunction", BUCKET) == "implicit-deny"


def test_an_explicit_deny_wins_over_an_allow() -> None:
    role = "arn:aws:iam::1:role/fantadamus-mcp"
    assert evaluate(POLICY, "iam:CreateRole", role) == "DENY"
    bounded = {"iam:PermissionsBoundary": "arn:aws:iam::1:policy/fantadamus-b"}
    assert evaluate(POLICY, "iam:CreateRole", role, bounded) == "ALLOW"


def test_not_action_denies_everything_but_what_it_names() -> None:
    state = "arn:aws:s3:::fantadamus-tfstate-1/stack.tfstate"
    assert evaluate(POLICY, "s3:GetObject", state) == "ALLOW"
    assert evaluate(POLICY, "s3:DeleteObject", state) == "DENY"


def test_actions_match_whatever_their_case_and_resources_only_by_star() -> None:
    assert evaluate(POLICY, "S3:putobject", BUCKET) == "ALLOW"
    assert evaluate(POLICY, "s3:PutObject", "arn:aws:s3:::fantadamus-[x]") == "ALLOW"  # brackets are no class
    assert evaluate(POLICY, "s3:PutObject", "arn:aws:s3:::Fantadamus-home") == "implicit-deny"
