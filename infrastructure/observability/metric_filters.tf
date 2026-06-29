# ── HTTP Error Metrics (from uvicorn access log) ─────────────────────────────
# Pattern matches the combined log format: IP - - [timestamp] "METHOD /path HTTP/1.1" STATUS_CODE bytes

resource "aws_cloudwatch_log_metric_filter" "http_5xx" {
  name           = "${local.name_prefix}-http-5xx"
  log_group_name = aws_cloudwatch_log_group.backend_access.name
  pattern        = "[ip, ident, user, timestamp, request, status_code=5*, size]"

  metric_transformation {
    name          = "HTTP5xxCount"
    namespace     = local.namespace
    value         = "1"
    default_value = "0"
    unit          = "Count"
  }
}

resource "aws_cloudwatch_log_metric_filter" "http_4xx" {
  name           = "${local.name_prefix}-http-4xx"
  log_group_name = aws_cloudwatch_log_group.backend_access.name
  pattern        = "[ip, ident, user, timestamp, request, status_code=4*, size]"

  metric_transformation {
    name          = "HTTP4xxCount"
    namespace     = local.namespace
    value         = "1"
    default_value = "0"
    unit          = "Count"
  }
}

resource "aws_cloudwatch_log_metric_filter" "http_429" {
  name           = "${local.name_prefix}-http-429"
  log_group_name = aws_cloudwatch_log_group.backend_access.name
  pattern        = "[ip, ident, user, timestamp, request, status_code=429, size]"

  metric_transformation {
    name          = "RateLimitHitCount"
    namespace     = local.namespace
    value         = "1"
    default_value = "0"
    unit          = "Count"
  }
}

# ── Meeting Pipeline Metrics (from db_workers.py) ────────────────────────────

resource "aws_cloudwatch_log_metric_filter" "job_failed" {
  name           = "${local.name_prefix}-job-failed"
  log_group_name = aws_cloudwatch_log_group.backend_worker.name
  # Matches: "Job failed", "status=failed", "processing_failed" from db_workers.py
  pattern        = "\"Job failed\" OR \"status=failed\" OR \"processing_failed\""

  metric_transformation {
    name          = "JobFailedCount"
    namespace     = local.namespace
    value         = "1"
    default_value = "0"
    unit          = "Count"
  }
}

resource "aws_cloudwatch_log_metric_filter" "job_completed" {
  name           = "${local.name_prefix}-job-completed"
  log_group_name = aws_cloudwatch_log_group.backend_worker.name
  pattern        = "\"Job completed\" OR \"status=completed\" OR \"meeting_processed\""

  metric_transformation {
    name          = "JobCompletedCount"
    namespace     = local.namespace
    value         = "1"
    default_value = "0"
    unit          = "Count"
  }
}

# ── LLM Provider Errors (Claude / OpenAI / Ollama via llm_provider.py) ───────

resource "aws_cloudwatch_log_metric_filter" "llm_api_error" {
  name           = "${local.name_prefix}-llm-api-error"
  log_group_name = aws_cloudwatch_log_group.backend_worker.name
  # Catches credit balance errors, API key failures, and timeout errors
  pattern        = "\"LLM error\" OR \"credit balance\" OR \"anthropic\" AND \"error\" OR \"openai\" AND \"error\""

  metric_transformation {
    name          = "LLMAPIErrorCount"
    namespace     = local.namespace
    value         = "1"
    default_value = "0"
    unit          = "Count"
  }
}

# ── AWS Transcribe Failures (from aws_transcribe_service.py) ─────────────────

resource "aws_cloudwatch_log_metric_filter" "transcribe_failed" {
  name           = "${local.name_prefix}-transcribe-failed"
  log_group_name = aws_cloudwatch_log_group.backend_worker.name
  # Matches failed Transcribe jobs — common cause: missing IAM permissions
  pattern        = "\"Transcription failed\" OR \"TranscriptionJobStatus\" AND \"FAILED\" OR \"aws_transcribe\" AND \"error\""

  metric_transformation {
    name          = "TranscribeFailedCount"
    namespace     = local.namespace
    value         = "1"
    default_value = "0"
    unit          = "Count"
  }
}

# ── S3 Errors (from s3_service.py / local_storage_service.py) ────────────────

resource "aws_cloudwatch_log_metric_filter" "s3_upload_error" {
  name           = "${local.name_prefix}-s3-upload-error"
  log_group_name = aws_cloudwatch_log_group.backend_app.name
  pattern        = "\"S3 upload failed\" OR \"NoSuchBucket\" OR \"AccessDenied\" AND \"s3\""

  metric_transformation {
    name          = "S3UploadErrorCount"
    namespace     = local.namespace
    value         = "1"
    default_value = "0"
    unit          = "Count"
  }
}

# ── Stripe Webhook Errors (from stripe_service.py) ───────────────────────────

resource "aws_cloudwatch_log_metric_filter" "stripe_webhook_error" {
  name           = "${local.name_prefix}-stripe-webhook-error"
  log_group_name = aws_cloudwatch_log_group.backend_app.name
  # Catches signature verification failures and subscription sync errors
  pattern        = "\"Stripe webhook\" AND (\"error\" OR \"failed\" OR \"invalid signature\")"

  metric_transformation {
    name          = "StripeWebhookErrorCount"
    namespace     = local.namespace
    value         = "1"
    default_value = "0"
    unit          = "Count"
  }
}

# ── Subscription Limit Enforcement (402 responses from subscription_service.py) ─

resource "aws_cloudwatch_log_metric_filter" "plan_limit_hit" {
  name           = "${local.name_prefix}-plan-limit-hit"
  log_group_name = aws_cloudwatch_log_group.backend_app.name
  pattern        = "[ip, ident, user, timestamp, request, status_code=402, size]"

  metric_transformation {
    name          = "PlanLimitHitCount"
    namespace     = local.namespace
    value         = "1"
    default_value = "0"
    unit          = "Count"
  }
}
