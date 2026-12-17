output "invoke_url" {
  description = "Default execute-api endpoint (protected by the origin header)."
  value       = aws_apigatewayv2_api.this.api_endpoint
}

output "api_origin_domain" {
  description = "Host of the HTTP API, for the CloudFront /api/* origin."
  value       = replace(aws_apigatewayv2_api.this.api_endpoint, "https://", "")
}

output "origin_verify_header_name" {
  value = local.origin_header
}

output "origin_verify_secret" {
  description = "Value CloudFront must send in the origin header (also stored in SSM)."
  value       = random_password.origin_verify.result
  sensitive   = true
}

output "api_id" {
  value = aws_apigatewayv2_api.this.id
}

output "function_name" {
  value = aws_lambda_function.api.function_name
}

output "function_arn" {
  value = aws_lambda_function.api.arn
}

output "role_arn" {
  value = aws_iam_role.api.arn
}

output "log_group_name" {
  value = aws_cloudwatch_log_group.api.name
}

output "ssm_prefix" {
  description = "SSM path prefix of the app secrets (scripts/ssm-secrets.sh reads it)."
  value       = var.ssm_prefix
}
