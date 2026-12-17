variable "name_prefix" {
  description = "Prefix applied to every resource name."
  type        = string
}

variable "alert_email" {
  description = "Email that receives alarm and budget notifications."
  type        = string
}

variable "budget_thresholds_usd" {
  description = "Monthly cost thresholds (USD). The largest is the budget limit; the forecast alert fires at it."
  type        = list(number)

  validation {
    condition     = length(var.budget_thresholds_usd) > 0
    error_message = "Provide at least one threshold."
  }
}

variable "api_id" {
  description = "API Gateway HTTP API id (5xx alarm)."
  type        = string
}

variable "lambda_function_names" {
  description = "Names of the Lambda functions to alarm on (api, ingest, archiver)."
  type        = list(string)
}

variable "bedrock_model_id" {
  description = "Answer model ID watched for InvocationThrottles."
  type        = string
}

variable "alerts_zip" {
  description = "Path to the alerts Lambda zip (written by make build-lambdas)."
  type        = string
}

variable "deps_core_layer_arn" {
  type = string
}

variable "alerts_table_arn" {
  type = string
}

variable "dynamodb_table_prefix" {
  description = "Physical table name prefix, e.g. \"rrag-prod-\"."
  type        = string
}

variable "log_retention_days" {
  type    = number
  default = 30
}
