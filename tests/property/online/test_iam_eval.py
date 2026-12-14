"""mvp-online P3 (R2.2, R2.3): whatever a policy allows on `fantadamus-*`, nothing outside the prefix is
allowed; and a matching Deny wins over any Allow."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from tests.infra.iam_eval import Policy, evaluate

SERVICES = st.sampled_from(["s3", "lambda", "iam", "ssm", "sns", "scheduler", "logs"])
VERBS = st.sampled_from(["*", "Get*", "Put*", "Create*", "Delete*", "PassRole", "Invoke*"])
ACTIONS = st.builds(lambda service, verb: f"{service}:{verb}", SERVICES, VERBS)
OUTSIDE = st.from_regex(
    r"arn:aws:(s3|lambda|iam):[a-z0-9-]*:[0-9]*:(gamegusto|other|admin)-[a-z0-9-]{1,12}", fullmatch=True
)


@given(allowed=st.lists(ACTIONS, min_size=1, max_size=6), action=ACTIONS, resource=OUTSIDE)
def test_p3_nothing_outside_the_prefix(allowed: list[str], action: str, resource: str) -> None:
    policy: Policy = {
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Action": allowed, "Resource": ["arn:aws:*:*:*:fantadamus-*"]}],
    }
    assert evaluate(policy, action.replace("*", "Thing"), resource) != "ALLOW"


@given(allowed=st.lists(ACTIONS, min_size=1, max_size=6), action=ACTIONS)
def test_p3_a_matching_deny_wins(allowed: list[str], action: str) -> None:
    concrete = action.replace("*", "Thing")
    policy: Policy = {
        "Version": "2012-10-17",
        "Statement": [
            {"Effect": "Allow", "Action": [*allowed, concrete], "Resource": "*"},
            {"Effect": "Deny", "Action": concrete, "Resource": "arn:aws:s3:::fantadamus-tfstate-*"},
        ],
    }
    assert evaluate(policy, concrete, "arn:aws:s3:::fantadamus-tfstate-1") == "DENY"
