resource "aws_scheduler_schedule" "collect" {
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
