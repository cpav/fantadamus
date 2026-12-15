# Offline: a mock AWS provider (mvp-online R3.4, R4.5, R7.2, R7.4; ADR-0002).
mock_provider "aws" {
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/fantadamus-mock" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::fantadamus-home-123456789012" }
  }
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:eu-north-1:123456789012:fantadamus-alerts" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:eu-north-1:123456789012:function:fantadamus-mock" }
  }
}

variables {
  account_id   = "123456789012"
  package      = "tests/empty.zip"
  alert_emails = { owner = "owner@example.org", friend = "friend@example.org" }
}

run "the_home_bucket_is_private_encrypted_versioned_and_tls_only" {
  command = apply # against the mock provider: nothing reaches AWS

  assert {
    condition     = aws_s3_bucket.home.bucket == "fantadamus-home-123456789012"
    error_message = "the home's bucket is fantadamus-home-<account>"
  }
  assert {
    condition     = aws_s3_bucket_versioning.home.versioning_configuration[0].status == "Enabled"
    error_message = "the home's bucket is versioned"
  }
  assert {
    condition     = one(one(aws_s3_bucket_server_side_encryption_configuration.home.rule).apply_server_side_encryption_by_default).sse_algorithm == "AES256"
    error_message = "the home's bucket is encrypted"
  }
  assert {
    condition = alltrue([
      aws_s3_bucket_public_access_block.home.block_public_acls,
      aws_s3_bucket_public_access_block.home.block_public_policy,
      aws_s3_bucket_public_access_block.home.ignore_public_acls,
      aws_s3_bucket_public_access_block.home.restrict_public_buckets,
    ])
    error_message = "the home's bucket blocks every public access"
  }
  assert {
    condition     = jsondecode(aws_s3_bucket_policy.home.policy).Statement[0].Condition.Bool["aws:SecureTransport"] == "false"
    error_message = "the home's bucket refuses requests without TLS"
  }
}

run "the_endpoint_is_capped_and_runs_the_app_through_the_adapter" {
  command = apply # against the mock provider: nothing reaches AWS

  assert {
    condition     = aws_lambda_function.mcp.reserved_concurrent_executions == 4 && aws_lambda_function.mcp.timeout == 60
    error_message = "the endpoint serves at most four requests at once, each within a minute"
  }
  assert {
    condition     = tolist(aws_lambda_function.mcp.architectures) == tolist(["arm64"]) && aws_lambda_function.mcp.handler == "run.sh"
    error_message = "the endpoint runs run.sh on arm64"
  }
  assert {
    condition     = tolist(aws_lambda_function.mcp.layers) == tolist(["arn:aws:lambda:eu-north-1:753240598075:layer:LambdaAdapterLayerArm64:30"])
    error_message = "the endpoint runs uvicorn through AWS's web adapter, version 30"
  }
  assert {
    condition     = aws_lambda_function.mcp.environment[0].variables["FANTADAMUS_READ_FROM_AWS"] == ""
    error_message = "no site is read from AWS until ADR-0010's result names it"
  }
  assert {
    condition     = startswith(aws_lambda_function.mcp.s3_key, "deploy/") && aws_lambda_function.mcp.s3_key == aws_lambda_function.collect.s3_key
    error_message = "both Lambdas run the one zip, from the bucket's deploy/ folder"
  }
  assert {
    condition     = aws_lambda_function_url.mcp.authorization_type == "NONE"
    error_message = "the URL is public: the app checks each player's key (ADR-0009)"
  }
  assert {
    condition     = aws_lambda_permission.url_invoke.invoked_via_function_url == true
    error_message = "the public invoke is allowed only through the function URL"
  }
}

run "the_collector_is_the_one_writer_on_its_schedule" {
  command = apply # against the mock provider: nothing reaches AWS

  assert {
    condition     = aws_lambda_function.collect.reserved_concurrent_executions == 1
    error_message = "one collector at a time: the lake has one writer"
  }
  assert {
    condition     = aws_scheduler_schedule.collect.schedule_expression == "rate(15 minutes)"
    error_message = "the schedule runs every 15 minutes, and collect --due decides what's due"
  }
  assert {
    condition     = jsondecode(one(aws_scheduler_schedule.collect.target).input) == { due = true }
    error_message = "the schedule asks for what's due"
  }
  assert {
    condition     = contains([for s in jsondecode(aws_iam_role_policy.mcp.policy).Statement : s.Sid if s.Effect == "Deny"], "NeverTheLake")
    error_message = "the endpoint may never write the lake"
  }
  assert {
    condition     = alltrue([for role in [aws_iam_role.mcp, aws_iam_role.collect, aws_iam_role.schedule] : role.permissions_boundary == "arn:aws:iam::123456789012:policy/fantadamus-boundary"])
    error_message = "every role carries the boundary"
  }
  assert {
    condition     = aws_cloudwatch_log_group.mcp.retention_in_days == 14 && aws_cloudwatch_log_group.collect.retention_in_days == 14
    error_message = "the logs are kept two weeks"
  }
}

run "each_player_gets_their_own_alerts" {
  command = apply # against the mock provider: nothing reaches AWS

  assert {
    condition     = length(aws_sns_topic_subscription.player) == 2
    error_message = "one subscription per player"
  }
  assert {
    condition     = jsondecode(aws_sns_topic_subscription.player["friend"].filter_policy) == { user = ["friend"] }
    error_message = "a player's subscription takes only their alerts"
  }
}

run "without_reserved_concurrency_both_functions_are_unreserved" {
  command = apply # against the mock provider: nothing reaches AWS

  variables {
    reserve_concurrency = false
  }

  assert {
    condition     = aws_lambda_function.mcp.reserved_concurrent_executions == -1 && aws_lambda_function.collect.reserved_concurrent_executions == -1
    error_message = "with the account's quota at 10, AWS allows no reservation: both run unreserved, the account's limit bounding a flood"
  }
  assert {
    condition     = aws_lambda_function.mcp.environment[0].variables["FANTADAMUS_COLLECTOR"] == ""
    error_message = "unreserved, the endpoint never invokes the collector: only the schedule runs it, so the lake keeps one writer"
  }
}
