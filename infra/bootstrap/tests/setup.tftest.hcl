# Offline: a mock AWS provider, and the account fixed (mvp-online R2.1, R2.2; ADR-0002).
mock_provider "aws" {
  override_data {
    target = data.aws_caller_identity.current
    values = { account_id = "123456789012" }
  }
  # Well-formed ARNs for what the provider checks; the mock would otherwise invent random strings.
  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::123456789012:policy/fantadamus-mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/fantadamus-deploy" }
  }
  mock_resource "aws_iam_user" {
    defaults = { arn = "arn:aws:iam::123456789012:user/fantadamus-terraform" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::fantadamus-tfstate-123456789012" }
  }
}

variables {
  budget_email = "owner@example.org"
}

run "the_state_bucket_is_private_encrypted_versioned_and_tls_only" {
  command = apply # against the mock provider: nothing reaches AWS

  assert {
    condition     = aws_s3_bucket.state.bucket == "fantadamus-tfstate-123456789012"
    error_message = "the state bucket is named fantadamus-tfstate-<account>"
  }
  assert {
    condition     = aws_s3_bucket_versioning.state.versioning_configuration[0].status == "Enabled"
    error_message = "the state bucket is versioned"
  }
  assert {
    condition     = one(one(aws_s3_bucket_server_side_encryption_configuration.state.rule).apply_server_side_encryption_by_default).sse_algorithm == "AES256"
    error_message = "the state bucket is encrypted"
  }
  assert {
    condition = alltrue([
      aws_s3_bucket_public_access_block.state.block_public_acls,
      aws_s3_bucket_public_access_block.state.block_public_policy,
      aws_s3_bucket_public_access_block.state.ignore_public_acls,
      aws_s3_bucket_public_access_block.state.restrict_public_buckets,
    ])
    error_message = "the state bucket blocks every public access"
  }
  assert {
    condition     = jsondecode(aws_s3_bucket_policy.state.policy).Statement[0].Condition.Bool["aws:SecureTransport"] == "false"
    error_message = "the state bucket refuses requests without TLS"
  }
}

run "the_deploy_role_is_assumed_only_by_the_terraform_user_for_an_hour" {
  command = apply # against the mock provider: nothing reaches AWS

  assert {
    condition     = aws_iam_role.deploy.name == "fantadamus-deploy" && aws_iam_role.deploy.max_session_duration == 3600
    error_message = "the deploy role is fantadamus-deploy, with sessions of at most one hour"
  }
  assert {
    condition     = jsondecode(aws_iam_user_policy.assume_only.policy).Statement[0].Action == "sts:AssumeRole"
    error_message = "the terraform user may only assume the deploy role"
  }
  assert {
    condition     = length(jsondecode(aws_iam_user_policy.assume_only.policy).Statement) == 1
    error_message = "the terraform user has nothing but the assume"
  }
}

run "the_policies_render_and_deny_first" {
  command = apply # against the mock provider: nothing reaches AWS

  assert {
    condition     = length([for s in jsondecode(aws_iam_policy.deploy.policy).Statement : s if s.Effect == "Deny"]) == 5
    error_message = "the deploy policy keeps its five Deny statements"
  }
  assert {
    condition     = [for s in jsondecode(aws_iam_policy.deploy.policy).Statement : s.Condition.StringNotEquals["iam:PermissionsBoundary"] if s.Sid == "EveryRoleBounded"][0] == "arn:aws:iam::123456789012:policy/fantadamus-boundary"
    error_message = "a role without the boundary is refused"
  }
  assert {
    condition     = alltrue([for s in jsondecode(aws_iam_policy.boundary.policy).Statement : s.Effect == "Allow"])
    error_message = "the boundary only allows; anything else is denied by it"
  }
}

run "the_budget_alarm_watches_the_project_tag" {
  command = apply # against the mock provider: nothing reaches AWS

  assert {
    condition     = aws_budgets_budget.monthly.limit_amount == "10" && aws_budgets_budget.monthly.limit_unit == "USD"
    error_message = "the budget is 10 USD a month by default"
  }
  assert {
    condition     = toset(one(aws_budgets_budget.monthly.cost_filter).values) == toset(["user:Project$fantadamus"])
    error_message = "the budget counts only what carries Project=fantadamus"
  }
  assert {
    condition     = length(aws_budgets_budget.monthly.notification) == 4
    error_message = "the budget notifies at 50, 80 and 100 percent actual, and 100 percent forecast"
  }
}
