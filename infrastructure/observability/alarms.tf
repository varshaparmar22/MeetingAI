# ── API Error Rate Alarms ─────────────────────────────────────────────────────

resource "aws_cloudwatch_metric_alarm" "high_5xx_rate" {
  alarm_name          = "${local.name_prefix}-high-5xx-rate"
  alarm_description   = "Backend 5xx errors > 10 in 5 min. Likely: unhandled exception, DB connection failure, or worker crash. Check /meetingmind/${var.environment}/backend/app logs."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "HTTP5xxCount"
  namespace           = local.namespace
  period              = 300
  statistic           = "Sum"
  threshold           = 10
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.critical.arn]
  ok_actions          = [aws_sns_topic.critical.arn]
}

resource "aws_cloudwatch_metric_alarm" "high_4xx_rate" {
  alarm_name          = "${local.name_prefix}-high-4xx-rate"
  alarm_description   = "Backend 4xx errors > 50 in 10 min. Possible auth issues, bad JWT tokens, or misconfigured client. Check X-Workspace-ID header usage."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "HTTP4xxCount"
  namespace           = local.namespace
  period              = 300
  statistic           = "Sum"
  threshold           = 50
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.warning.arn]
  ok_actions          = [aws_sns_topic.warning.arn]
}

resource "aws_cloudwatch_metric_alarm" "excessive_rate_limiting" {
  alarm_name          = "${local.name_prefix}-excessive-rate-limiting"
  alarm_description   = "429 rate-limit responses > 100 in 5 min. Possible abuse or burst from a single client. Check slowapi logs and IP patterns."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "RateLimitHitCount"
  namespace           = local.namespace
  period              = 300
  statistic           = "Sum"
  threshold           = 100
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.warning.arn]
  ok_actions          = [aws_sns_topic.warning.arn]
}

# ── Meeting Pipeline Alarms ───────────────────────────────────────────────────

resource "aws_cloudwatch_metric_alarm" "jobs_failing" {
  alarm_name          = "${local.name_prefix}-jobs-failing"
  alarm_description   = "5+ meeting-processing jobs failed in 15 min. Check: LLM API credits, AWS Transcribe IAM perms (transcribe:StartTranscriptionJob), S3 credentials. Run: SELECT * FROM async_jobs WHERE status='failed' ORDER BY updated_at DESC LIMIT 10;"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = "JobFailedCount"
  namespace           = local.namespace
  period              = 900
  statistic           = "Sum"
  threshold           = 5
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.critical.arn]
  ok_actions          = [aws_sns_topic.critical.arn]
}

resource "aws_cloudwatch_metric_alarm" "llm_api_errors" {
  alarm_name          = "${local.name_prefix}-llm-api-errors"
  alarm_description   = "LLM API errors detected. Check Claude/OpenAI API key and credit balance. The Anthropic account may need top-up (known blocker from project setup)."
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = "LLMAPIErrorCount"
  namespace           = local.namespace
  period              = 300
  statistic           = "Sum"
  threshold           = 3
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.warning.arn]
  ok_actions          = [aws_sns_topic.warning.arn]
}

resource "aws_cloudwatch_metric_alarm" "transcribe_failures" {
  alarm_name          = "${local.name_prefix}-transcribe-failures"
  alarm_description   = "AWS Transcribe jobs failing. Verify IAM has: transcribe:StartTranscriptionJob + transcribe:GetTranscriptionJob. Also check audio format — only mp3/wav/m4a supported."
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = "TranscribeFailedCount"
  namespace           = local.namespace
  period              = 300
  statistic           = "Sum"
  threshold           = 3
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.warning.arn]
  ok_actions          = [aws_sns_topic.warning.arn]
}

# ── Storage Alarms ────────────────────────────────────────────────────────────

resource "aws_cloudwatch_metric_alarm" "s3_upload_errors" {
  alarm_name          = "${local.name_prefix}-s3-upload-errors"
  alarm_description   = "S3 upload errors detected. Check IAM has s3:PutObject on the meetingmind-meetings bucket. Verify AWS_ACCESS_KEY_ID and AWS_S3_BUCKET_NAME in .env."
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = "S3UploadErrorCount"
  namespace           = local.namespace
  period              = 300
  statistic           = "Sum"
  threshold           = 3
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.warning.arn]
  ok_actions          = [aws_sns_topic.warning.arn]
}

# ── Billing / Stripe Alarms ───────────────────────────────────────────────────

resource "aws_cloudwatch_metric_alarm" "stripe_webhook_errors" {
  alarm_name          = "${local.name_prefix}-stripe-webhook-errors"
  alarm_description   = "Stripe webhook errors detected. Subscription state may be out of sync with Stripe. Check STRIPE_WEBHOOK_SECRET and review POST /billing/webhook handler logs."
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = "StripeWebhookErrorCount"
  namespace           = local.namespace
  period              = 300
  statistic           = "Sum"
  threshold           = 2
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.warning.arn]
  ok_actions          = [aws_sns_topic.warning.arn]
}

# ── EC2 Alarms (only created when ec2_instance_id is provided) ───────────────

