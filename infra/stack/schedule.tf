resource "aws_scheduler_schedule" "collect" {
  #checkov:skip=CKV_AWS_297:its input is a fixed {due = true}, no secret; a customer key costs 1 USD a month
  name                = local.collect
  schedule_expression = var.schedule
  flexible_time_window {
    mode = "OFF"
  }
  target {
    arn      = aws_lambda_function.collect.arn
    role_arn = aws_iam_role.schedule.arn
    input    = jsonencode({ due = true })
    retry_policy {
      maximum_retry_attempts = 0 # the next run reads what's due anyway
    }
  }
}
