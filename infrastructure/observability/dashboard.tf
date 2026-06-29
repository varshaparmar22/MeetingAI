resource "aws_cloudwatch_dashboard" "meetingmind" {
  dashboard_name = "${local.name_prefix}-observability"

  dashboard_body = jsonencode({
    widgets = [

      # ── Row 0: Header ──────────────────────────────────────────────────────
      {
        type   = "text"
        x      = 0
        y      = 0
        width  = 24
        height = 2
        properties = {
          markdown = "# MeetingMind AI — Observability Dashboard\n**Environment:** ${var.environment} | **Region:** ${var.aws_region} | **Stack:** FastAPI + PostgreSQL + S3 + AWS Transcribe + Stripe\n\nPipeline: Upload → S3 → async_jobs queue → db_workers → Whisper/AWS Transcribe → Claude/OpenAI → completed"
        }
      },

      # ── Row 1: API Health ─────────────────────────────────────────────────
      {
        type   = "text"
        x      = 0
        y      = 2
        width  = 24
        height = 1
        properties = {
          markdown = "## API Health"
        }
      },

      {
        type   = "metric"
        x      = 0
        y      = 3
        width  = 8
        height = 6
        properties = {
          title   = "HTTP Error Counts (5 min)"
          view    = "timeSeries"
          stacked = false
          metrics = [
            ["${local.namespace}", "HTTP5xxCount", { label = "5xx Server Errors", color = "#d62728" }],
            ["${local.namespace}", "HTTP4xxCount", { label = "4xx Client Errors", color = "#ff7f0e" }],
            ["${local.namespace}", "RateLimitHitCount", { label = "429 Rate Limited", color = "#9467bd" }],
            ["${local.namespace}", "PlanLimitHitCount", { label = "402 Plan Limit", color = "#e377c2" }],
          ]
          period = 300
          stat   = "Sum"
          region = var.aws_region
        }
      },

      {
        type   = "metric"
        x      = 8
        y      = 3
        width  = 8
        height = 6
        properties = {
          title   = "Meeting Pipeline — Job Outcomes"
          view    = "timeSeries"
          stacked = false
          metrics = [
            ["${local.namespace}", "JobCompletedCount", { label = "Completed", color = "#2ca02c" }],
            ["${local.namespace}", "JobFailedCount", { label = "Failed", color = "#d62728" }],
            ["${local.namespace}", "TranscribeFailedCount", { label = "Transcribe Failed", color = "#ff7f0e" }],
            ["${local.namespace}", "LLMAPIErrorCount", { label = "LLM API Errors", color = "#9467bd" }],
          ]
          period = 300
          stat   = "Sum"
          region = var.aws_region
        }
      },

      {
        type   = "metric"
        x      = 16
        y      = 3
        width  = 8
        height = 6
        properties = {
          title   = "Integration Errors"
          view    = "timeSeries"
          stacked = false
          metrics = [
            ["${local.namespace}", "S3UploadErrorCount", { label = "S3 Upload Errors", color = "#8c564b" }],
            ["${local.namespace}", "StripeWebhookErrorCount", { label = "Stripe Webhook Errors", color = "#e377c2" }],
          ]
          period = 300
          stat   = "Sum"
          region = var.aws_region
        }
      },

      # ── Row 2: Infrastructure ─────────────────────────────────────────────
      {
        type   = "text"
        x      = 0
        y      = 9
        width  = 24
        height = 1
        properties = {
          markdown = "## Infrastructure Health"
        }
      },

      {
        type   = "metric"
        x      = 0
        y      = 10
        width  = 8
        height = 6
        properties = {
          title  = "EC2 CPU Utilization (%)"
          view   = "timeSeries"
          metrics = [
            ["AWS/EC2", "CPUUtilization", "InstanceId", var.ec2_instance_id, { label = "CPU %", color = "#1f77b4" }]
          ]
          period = 300
          stat   = "Average"
          region = var.aws_region
          yAxis  = { left = { min = 0, max = 100 } }
          annotations = {
            horizontal = [{ value = 80, label = "Alarm (80%)", color = "#d62728" }]
          }
        }
      },

      {
        type   = "metric"
        x      = 8
        y      = 10
        width  = 8
        height = 6
        properties = {
          title  = "RDS CPU Utilization (%)"
          view   = "timeSeries"
          metrics = [
            ["AWS/RDS", "CPUUtilization", "DBInstanceIdentifier", var.rds_instance_identifier, { label = "CPU %", color = "#ff7f0e" }]
          ]
          period = 300
          stat   = "Average"
          region = var.aws_region
          yAxis  = { left = { min = 0, max = 100 } }
          annotations = {
            horizontal = [{ value = 80, label = "Alarm (80%)", color = "#d62728" }]
          }
        }
      },

      {
        type   = "metric"
        x      = 16
        y      = 10
        width  = 8
        height = 6
        properties = {
          title  = "RDS Database Connections"
          view   = "timeSeries"
          metrics = [
            ["AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier", var.rds_instance_identifier, { label = "Active Connections", color = "#2ca02c" }]
          ]
          period = 300
          stat   = "Average"
          region = var.aws_region
          annotations = {
            horizontal = [{ value = var.rds_max_connections * 0.8, label = "80% of max", color = "#ff7f0e" }]
          }
        }
      },

      # ── Row 3: Storage & AWS Services ────────────────────────────────────
      {
        type   = "text"
        x      = 0
        y      = 16
        width  = 24
        height = 1
        properties = {
          markdown = "## Storage & AWS Services"
        }
      },

      {
        type   = "metric"
        x      = 0
        y      = 17
        width  = 8
        height = 6
        properties = {
          title  = "S3 Meeting Storage (bytes)"
          view   = "timeSeries"
          metrics = [
            ["AWS/S3", "BucketSizeBytes", "BucketName", var.s3_bucket_name, "StorageType", "StandardStorage", { label = "Total Size", color = "#1f77b4" }]
          ]
          period = 86400 # S3 storage metrics are reported daily
          stat   = "Average"
          region = var.aws_region
        }
      },

      {
        type   = "metric"
        x      = 8
        y      = 17
        width  = 8
        height = 6
        properties = {
          title  = "RDS Free Storage (bytes)"
          view   = "timeSeries"
          metrics = [
            ["AWS/RDS", "FreeStorageSpace", "DBInstanceIdentifier", var.rds_instance_identifier, { label = "Free Storage", color = "#2ca02c" }]
          ]
          period = 300
          stat   = "Average"
          region = var.aws_region
          annotations = {
            horizontal = [{ value = 2147483648, label = "2 GB alarm", color = "#d62728" }]
          }
        }
      },

      {
        type   = "metric"
        x      = 16
        y      = 17
        width  = 8
        height = 6
        properties = {
          title  = "AWS Transcribe Requests"
          view   = "timeSeries"
          metrics = [
            ["AWS/Transcribe", "SuccessfulRequestCount", { label = "Successful", color = "#2ca02c" }],
            ["AWS/Transcribe", "ThrottledCount", { label = "Throttled", color = "#ff7f0e" }],
          ]
          period = 300
          stat   = "Sum"
          region = var.aws_region
        }
      },

      # ── Row 4: Alarm Status Summary ───────────────────────────────────────
      {
        type   = "text"
        x      = 0
        y      = 23
        width  = 24
        height = 1
        properties = {
          markdown = "## Alarm Status"
        }
      },

      {
        type   = "alarm"
        x      = 0
        y      = 24
        width  = 24
        height = 5
        properties = {
          title  = "All MeetingMind Alarms"
          alarms = local.all_alarm_arns
        }
      },

    ]
  })
}
