output "endpoint_url" {
  description = "The connector's address: add `mcp` to it, as `make deploy` prints it."
  value       = aws_lambda_function_url.mcp.function_url
}

output "bucket" {
  value = aws_s3_bucket.home.bucket
}

output "collector" {
  value = aws_lambda_function.collect.function_name
}
