output "state_bucket" {
  value = aws_s3_bucket.state.bucket
}

output "deploy_role_arn" {
  value = aws_iam_role.deploy.arn
}

output "terraform_user" {
  value = aws_iam_user.terraform.name
}

output "boundary_arn" {
  value = aws_iam_policy.boundary.arn
}

output "budget_name" {
  value = aws_budgets_budget.monthly.name
}
