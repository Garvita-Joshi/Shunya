terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

locals {
  name_prefix = "${var.project_name}-${var.environment}"
  tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}

# 1. DynamoDB single-table runtime store (sessions, events, jobs, OCC versions, TTL)
resource "aws_dynamodb_table" "runtime" {
  name         = "${local.name_prefix}-runtime"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "PK"
  range_key    = "SK"

  attribute {
    name = "PK"
    type = "S"
  }

  attribute {
    name = "SK"
    type = "S"
  }

  ttl {
    attribute_name = "ttl_epoch"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = true
  }

  server_side_encryption {
    enabled = true
  }

  tags = local.tags
}

# 2. S3 bucket for oversized DynamoDB seating plan payloads (>320 KB)
resource "aws_s3_bucket" "overflow" {
  bucket = "${local.name_prefix}-runtime-overflow"
  tags   = local.tags
}

resource "aws_s3_bucket_server_side_encryption_configuration" "overflow" {
  bucket = aws_s3_bucket.overflow.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "overflow" {
  bucket                  = aws_s3_bucket.overflow.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# 3. SQS Dead Letter Queue & primary optimisation job queue
resource "aws_sqs_queue" "optimisation_dlq" {
  name                      = "${local.name_prefix}-optimisation-dlq"
  message_retention_seconds = 1209600 # 14 days
  sqs_managed_sse_enabled   = true
  tags                      = local.tags
}

resource "aws_sqs_queue" "optimisation_jobs" {
  name                       = "${local.name_prefix}-optimisation-jobs"
  visibility_timeout_seconds = 180
  receive_wait_time_seconds  = 20
  message_retention_seconds  = 345600 # 4 days
  sqs_managed_sse_enabled    = true

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.optimisation_dlq.arn
    maxReceiveCount     = 3
  })

  tags = local.tags
}

# 4. RDS PostgreSQL (optional — create only when subnet_ids are supplied)
resource "aws_db_subnet_group" "postgres" {
  count      = length(var.subnet_ids) > 0 ? 1 : 0
  name       = "${local.name_prefix}-pg-subnets"
  subnet_ids = var.subnet_ids
  tags       = local.tags
}

resource "aws_db_instance" "postgres" {
  count                  = length(var.subnet_ids) > 0 ? 1 : 0
  identifier             = "${local.name_prefix}-postgres"
  engine                 = "postgres"
  engine_version         = "16.4"
  instance_class         = var.db_instance_class
  allocated_storage      = 20
  max_allocated_storage  = 100
  storage_encrypted      = true
  db_name                = "shunya"
  username               = var.db_username
  password               = var.db_password
  db_subnet_group_name   = aws_db_subnet_group.postgres[0].name
  vpc_security_group_ids = var.security_group_ids
  backup_retention_period = 7
  skip_final_snapshot    = false
  final_snapshot_identifier = "${local.name_prefix}-postgres-final"
  publicly_accessible    = false
  tags                   = local.tags
}

# 5. Least-privilege IAM policy for API & Worker task roles
resource "aws_iam_policy" "app_runtime" {
  name        = "${local.name_prefix}-app-runtime-policy"
  description = "Least-privilege access for Shunya API and SQS worker to DynamoDB, SQS, and S3 overflow bucket."

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "DynamoDBRuntimeAccess"
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:DeleteItem",
          "dynamodb:Query",
          "dynamodb:DescribeTable"
        ]
        Resource = [aws_dynamodb_table.runtime.arn]
      },
      {
        Sid    = "SQSJobQueueAccess"
        Effect = "Allow"
        Action = [
          "sqs:SendMessage",
          "sqs:ReceiveMessage",
          "sqs:DeleteMessage",
          "sqs:ChangeMessageVisibility",
          "sqs:GetQueueAttributes"
        ]
        Resource = [
          aws_sqs_queue.optimisation_jobs.arn,
          aws_sqs_queue.optimisation_dlq.arn
        ]
      },
      {
        Sid    = "S3OverflowAccess"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject"
        ]
        Resource = ["${aws_s3_bucket.overflow.arn}/*"]
      }
    ]
  })
}
