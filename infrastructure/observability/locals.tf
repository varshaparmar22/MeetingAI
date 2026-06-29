locals {
  name_prefix = "${var.project_name}-${var.environment}"
  log_prefix  = "/meetingmind/${var.environment}"
  namespace   = "MeetingMind/${var.environment}"

  # Conditionally include EC2/RDS alarm ARNs in the dashboard alarm panel
  ec2_alarm_arns = var.ec2_instance_id != "" ? [
    aws_cloudwatch_metric_alarm.ec2_high_cpu[0].arn,
    aws_cloudwatch_metric_alarm.ec2_status_check_failed[0].arn,
  ] : []

  rds_alarm_arns = var.rds_instance_identifier != "" ? [
    aws_cloudwatch_metric_alarm.rds_high_cpu[0].arn,
    aws_cloudwatch_metric_alarm.rds_low_storage[0].arn,
    aws_cloudwatch_metric_alarm.rds_high_connections[0].arn,
    aws_cloudwatch_metric_alarm.rds_read_latency[0].arn,
  ] : []

  all_alarm_arns = concat(
    [
      aws_cloudwatch_metric_alarm.high_5xx_rate.arn,
      aws_cloudwatch_metric_alarm.high_4xx_rate.arn,
      aws_cloudwatch_metric_alarm.jobs_failing.arn,
      aws_cloudwatch_metric_alarm.llm_api_errors.arn,
      aws_cloudwatch_metric_alarm.transcribe_failures.arn,
      aws_cloudwatch_metric_alarm.s3_upload_errors.arn,
      aws_cloudwatch_metric_alarm.stripe_webhook_errors.arn,
      aws_cloudwatch_metric_alarm.excessive_rate_limiting.arn,
    ],
    local.ec2_alarm_arns,
    local.rds_alarm_arns,
  )
}
