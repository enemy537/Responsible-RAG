output "queue_url" {
  description = "QUEUE__QUEUE_URL."
  value       = aws_sqs_queue.ingest.id
}

output "queue_arn" {
  description = "For the API role's sqs:SendMessage."
  value       = aws_sqs_queue.ingest.arn
}

output "dlq_arn" {
  value = aws_sqs_queue.dlq.arn
}

output "dlq_name" {
  value = aws_sqs_queue.dlq.name
}

output "function_name" {
  description = "Ingest Lambda name (for code-only deploys)."
  value       = aws_lambda_function.ingest.function_name
}

output "log_group_name" {
  value = aws_cloudwatch_log_group.ingest.name
}