resource "aws_cloudwatch_metric_alarm" "ec2_high_cpu" {
  count               = var.ec2_instance_id != "" ? 1 : 0
  alarm_name          = "${local.name_prefix}-ec2-high-cpu"
  alarm_description   = "EC2 CPU > 80% for 10 min. Backend uvicorn workers may be overloaded by concurrent transcription polls. Consider scaling to t3.large or adding a second EC2."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "CPUUtilization"
  namespace           = "AWS/EC2"
  period              = 300
  statistic           = "Average"
  threshold           = 80
  treat_missing_data  = "breaching"
  dimensions = {
    InstanceId = var.ec2_instance_id
  }
  alarm_actions = [aws_sns_topic.warning.arn]
  ok_actions    = [aws_sns_topic.warning.arn]
}

resource "aws_cloudwatch_metric_alarm" "ec2_status_check_failed" {
  count               = var.ec2_instance_id != "" ? 1 : 0
  alarm_name          = "${local.name_prefix}-ec2-status-check"
  alarm_description   = "EC2 status check failed — instance is unresponsive. The API and background worker are both down. Consider enabling EC2 auto-recovery."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "StatusCheckFailed"
  namespace           = "AWS/EC2"
  period              = 60
  statistic           = "Maximum"
  threshold           = 0
  treat_missing_data  = "breaching"
  dimensions = {
    InstanceId = var.ec2_instance_id
  }
  alarm_actions = [aws_sns_topic.critical.arn]
  ok_actions    = [aws_sns_topic.critical.arn]
}

# ── RDS Alarms (only created when rds_instance_identifier is provided) ────────

resource "aws_cloudwatch_metric_alarm" "rds_high_cpu" {
  count               = var.rds_instance_identifier != "" ? 1 : 0
  alarm_name          = "${local.name_prefix}-rds-high-cpu"
  alarm_description   = "RDS CPU > 80% for 10 min. Likely cause: missing index on async_jobs or meetings table, or N+1 queries from the workspace member endpoint. Run EXPLAIN ANALYZE."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "CPUUtilization"
  namespace           = "AWS/RDS"
  period              = 300
  statistic           = "Average"
  threshold           = 80
  treat_missing_data  = "breaching"
  dimensions = {
    DBInstanceIdentifier = var.rds_instance_identifier
  }
  alarm_actions = [aws_sns_topic.warning.arn]
  ok_actions    = [aws_sns_topic.warning.arn]
}

resource "aws_cloudwatch_metric_alarm" "rds_low_storage" {
  count               = var.rds_instance_identifier != "" ? 1 : 0
  alarm_name          = "${local.name_prefix}-rds-low-storage"
  alarm_description   = "RDS free storage < 2 GB. Transcripts and summaries stored as TEXT can grow quickly at scale. Expand storage before writes fail."
  comparison_operator = "LessThanThreshold"
  evaluation_periods  = 1
  metric_name         = "FreeStorageSpace"
  namespace           = "AWS/RDS"
  period              = 300
  statistic           = "Average"
  threshold           = 2147483648 # 2 GB in bytes
  treat_missing_data  = "breaching"
  dimensions = {
    DBInstanceIdentifier = var.rds_instance_identifier
  }
  alarm_actions = [aws_sns_topic.critical.arn]
  ok_actions    = [aws_sns_topic.critical.arn]
}

resource "aws_cloudwatch_metric_alarm" "rds_high_connections" {
  count               = var.rds_instance_identifier != "" ? 1 : 0
  alarm_name          = "${local.name_prefix}-rds-high-connections"
  alarm_description   = "RDS connections > 80% of max (${var.rds_max_connections}). The SQLAlchemy pool is configured pool_size=10/max_overflow=20 per worker. Two uvicorn workers = up to 60 connections. Tune pool or upgrade instance class."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "DatabaseConnections"
  namespace           = "AWS/RDS"
  period              = 300
  statistic           = "Average"
  threshold           = var.rds_max_connections * 0.8
  treat_missing_data  = "notBreaching"
  dimensions = {
    DBInstanceIdentifier = var.rds_instance_identifier
  }
  alarm_actions = [aws_sns_topic.warning.arn]
  ok_actions    = [aws_sns_topic.warning.arn]
}

resource "aws_cloudwatch_metric_alarm" "rds_read_latency" {
  count               = var.rds_instance_identifier != "" ? 1 : 0
  alarm_name          = "${local.name_prefix}-rds-read-latency"
  alarm_description   = "RDS read latency > 200ms for 15 min. Transcript and summary fetches may be slow. Add partial indexes on meetings(workspace_id) WHERE deleted_at IS NULL."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 3
  metric_name         = "ReadLatency"
  namespace           = "AWS/RDS"
  period              = 300
  statistic           = "Average"
  threshold           = 0.2 # 200ms
  treat_missing_data  = "notBreaching"
  dimensions = {
    DBInstanceIdentifier = var.rds_instance_identifier
  }
  alarm_actions = [aws_sns_topic.warning.arn]
  ok_actions    = [aws_sns_topic.warning.arn]
}
