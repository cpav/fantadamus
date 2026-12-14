data "aws_caller_identity" "current" {}

locals {
  account_id   = data.aws_caller_identity.current.account_id
  boundary_arn = "arn:aws:iam::${local.account_id}:policy/${var.prefix}-boundary"
  template_vars = {
    account_id    = local.account_id
    region        = var.region
    prefix        = var.prefix
    boundary_arn  = local.boundary_arn
    layer_account = var.layer_account
  }
}
