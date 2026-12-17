output "region" {
  description = "Primary region; the deploy scripts point the AWS CLI at it."
  value       = var.region
}

output "name_prefix" {
  description = "Prefix applied to every resource name."
  value       = local.name_prefix
}


output "table_names" {
  description = "DynamoDB table names by logical name."
  value       = module.data.table_names
}

output "uploads_bucket" {
  description = "Transient uploads bucket."
  value       = module.data.uploads_bucket
}

output "name_servers" {
  description = "Set these 4 NS records at the registrar (docs/runbooks/dns.md)."
  value       = module.dns.name_servers
}

output "vectors_bucket" {
  description = "S3 Vectors bucket name (VECTORS__S3VECTORS_BUCKET)."
  value       = module.vectors.bucket_name
}

output "ses_from_address" {
  description = "MAIL__FROM_ADDRESS."
  value       = module.mail.from_address
}

output "alerts_topic_arn" {
  description = "SNS topic for alarms (confirm the email subscription)."
  value       = module.observability.alerts_topic_arn
}

output "site_url" {
  description = "Public site URL."
  value       = "https://${var.domain_name}"
}

output "site_bucket" {
  description = "S3 bucket the frontend build is synced to."
  value       = module.edge.site_bucket
}

output "distribution_id" {
  description = "CloudFront distribution to invalidate after a frontend deploy."
  value       = module.edge.distribution_id
}

output "api_invoke_url" {
  description = "Direct HTTP API URL (requests without the CloudFront origin header are rejected)."
  value       = module.api.invoke_url
}

output "ingest_queue_url" {
  description = "SQS ingest queue."
  value       = module.ingest.queue_url
}


output "ssm_prefix" {
  description = "SSM path prefix of the app secrets."
  value       = module.api.ssm_prefix
}

output "archive_bucket" {
  description = "Conversation archive bucket (research export reads it)."
  value       = module.archive.bucket
}
