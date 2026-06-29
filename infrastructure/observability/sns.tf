# Critical alerts — immediate action required (backend crash, EC2 down, DB full)
resource "aws_sns_topic" "critical" {
  name = "${local.name_prefix}-critical-alerts"
}

resource "aws_sns_topic_subscription" "critical_email" {
  topic_arn = aws_sns_topic.critical.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# Warning alerts — review within business hours (high error rates, slow DB, etc.)
resource "aws_sns_topic" "warning" {
  name = "${local.name_prefix}-warning-alerts"
}

resource "aws_sns_topic_subscription" "warning_email" {
  topic_arn = aws_sns_topic.warning.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# Budget alerts — cost overrun notifications
resource "aws_sns_topic" "budget" {
  name = "${local.name_prefix}-budget-alerts"
}

resource "aws_sns_topic_subscription" "budget_email" {
  topic_arn = aws_sns_topic.budget.arn
  protocol  = "email"
  endpoint  = var.alert_email
}
