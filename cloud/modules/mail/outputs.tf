output "identity_arn" {
  description = "SES identity ARN, for the API role's ses:SendEmail scope."
  value       = aws_sesv2_email_identity.domain.arn
}

output "from_address" {
  description = "MAIL__FROM_ADDRESS."
  value       = "${var.from_local_part}@${var.domain_name}"
}
