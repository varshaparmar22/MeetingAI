variable "aws_region" {
  description = "AWS region where MeetingMind is deployed (CI/CD uses ap-south-1)"
  type        = string
  default     = "ap-south-1"
}

variable "environment" {
  description = "Deployment environment"
  type        = string
  default     = "production"
  validation {
    condition     = contains(["development", "staging", "production"], var.environment)
    error_message = "Environment must be development, staging, or production."
  }
}

variable "project_name" {
  description = "Project name prefix used for all resource names"
  type        = string
  default     = "meetingmind"
}

variable "alert_email" {
  description = "Email address to receive CloudWatch alarm and budget notifications"
  type        = string
}

variable "ec2_instance_id" {
  description = "EC2 instance ID running the backend Docker container (leave empty to skip EC2 alarms)"
  type        = string
  default     = ""
}

variable "rds_instance_identifier" {
  description = "RDS PostgreSQL instance identifier (leave empty to skip RDS alarms)"
  type        = string
  default     = ""
}

variable "s3_bucket_name" {
  description = "S3 bucket name used for meeting audio/video storage"
  type        = string
  default     = "meetingmind-meetings"
}

variable "monthly_budget_usd" {
  description = "Monthly AWS spend ceiling in USD — alarms fire at 75%, 90%, and 100%"
  type        = number
  default     = 500
}

variable "log_retention_days" {
  description = "CloudWatch log group retention period in days"
  type        = number
  default     = 30
  validation {
    condition     = contains([1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1827, 3653], var.log_retention_days)
    error_message = "log_retention_days must be a valid CloudWatch retention value."
  }
}

variable "rds_max_connections" {
  description = "Maximum RDS connections for the instance class (db.t3.micro=87, db.t3.small=171, db.t3.medium=341)"
  type        = number
  default     = 100
}
