# Monthly AWS spend budget — alarms at 75%, 90%, and 100% of the configured limit.
# Project cost breakdown at $500/mo: ~$470 infra + ~$16 Claude + ~$14 S3 + misc.
resource "aws_budgets_budget" "monthly" {
  name         = "${local.name_prefix}-monthly-budget"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name   = "TagKeyValue"
    values = ["user:Project$${var.project_name}"]
  }

  # 75% — forecast warning: spending is on track to exceed budget
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 75
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_sns_topic_arns  = [aws_sns_topic.budget.arn]
  }

  # 90% — actual spend warning: nearly at limit
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 90
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_sns_topic_arns  = [aws_sns_topic.budget.arn]
  }

  # 100% — budget breached: review Transcribe/LLM usage and free-tier limits
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_sns_topic_arns  = [aws_sns_topic.budget.arn]
  }
}

# Per-service budgets for the two highest variable costs:
# AWS Transcribe at $0.024/min and LLM API calls grow with meeting volume.

resource "aws_budgets_budget" "transcribe" {
  name         = "${local.name_prefix}-transcribe-budget"
  budget_type  = "COST"
  limit_amount = "200" # $200/mo cap — 8,333 minutes of transcription
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name   = "Service"
    values = ["Amazon Transcribe"]
  }

  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 80
    threshold_type            = "PERCENTAGE"
    notification_type         = "ACTUAL"
    subscriber_sns_topic_arns = [aws_sns_topic.budget.arn]
  }
}
