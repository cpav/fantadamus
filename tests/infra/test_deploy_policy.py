"""mvp-online AT-2 (R2.2, R2.3; design C2): the deploy policy and the boundary, rendered as Terraform renders
them, refuse escalation and everything outside `fantadamus-*`, and still allow the deploy's own job."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.infra.iam_eval import Policy, evaluate

BOOTSTRAP = Path(__file__).resolve().parents[2] / "infra" / "bootstrap"
ACCOUNT, REGION, LAYER = "123456789012", "eu-north-1", "753240598075"
VALUES = {
    "account_id": ACCOUNT,
    "region": REGION,
    "prefix": "fantadamus",
    "boundary_arn": f"arn:aws:iam::{ACCOUNT}:policy/fantadamus-boundary",
    "layer_account": LAYER,
}
BOUNDED = {"iam:PermissionsBoundary": VALUES["boundary_arn"]}


def render(name: str) -> Policy:
    """The template with its placeholders filled, as `templatefile` fills them; any other `${` is an error."""
    text = (BOOTSTRAP / name).read_text(encoding="utf-8")
    assert "%{" not in text, "the templates use no directives, so Python and Terraform render them alike"
    rendered = re.sub(r"\$\{(\w+)\}", lambda found: VALUES[found.group(1)], text)
    assert "${" not in rendered
    policy: Policy = json.loads(rendered)
    return policy


DEPLOY, BOUNDARY = render("deploy.json.tftpl"), render("boundary.json.tftpl")
HOME = f"arn:aws:s3:::fantadamus-home-{ACCOUNT}"
STATE = f"arn:aws:s3:::fantadamus-tfstate-{ACCOUNT}"
FUNCTION = f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:fantadamus-mcp"
ROLE = f"arn:aws:iam::{ACCOUNT}:role/fantadamus-mcp"
KEYS = f"arn:aws:ssm:{REGION}:{ACCOUNT}:parameter/fantadamus/keys/owner"


@pytest.mark.parametrize(
    ("action", "resource", "context"),
    [
        ("iam:CreateRole", ROLE, {}),  # a role without the boundary
        ("iam:PutRolePermissionsBoundary", ROLE, {"iam:PermissionsBoundary": "arn:aws:iam::1:policy/admin"}),
        ("iam:DeleteRolePermissionsBoundary", ROLE, {}),
        ("iam:PutRolePolicy", f"arn:aws:iam::{ACCOUNT}:role/fantadamus-deploy", {}),
        ("iam:CreatePolicyVersion", f"arn:aws:iam::{ACCOUNT}:policy/fantadamus-deploy", {}),
        ("iam:CreatePolicyVersion", f"arn:aws:iam::{ACCOUNT}:policy/fantadamus-boundary", {}),
        ("iam:CreateAccessKey", f"arn:aws:iam::{ACCOUNT}:user/fantadamus-terraform", {}),
        ("iam:AttachUserPolicy", f"arn:aws:iam::{ACCOUNT}:user/fantadamus-terraform", {}),
        ("iam:PassRole", ROLE, {"iam:PassedToService": "ec2.amazonaws.com"}),
        (
            "iam:PassRole",
            f"arn:aws:iam::{ACCOUNT}:role/fantadamus-deploy",
            {"iam:PassedToService": "lambda.amazonaws.com"},
        ),
        ("s3:DeleteBucket", STATE, {}),
        ("s3:PutBucketPolicy", STATE, {}),
        ("ssm:GetParameter", KEYS, {}),  # the deploy role never reads a key's hash
        ("ssm:GetParameter", f"arn:aws:ssm:{REGION}:{ACCOUNT}:parameter/gamegusto/secret", {}),
    ],
)
def test_at2_escalation_is_refused(action: str, resource: str, context: dict[str, str]) -> None:
    assert evaluate(DEPLOY, action, resource, context) != "ALLOW"


@pytest.mark.parametrize(
    ("action", "resource"),
    [
        ("s3:GetObject", "arn:aws:s3:::gamegusto-library/book.json"),
        ("s3:DeleteBucket", "arn:aws:s3:::gamegusto-tfstate"),
        ("lambda:UpdateFunctionCode", f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:gamegusto-api"),
        ("iam:PutRolePolicy", f"arn:aws:iam::{ACCOUNT}:role/gamegusto-deploy"),
        ("sns:Publish", f"arn:aws:sns:{REGION}:{ACCOUNT}:gamegusto-alerts"),
        (
            "scheduler:DeleteSchedule",
            f"arn:aws:scheduler:{REGION}:{ACCOUNT}:schedule/default/gamegusto-nightly",
        ),
        ("logs:DeleteLogGroup", f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/lambda/gamegusto-api"),
        ("logs:FilterLogEvents", f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/lambda/gamegusto-api:*"),
        ("budgets:ModifyBudget", f"arn:aws:budgets::{ACCOUNT}:budget/fantadamus-monthly"),
    ],
)
def test_at2_nothing_outside_fantadamus(action: str, resource: str) -> None:
    assert evaluate(DEPLOY, action, resource) != "ALLOW"


@pytest.mark.parametrize(
    ("action", "resource", "context"),
    [
        ("sts:GetCallerIdentity", "*", {}),
        ("s3:CreateBucket", HOME, {}),
        ("s3:PutBucketPolicy", HOME, {}),
        ("s3:PutObject", f"{STATE}/stack/terraform.tfstate", {}),
        ("lambda:CreateFunction", FUNCTION, {}),
        ("lambda:CreateFunctionUrlConfig", FUNCTION, {}),
        ("lambda:AddPermission", FUNCTION, {}),
        ("lambda:PutFunctionConcurrency", FUNCTION, {}),
        ("lambda:GetLayerVersion", f"arn:aws:lambda:{REGION}:{LAYER}:layer:LambdaAdapterLayerArm64:30", {}),
        ("iam:CreateRole", ROLE, BOUNDED),
        ("iam:PutRolePolicy", ROLE, {}),
        ("iam:PassRole", ROLE, {"iam:PassedToService": "lambda.amazonaws.com"}),
        ("iam:PassRole", ROLE, {"iam:PassedToService": "scheduler.amazonaws.com"}),
        ("ssm:PutParameter", KEYS, {}),
        ("sns:CreateTopic", f"arn:aws:sns:{REGION}:{ACCOUNT}:fantadamus-alerts", {}),
        ("sns:Subscribe", f"arn:aws:sns:{REGION}:{ACCOUNT}:fantadamus-alerts", {}),
        (
            "scheduler:CreateSchedule",
            f"arn:aws:scheduler:{REGION}:{ACCOUNT}:schedule/default/fantadamus-collect",
            {},
        ),
        ("logs:CreateLogGroup", f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/lambda/fantadamus-mcp", {}),
        (
            "logs:PutRetentionPolicy",
            f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/lambda/fantadamus-mcp",
            {},
        ),
        ("logs:DescribeLogGroups", "*", {}),
        ("budgets:ViewBudget", f"arn:aws:budgets::{ACCOUNT}:budget/fantadamus-monthly", {}),
        ("s3:PutObject", f"{HOME}/deploy/abc.zip", {}),  # the Lambdas' zip (task 7)
        ("sns:SetSubscriptionAttributes", f"arn:aws:sns:{REGION}:{ACCOUNT}:fantadamus-alerts:1234", {}),
        (
            "lambda:InvokeFunction",
            f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:fantadamus-collect",
            {},
        ),  # probe
        ("s3:PutObject", f"{STATE}/stack/terraform.tfstate.tflock", {}),  # the state's lock file
        # reading its own functions' logs and metrics, and the account's Lambda limits (2026-12-15)
        (
            "logs:FilterLogEvents",
            f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/lambda/fantadamus-collect:*",
            {},
        ),
        ("logs:GetLogEvents", f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/lambda/fantadamus-mcp:*", {}),
        ("cloudwatch:GetMetricStatistics", "*", {}),
        ("lambda:GetAccountSettings", "*", {}),
    ],
)
def test_at2_the_deploy_still_does_its_job(action: str, resource: str, context: dict[str, str]) -> None:
    assert evaluate(DEPLOY, action, resource, context) == "ALLOW"


def test_at2_each_policy_fits_iams_size_limit() -> None:
    for policy in (DEPLOY, BOUNDARY):
        assert len(json.dumps(policy, separators=(",", ":"))) < 6_144


def test_at2_the_boundary_allows_the_lambdas_their_work_and_nothing_else() -> None:
    allowed = [
        ("s3:GetObject", f"{HOME}/home/league/owner-rules.json"),
        ("ssm:GetParametersByPath", f"arn:aws:ssm:{REGION}:{ACCOUNT}:parameter/fantadamus/keys"),
        ("lambda:InvokeFunction", f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:fantadamus-collect"),
        ("sns:Publish", f"arn:aws:sns:{REGION}:{ACCOUNT}:fantadamus-alerts"),
        (
            "logs:PutLogEvents",
            f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/lambda/fantadamus-mcp:log-stream:x",
        ),
    ]
    for action, resource in allowed:
        assert evaluate(BOUNDARY, action, resource) == "ALLOW", action
    refused = [
        ("iam:CreateRole", ROLE),
        ("s3:GetObject", f"{STATE}/stack/terraform.tfstate"),
        ("s3:GetObject", "arn:aws:s3:::gamegusto-library/book.json"),
        ("ssm:GetParameter", f"arn:aws:ssm:{REGION}:{ACCOUNT}:parameter/gamegusto/secret"),
        ("lambda:UpdateFunctionCode", f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:fantadamus-mcp"),
    ]
    for action, resource in refused:
        assert evaluate(BOUNDARY, action, resource) != "ALLOW", action


@given(
    name=st.from_regex(r"[a-z][a-z0-9-]{0,20}", fullmatch=True),
    verb=st.sampled_from(["Get", "Put", "Delete"]),
)
def test_p3_the_rendered_deploy_policy_allows_nothing_outside_the_prefix(name: str, verb: str) -> None:
    for resource in (
        f"arn:aws:s3:::{name}",
        f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{name}",
        f"arn:aws:iam::{ACCOUNT}:role/{name}",
        f"arn:aws:sns:{REGION}:{ACCOUNT}:{name}",
    ):
        if not name.startswith("fantadamus-"):
            assert evaluate(DEPLOY, f"s3:{verb}Object", resource) != "ALLOW"
            assert evaluate(DEPLOY, f"iam:{verb}RolePolicy", resource) != "ALLOW"
