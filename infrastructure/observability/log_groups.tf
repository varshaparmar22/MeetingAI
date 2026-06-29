# FastAPI application logs — structured JSON output from the backend
resource "aws_cloudwatch_log_group" "backend_app" {
  name              = "${local.log_prefix}/backend/app"
  retention_in_days = var.log_retention_days
}

# Background worker logs — job processing, transcription, summarisation
# db_workers.py emits per-job status, cost, and error details here
resource "aws_cloudwatch_log_group" "backend_worker" {
  name              = "${local.log_prefix}/backend/worker"
  retention_in_days = var.log_retention_days
}

# HTTP access logs from uvicorn (combined log format)
# Used to derive 4xx/5xx counts and rate-limit metrics
resource "aws_cloudwatch_log_group" "backend_access" {
  name              = "${local.log_prefix}/backend/access"
  retention_in_days = var.log_retention_days
}

# RDS PostgreSQL slow query and error logs
resource "aws_cloudwatch_log_group" "rds" {
  name              = "${local.log_prefix}/rds/postgresql"
  retention_in_days = var.log_retention_days
}

# AWS Transcribe job event logs (forwarded via EventBridge or CloudWatch Logs agent)
resource "aws_cloudwatch_log_group" "transcribe" {
  name              = "${local.log_prefix}/transcribe"
  retention_in_days = var.log_retention_days
}

# Docker container stdout/stderr from the EC2 host (via CloudWatch agent)
resource "aws_cloudwatch_log_group" "ec2_docker" {
  name              = "${local.log_prefix}/ec2/docker"
  retention_in_days = var.log_retention_days
}
