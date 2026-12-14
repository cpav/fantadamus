resource "aws_cloudwatch_log_group" "mcp" {
  name              = "/aws/lambda/${local.mcp}"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "collect" {
  name              = "/aws/lambda/${local.collect}"
  retention_in_days = 14
}

# The zip is near Lambda's 50 MB limit for a direct upload: it goes to the bucket, under deploy/, by its hash.
resource "aws_s3_object" "package" {
  bucket = aws_s3_bucket.home.id
  key    = "deploy/${filesha256(var.package)}.zip"
  source = var.package
}

locals {
  shared = {
    FANTADAMUS_BUCKET        = aws_s3_bucket.home.bucket
    FANTADAMUS_ROOT          = "/var/task"
    FANTADAMUS_READ_FROM_AWS = var.read_from_aws
  }
}

resource "aws_lambda_function" "mcp" {
  function_name                  = local.mcp
  role                           = aws_iam_role.mcp.arn
  s3_bucket                      = aws_s3_object.package.bucket
  s3_key                         = aws_s3_object.package.key
  source_code_hash               = filebase64sha256(var.package)
  runtime                        = "python3.12"
  architectures                  = ["arm64"]
  handler                        = "run.sh"
  layers                         = [local.adapter]
  memory_size                    = 1024
  timeout                        = 60
  reserved_concurrent_executions = var.endpoint_concurrency
  environment {
    variables = merge(local.shared, {
      AWS_LAMBDA_EXEC_WRAPPER = "/opt/bootstrap"
      AWS_LWA_PORT            = "8080"
      PYTHONPATH              = "/var/task"
      FANTADAMUS_COLLECTOR    = local.collect
    })
  }
  depends_on = [aws_cloudwatch_log_group.mcp]
}

resource "aws_lambda_function" "collect" {
  function_name                  = local.collect
  role                           = aws_iam_role.collect.arn
  s3_bucket                      = aws_s3_object.package.bucket
  s3_key                         = aws_s3_object.package.key
  source_code_hash               = filebase64sha256(var.package)
  runtime                        = "python3.12"
  architectures                  = ["arm64"]
  handler                        = "fantadamus.cli.lambda_collect.handler"
  memory_size                    = 1024
  timeout                        = 300
  reserved_concurrent_executions = 1 # the lake's one writer (design C3)
  environment {
    variables = merge(local.shared, { FANTADAMUS_ALERTS_TOPIC = aws_sns_topic.alerts.arn })
  }
  depends_on = [aws_cloudwatch_log_group.collect]
}

# Public on purpose: Claude connects from Anthropic's cloud and can't sign a request; the app checks each
# player's key before any tool runs (ADR-0009).
resource "aws_lambda_function_url" "mcp" {
  function_name      = aws_lambda_function.mcp.function_name
  authorization_type = "NONE"
  invoke_mode        = "BUFFERED"
}

resource "aws_lambda_permission" "url" {
  statement_id           = "FunctionUrl"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.mcp.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "url_invoke" {
  statement_id             = "FunctionUrlInvoke"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.mcp.function_name
  principal                = "*"
  invoked_via_function_url = true
}
