"""The owner's commands that change AWS (mvp-online R2.4, R7.1; design C2, C7). The agent runs `make
bootstrap` and `make deploy` only after the owner has approved their plan in chat (engineering-foundation
R17.5, amended 2026-12-15).

`bootstrap` runs as the admin profile from the private configuration. It shows who is calling, initialises the
module, shows the plan, and applies that plan only after the owner types `yes`. The budget's amount and e-mail
reach Terraform through `TF_VAR_*` variables, never a command line.

`deploy` runs as the deploy profile, and only as `fantadamus-deploy`. It checks the web adapter's layer is in
the region, builds the zip, shows the plan, applies it after `yes`, and runs the smoke test. The players'
e-mails reach Terraform through `TF_VAR_alert_emails`; `[online] reserve_concurrency = false` deploys
without the reserved concurrency an account with a quota of 10 refuses. `probe` invokes the collector once
with `{"probe": true}` (ADR-0010), keeps what each page answered under `data/private/`, and prints counts by
site.

Usage: python -m scripts.tools.apply {bootstrap,deploy,probe}"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from botocore.exceptions import ClientError

from fantadamus.web.sites import load_allowed_hosts, unapproved
from scripts.checks._common import run_command
from scripts.smoke import online
from scripts.tools import package, private_config

ROOT = Path(__file__).resolve().parents[2]
TERRAFORM = str(ROOT / "bin" / "terraform")
BOOTSTRAP = "-chdir=" + str(ROOT / "infra" / "bootstrap")
PLAN = "bootstrap.tfplan"
STACK = "-chdir=" + str(ROOT / "infra" / "stack")
DEPLOY_ROLE = ":assumed-role/fantadamus-deploy/"
LAYER = "arn:aws:lambda:{region}:753240598075:layer:LambdaAdapterLayerArm64:30"
COLLECTOR = "fantadamus-collect"
PRIVATE = ROOT / "data" / "private"

Run = Callable[[Sequence[str], Mapping[str, str]], int]
Ask = Callable[[str], str]


def _stream(args: Sequence[str], env: Mapping[str, str]) -> int:
    """Run a command with its output on the owner's terminal."""
    return run_command(args, env=env, capture=False).returncode


def bootstrap(config: dict[str, Any], run: Run = _stream, ask: Ask = input) -> int:
    profile = private_config.value(config, "aws", "admin_profile")
    env = {
        **os.environ,
        "AWS_PROFILE": profile,
        "AWS_REGION": str(private_config.value(config, "aws", "region")),
        "TF_VAR_region": str(private_config.value(config, "aws", "region")),
        "TF_VAR_budget_amount": str(private_config.value(config, "budget", "amount")),
        "TF_VAR_budget_email": str(private_config.value(config, "budget", "email")),
    }
    steps: list[Sequence[str]] = [
        ["aws", "sts", "get-caller-identity", "--output", "table"],
        [TERRAFORM, BOOTSTRAP, "init", "-input=false"],
        [TERRAFORM, BOOTSTRAP, "plan", "-input=false", f"-out={PLAN}"],
    ]
    for args in steps:
        if run(args, env) != 0:
            print(f"Stopped: {' '.join(args[:3])} failed.", file=sys.stderr)
            return 1
    if ask(f"Apply this plan as {profile}, the identity shown above? Type yes to apply: ").strip() != "yes":
        print("Nothing applied.")
        return 1
    return run([TERRAFORM, BOOTSTRAP, "apply", "-input=false", PLAN], env)


def _session(profile: str, region: str) -> Any:
    import boto3  # here, not at the top: only the owner's steps need AWS

    return boto3.Session(profile_name=profile, region_name=region)


def _output(name: str, env: Mapping[str, str]) -> str:
    """One of the stack's outputs, read as the deploy profile: no other identity can read its state."""
    return run_command([TERRAFORM, STACK, "output", "-raw", name], cwd=ROOT, env=env).stdout.strip()


