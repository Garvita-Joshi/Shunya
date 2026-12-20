output "dynamodb_table_name" {
  value = aws_dynamodb_table.runtime.name
}

output "dynamodb_table_arn" {
  value = aws_dynamodb_table.runtime.arn
}

output "sqs_queue_url" {
  value = aws_sqs_queue.optimisation_jobs.url
}

output "sqs_dlq_url" {
  value = aws_sqs_queue.optimisation_dlq.url
}

output "s3_overflow_bucket" {
  value = aws_s3_bucket.overflow.bucket
}

output "rds_endpoint" {
  value = length(aws_db_instance.postgres) > 0 ? aws_db_instance.postgres[0].endpoint : null
}

output "iam_policy_arn" {
  value = aws_iam_policy.app_runtime.arn
}
