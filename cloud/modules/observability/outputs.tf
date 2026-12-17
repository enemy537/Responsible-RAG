output "alerts_topic_arn" {
  description = "SNS topic for alarms (C5 DLQ alarm, optional D2 alert writer)."
  value       = aws_sns_topic.alerts.arn
}

output "alerts_function_name" {
  value = aws_lambda_function.alerts.function_name
}
