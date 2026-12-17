output "bucket" {
  description = "Archive bucket name."
  value       = aws_s3_bucket.archive.bucket
}

output "bucket_arn" {
  value = aws_s3_bucket.archive.arn
}

output "function_name" {
  value = aws_lambda_function.archiver.function_name
}
