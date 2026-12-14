resource "aws_iam_policy" "boundary" {
  name        = "${var.prefix}-boundary"
  description = "The most any role the deploy role creates may do (ADR-0003)."
  policy      = templatefile("${path.module}/boundary.json.tftpl", local.template_vars)
}

resource "aws_iam_policy" "deploy" {
  name        = "${var.prefix}-deploy"
  description = "What fantadamus-deploy may do: fantadamus-* only, the Denies first (ADR-0003)."
  policy      = templatefile("${path.module}/deploy.json.tftpl", local.template_vars)
}

resource "aws_iam_user" "terraform" {
  name = "${var.prefix}-terraform"
}

resource "aws_iam_user_policy" "assume_only" {
  name = "${var.prefix}-assume-deploy"
  user = aws_iam_user.terraform.name
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Resource = aws_iam_role.deploy.arn }]
  })
}

resource "aws_iam_role" "deploy" {
  name                 = "${var.prefix}-deploy"
  max_session_duration = 3600
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = aws_iam_user.terraform.arn }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "deploy" {
  role       = aws_iam_role.deploy.name
  policy_arn = aws_iam_policy.deploy.arn
}
