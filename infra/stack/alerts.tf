resource "aws_sns_topic" "alerts" {
  #checkov:skip=CKV_AWS_26:an alert says only that a call changed, no secret; a KMS key would need KMS rights in the collector's role and the boundary
  name = "${var.prefix}-alerts"
}

# One subscription per player, filtered to the alerts the collector sends with their user (design C6).
resource "aws_sns_topic_subscription" "player" {
  for_each            = nonsensitive(toset(keys(var.alert_emails)))
  topic_arn           = aws_sns_topic.alerts.arn
  protocol            = "email"
  endpoint            = var.alert_emails[each.key]
  filter_policy_scope = "MessageAttributes"
  filter_policy       = jsonencode({ user = [each.key] })
}
