"""mvp-online R7.3 (design C7): after each deploy, the smoke test checks that the endpoint refuses a request
without a key, serves the tools and an answer with one, and that the bucket and the budget are as tested."""

from __future__ import annotations

import json
from typing import Any

import pytest
from scripts.smoke import online

URL = "https://abc.lambda-url.eu-north-1.on.aws/"


class Endpoint:
    """Answers as the endpoint does, or as a broken one would."""

    def __init__(self, *, open_door: bool = False, tools: int = 22) -> None:
        self.open_door, self.tools = open_door, tools
        self.asked: list[tuple[str, str | None, dict[str, Any]]] = []

    def __call__(self, url: str, key: str | None, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        self.asked.append((url, key, body))
        if key is None and not self.open_door:
            return 401, {"error": "a key is needed"}
        if body["method"] == "tools/list":
            return 200, {"result": {"tools": [{"name": f"tool{n}"} for n in range(self.tools)]}}
        return 200, {"result": {"content": [{"type": "text", "text": "{}"}], "isError": False}}


class Session:
    def client(self, name: str) -> Any:
        return self

    def get_bucket_encryption(self, **_: str) -> dict[str, Any]:
        rule = {"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}
        return {"ServerSideEncryptionConfiguration": {"Rules": [rule]}}

    def get_bucket_versioning(self, **_: str) -> dict[str, str]:
        return {"Status": "Enabled"}

    def get_public_access_block(self, **_: str) -> dict[str, Any]:
        names = ["BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets"]
        return {"PublicAccessBlockConfiguration": dict.fromkeys(names, True)}

    def describe_budget(self, **call: str) -> dict[str, Any]:
        return {"Budget": {"BudgetName": call["BudgetName"]}}


def refused(_url: str, _key: str) -> dict[str, int | None]:
    """The endpoint's answers to a request to listen, an older client's and a newer one's."""
    return {"GET": 405, "subscriptions/listen": 404}


def test_a_good_deploy_passes() -> None:
    endpoint = Endpoint()
    assert (
        online.smoke(URL, "smoke-key", Session(), "123456789012", "fantadamus-home-1", endpoint, refused)
        == []
    )
    assert endpoint.asked[0][1] is None  # first without a key
    assert [body["method"] for _, _, body in endpoint.asked[1:]] == ["tools/list", "tools/call"]
    assert json.dumps(endpoint.asked[2][2]).count("round_overview") == 1


def test_an_open_door_or_missing_tools_fail_loudly() -> None:
    problems = online.smoke(URL, "k", Session(), "1", "b", Endpoint(open_door=True, tools=3), refused)
    assert any("without a key" in problem for problem in problems)
    assert any("3 tools" in problem for problem in problems)


@pytest.mark.parametrize("way", ["GET", "subscriptions/listen"])
@pytest.mark.parametrize(("heard", "said"), [(None, "kept it open"), (200, "answered 200")])
def test_an_endpoint_that_keeps_listening_connections_fails_loudly(
    way: str, heard: int | None, said: str
) -> None:
    def listen(url: str, key: str) -> dict[str, int | None]:
        return refused(url, key) | {way: heard}

    [problem] = online.smoke(URL, "k", Session(), "1", "b", Endpoint(), listen)
    assert said in problem
    assert way in problem
