data "aws_caller_identity" "current" {
  count = var.account_id == null ? 1 : 0
}

locals {
  account_id   = var.account_id != null ? var.account_id : data.aws_caller_identity.current[0].account_id
  boundary_arn = "arn:aws:iam::${local.account_id}:policy/${var.prefix}-boundary"
  home         = "${var.prefix}-home-${local.account_id}"
  mcp          = "${var.prefix}-mcp"
  collect      = "${var.prefix}-collect"
  adapter      = "arn:aws:lambda:${var.region}:${var.layer_account}:layer:LambdaAdapterLayerArm64:${var.layer_version}"
}
