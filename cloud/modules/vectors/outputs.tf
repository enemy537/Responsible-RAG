output "bucket_name" {
  description = "Vector bucket name (VECTORS__S3VECTORS_BUCKET)."
  value       = aws_s3vectors_vector_bucket.this.vector_bucket_name
}

output "bucket_arn" {
  value = aws_s3vectors_vector_bucket.this.vector_bucket_arn
}

output "index_arns" {
  description = "Index name => ARN, for IAM policies."
  value       = { for name, idx in aws_s3vectors_index.this : name => idx.index_arn }
}
