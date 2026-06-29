output "dashboard_url" {
  description = "Direct link to the CloudWatch observability dashboard"
  value       = "https://${var.aws_region}.console.aws.amazon.com/cloudwatch/home?region=${var.aws_region}#dashboards:name=${aws_cloudwatch_dashboard.meetingmind.dashboard_name}"
}

output "critical_alert_topic_arn" {
  description = "SNS topic ARN for critical alarms — add to PagerDuty or Slack if needed"
  value       = aws_sns_topic.critical.arn
}

output "warning_alert_topic_arn" {
  description = "SNS topic ARN for warning alarms"
  value       = aws_sns_topic.warning.arn
}

output "budget_alert_topic_arn" {
  description = "SNS topic ARN for AWS cost budget alerts"
  value       = aws_sns_topic.budget.arn
}

output "log_group_names" {
  description = "All CloudWatch log group names — use these in the CloudWatch agent config on EC2"
  value = {
    backend_app    = aws_cloudwatch_log_group.backend_app.name
    backend_worker = aws_cloudwatch_log_group.backend_worker.name
    backend_access = aws_cloudwatch_log_group.backend_access.name
    rds            = aws_cloudwatch_log_group.rds.name
    transcribe     = aws_cloudwatch_log_group.transcribe.name
    ec2_docker     = aws_cloudwatch_log_group.ec2_docker.name
  }
}

output "custom_metrics_namespace" {
  description = "CloudWatch namespace for all MeetingMind custom metrics"
  value       = local.namespace
}

output "monthly_budget_arn" {
  description = "AWS Budget ARN for the monthly spend limit"
  value       = aws_budgets_budget.monthly.arn
}
