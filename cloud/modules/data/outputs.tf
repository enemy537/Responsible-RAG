locals {
  tables = {
    users         = aws_dynamodb_table.users
    conversations = aws_dynamodb_table.conversations
    messages      = aws_dynamodb_table.messages
    sources       = aws_dynamodb_table.sources
    feedback      = aws_dynamodb_table.feedback
    alerts        = aws_dynamodb_table.alerts
    rate_limits   = aws_dynamodb_table.rate_limits
  }
}

output "table_names" {
  description = "Table name by logical name (users, conversations, messages, sources, feedback, alerts, rate_limits)."
  value       = { for k, t in local.tables : k => t.name }
}

output "table_arns" {
  description = "Table ARN by logical name."
  value       = { for k, t in local.tables : k => t.arn }
}

output "conversations_stream_arn" {
  value = aws_dynamodb_table.conversations.stream_arn
}


output "uploads_bucket" {
  description = "Uploads bucket name."
  value       = aws_s3_bucket.uploads.bucket
}

output "uploads_bucket_arn" {
  value = aws_s3_bucket.uploads.arn
}