def deploy(
    config: dict[str, Any],
    run: Run = _stream,
    ask: Ask = input,
    session: Callable[[str, str], Any] = _session,
    build: Callable[[Path], Path] = package.build,
    output: Callable[[str, Mapping[str, str]], str] = _output,
    smoke: Callable[[str, str, Any, str, str], list[str]] = online.smoke,
) -> int:
    profile = str(private_config.value(config, "aws", "deploy_profile"))
    region = str(private_config.value(config, "aws", "region"))
    named = {"FANTADAMUS_READ_FROM_AWS": str(config.get("online", {}).get("read_from_aws", ""))}
    if wrong := unapproved(named, load_allowed_hosts(ROOT / "config" / "sources.toml")):
        print(f"Stopped: [online] read_from_aws names no approved site: {', '.join(wrong)}.", file=sys.stderr)
        return 1
    aws = session(profile, region)
    identity = aws.client("sts").get_caller_identity()
    print(f"Calling as {identity['Arn']}")
    if DEPLOY_ROLE not in identity["Arn"]:
        print("Stopped: a deploy runs as fantadamus-deploy only (ADR-0003).", file=sys.stderr)
        return 1
    account = identity["Account"]
    layer = LAYER.format(region=region)
    try:
        aws.client("lambda").get_layer_version_by_arn(Arn=layer)
    except ClientError:
        print(f"Stopped: the web adapter's layer isn't in {region}: {layer} (ADR-0003).", file=sys.stderr)
        return 1
    zipped = build(ROOT / "dist")
    online_config = config.get("online", {})
    env = {
        **os.environ,
        "AWS_PROFILE": profile,
        "AWS_REGION": region,
        "TF_VAR_region": region,
        "TF_VAR_package": str(zipped),
        "TF_VAR_read_from_aws": str(online_config.get("read_from_aws", "")),
        "TF_VAR_reserve_concurrency": "true" if online_config.get("reserve_concurrency", True) else "false",
        "TF_VAR_alert_emails": json.dumps(config.get("players", {})),
    }
    init = [TERRAFORM, STACK, "init", "-input=false", f"-backend-config=bucket=fantadamus-tfstate-{account}"]
    for args in (
        [*init, f"-backend-config=region={region}"],
        [TERRAFORM, STACK, "plan", "-input=false", "-out=stack.tfplan"],
    ):
        if run(args, env) != 0:
            print(f"Stopped: terraform {args[2]} failed.", file=sys.stderr)
            return 1
    if ask(f"Apply this plan as fantadamus-deploy in {account}? Type yes to apply: ").strip() != "yes":
        print("Nothing applied.")
        return 1
    if run([TERRAFORM, STACK, "apply", "-input=false", "stack.tfplan"], env) != 0:
        return 1
    url = output("endpoint_url", env)
    print(f"The connector's address: {url.rstrip('/')}/mcp")
    problems = smoke(
        url, str(private_config.value(config, "online", "smoke_key")), aws, account, output("bucket", env)
    )
    for problem in problems:
        print(f"Smoke test: {problem}", file=sys.stderr)
    print("Smoke test passed." if not problems else "Smoke test FAILED: see above.")
    return 0 if not problems else 1


def probe(config: dict[str, Any], session: Callable[[str, str], Any] = _session, out: Path = PRIVATE) -> int:
    profile = str(private_config.value(config, "aws", "deploy_profile"))
    region = str(private_config.value(config, "aws", "region"))
    answer = (
        session(profile, region)
        .client("lambda")
        .invoke(
            FunctionName=COLLECTOR,
            InvocationType="RequestResponse",
            Payload=json.dumps({"probe": True}).encode(),
        )
    )
    pages: list[dict[str, Any]] = json.loads(answer["Payload"].read())["probe"]
    out.mkdir(parents=True, exist_ok=True)
    kept = out / f"probe-{dt.datetime.now(dt.UTC):%Y%m%dT%H%M%SZ}.json"
    kept.write_text(json.dumps(pages, indent=1) + "\n", encoding="utf-8")
    by_site: dict[str, list[dict[str, Any]]] = {}
    for page in pages:
        by_site.setdefault(urlsplit(page["url"]).hostname or "?", []).append(page)
    for site, found in sorted(by_site.items()):
        answered = [page for page in found if "status" in page]
        failures = sorted({page["outcome"] for page in found if "outcome" in page})
        line = f"{site}: {len(found)} page{'' if len(found) == 1 else 's'}, {len(answered)} answered"
        if answered:
            line += f", {sum(bool(page.get('recognised')) for page in answered)} recognised"
        if failures:
            line += f" ({', '.join(failures)})"
        print(line)
    print(f"Kept in {kept.relative_to(ROOT) if kept.is_relative_to(ROOT) else kept}, for ADR-0010's result.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    steps: dict[str, Callable[[dict[str, Any]], int]] = {
        "bootstrap": bootstrap,
        "deploy": deploy,
        "probe": probe,
    }
    if len(args) != 1 or args[0] not in steps:
        print("usage: python -m scripts.tools.apply {bootstrap,deploy,probe}", file=sys.stderr)
        return 2
    try:
        return steps[args[0]](private_config.load())
    except private_config.MissingConfigError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
