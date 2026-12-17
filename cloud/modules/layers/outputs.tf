output "deps_core_layer_arn" {
  description = "Versioned ARN of the deps-core layer."
  value       = aws_lambda_layer_version.this["deps-core"].arn
}

output "deps_api_layer_arn" {
  description = "Versioned ARN of the deps-api layer."
  value       = aws_lambda_layer_version.this["deps-api"].arn
}

output "deps_ingest_layer_arn" {
  description = "Versioned ARN of the deps-ingest layer."
  value       = aws_lambda_layer_version.this["deps-ingest"].arn
}
