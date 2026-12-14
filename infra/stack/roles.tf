locals {
  lambda_trust = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
  logs = { for name in [local.mcp, local.collect] : name => "arn:aws:logs:${var.region}:${local.account_id}:log-group:/aws/lambda/${name}:*" }
}

resource "aws_iam_role" "mcp" {
  name                 = local.mcp
  assume_role_policy   = local.lambda_trust
  permissions_boundary = local.boundary_arn
}

resource "aws_iam_role_policy" "mcp" {
  name = local.mcp
  role = aws_iam_role.mcp.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Sid = "ReadTheHome", Effect = "Allow", Action = ["s3:GetObject", "s3:ListBucket"], Resource = [aws_s3_bucket.home.arn, "${aws_s3_bucket.home.arn}/home/*"] },
      { Sid = "WriteThePrivateFiles", Effect = "Allow", Action = ["s3:PutObject", "s3:DeleteObject"], Resource = ["${aws_s3_bucket.home.arn}/home/*"] },
      { Sid = "NeverTheLake", Effect = "Deny", Action = ["s3:PutObject", "s3:DeleteObject"], Resource = ["${aws_s3_bucket.home.arn}/home/lake/*"] },
      { Sid = "TheKeys", Effect = "Allow", Action = ["ssm:GetParametersByPath"], Resource = ["arn:aws:ssm:${var.region}:${local.account_id}:parameter/${var.prefix}/keys"] },
      { Sid = "TheCollector", Effect = "Allow", Action = ["lambda:InvokeFunction"], Resource = [aws_lambda_function.collect.arn] },
      { Sid = "ItsLogs", Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = [local.logs[local.mcp]] },
    ]
  })
}

resource "aws_iam_role" "collect" {
  name                 = local.collect
  assume_role_policy   = local.lambda_trust
  permissions_boundary = local.boundary_arn
}

resource "aws_iam_role_policy" "collect" {
  name = local.collect
  role = aws_iam_role.collect.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Sid = "TheHome", Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:ListBucket"], Resource = [aws_s3_bucket.home.arn, "${aws_s3_bucket.home.arn}/home/*"] },
      { Sid = "TheAlerts", Effect = "Allow", Action = ["sns:Publish"], Resource = [aws_sns_topic.alerts.arn] },
      { Sid = "ItsLogs", Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = [local.logs[local.collect]] },
    ]
  })
}

resource "aws_iam_role" "schedule" {
  name                 = "${var.prefix}-schedule"
  permissions_boundary = local.boundary_arn
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "scheduler.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "schedule" {
  name = "${var.prefix}-schedule"
  role = aws_iam_role.schedule.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "lambda:InvokeFunction", Resource = aws_lambda_function.collect.arn }]
  })
}
