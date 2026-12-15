resource "aws_cloudwatch_log_group" "mcp" {
  #checkov:skip=CKV_AWS_338:14 days by design: enough to look into a round, without keeping who asked what for a year
  #checkov:skip=CKV_AWS_158:CloudWatch encrypts logs at rest by default; a customer key costs 1 USD a month
  name              = "/aws/lambda/${local.mcp}"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "collect" {
  #checkov:skip=CKV_AWS_338:14 days by design: enough to look into a round, without keeping who asked what for a year
  #checkov:skip=CKV_AWS_158:CloudWatch encrypts logs at rest by default; a customer key costs 1 USD a month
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
  #checkov:skip=CKV_AWS_50:one function per request, nothing to trace across; tracing would need X-Ray rights in the role and the boundary
  #checkov:skip=CKV_AWS_117:no private resource to reach; inside a VPC it would need a NAT gateway, about 35 USD a month, to reach AWS and the sites
  #checkov:skip=CKV_AWS_173:its variables hold names and addresses, no secret (the keys' hashes are in SSM); Lambda encrypts them at rest with its own key
  #checkov:skip=CKV_AWS_272:only the owner's `make deploy` uploads the zip, built from the lock; signing would need AWS Signer
  #checkov:skip=CKV_AWS_116:called synchronously through its URL: a failure goes back to the caller, never to a queue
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
  reserved_concurrent_executions = var.reserve_concurrency ? var.endpoint_concurrency : -1
  environment {
    variables = merge(local.shared, {
      AWS_LAMBDA_EXEC_WRAPPER = "/opt/bootstrap"
      AWS_LWA_PORT            = "8080"
      PYTHONPATH              = "/var/task"
      FANTADAMUS_COLLECTOR    = var.reserve_concurrency ? local.collect : "" # unreserved: only the schedule collects
    })
  }
  depends_on = [aws_cloudwatch_log_group.mcp]
}

resource "aws_lambda_function" "collect" {
  #checkov:skip=CKV_AWS_50:one function per request, nothing to trace across; tracing would need X-Ray rights in the role and the boundary
  #checkov:skip=CKV_AWS_117:no private resource to reach; inside a VPC it would need a NAT gateway, about 35 USD a month, to reach AWS and the sites
  #checkov:skip=CKV_AWS_173:its variables hold names and addresses, no secret (the keys' hashes are in SSM); Lambda encrypts them at rest with its own key
  #checkov:skip=CKV_AWS_272:only the owner's `make deploy` uploads the zip, built from the lock; signing would need AWS Signer
  #checkov:skip=CKV_AWS_116:the schedule calls it every 15 minutes, with no retry: the next run reads what's due anyway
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
  reserved_concurrent_executions = var.reserve_concurrency ? 1 : -1 # the lake's one writer (design C3)
  environment {
    variables = merge(local.shared, { FANTADAMUS_ALERTS_TOPIC = aws_sns_topic.alerts.arn })
  }
  depends_on = [aws_cloudwatch_log_group.collect]
}

# Public on purpose: Claude connects from Anthropic's cloud and can't sign a request; the app checks each
# player's key before any tool runs (ADR-0009).
resource "aws_lambda_function_url" "mcp" {
  #checkov:skip=CKV_AWS_258:Claude's custom connectors can't sign AWS requests: each request carries a player's key, which the function checks (ADR-0009)
  function_name      = aws_lambda_function.mcp.function_name
  authorization_type = "NONE"
  invoke_mode        = "BUFFERED"
}

resource "aws_lambda_permission" "url" {
  #checkov:skip=CKV_AWS_301:the function URL is public by design; every request needs a player's key (ADR-0009)
  statement_id           = "FunctionUrl"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.mcp.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "url_invoke" {
  #checkov:skip=CKV_AWS_301:the function URL is public by design; every request needs a player's key (ADR-0009)
  statement_id             = "FunctionUrlInvoke"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.mcp.function_name
  principal                = "*"
  invoked_via_function_url = true
}
