variable "name_prefix" {
  description = "Prefix applied to every resource name."
  type        = string
}

variable "region" {
  description = "Region of the function and every AWS resource it calls (except rerank)."
  type        = string
}

variable "rerank_region" {
  description = "Region where Bedrock Rerank is called."
  type        = string
}

variable "ssm_prefix" {
  description = "SSM path prefix of the app secrets, without trailing slash."
  type        = string
  default     = "/responsible-rag"
}

variable "model_answer" {
  type = string
}

variable "model_router" {
  type = string
}

variable "model_memory" {
  type = string
}

variable "model_fallback" {
  type = string
}

variable "model_embedding" {
  type = string
}

variable "model_rerank" {
  type = string
}

variable "function_zip" {
  description = "Path to the api function zip (B4 output, package code only)."
  type        = string
}

variable "layer_arns" {
  description = "Layer version ARNs for the function (deps-core, deps-api)."
  type        = list(string)
}

variable "reserved_concurrency" {
  description = "Reserved concurrency of the API Lambda (-1 = none). Keep -1 while the account concurrency limit is 10: Lambda must leave 10 unreserved, and that limit already caps spend. After a quota increase, set e.g. 10."
  type        = number
  default     = -1
}

variable "snapstart" {
  description = "Enable SnapStart (publishes a version and routes API Gateway through the `live` alias)."
  type        = bool
  default     = false
}

variable "memory_mb" {
  type    = number
  default = 1024
}

variable "timeout_s" {
  type    = number
  default = 30
}

variable "throttle_rate" {
  description = "Default stage steady-state requests per second."
  type        = number
  default     = 10
}

variable "throttle_burst" {
  description = "Default stage burst limit."
  type        = number
  default     = 20
}

variable "log_retention_days" {
  type    = number
  default = 14
}

variable "frontend_url" {
  description = "Public site URL (used by the app for links and the Google redirect)."
  type        = string
}

# Resources owned by other modules.
variable "dynamodb_table_arns" {
  description = "ARNs of the app DynamoDB tables (index ARNs are derived)."
  type        = list(string)
}

variable "dynamodb_table_prefix" {
  description = "Value of DYNAMODB__TABLE_PREFIX."
  type        = string
}

variable "uploads_bucket_name" {
  type = string
}

variable "uploads_bucket_arn" {
  type = string
}

variable "queue_url" {
  type = string
}

variable "queue_arn" {
  type = string
}

variable "vector_bucket_name" {
  description = "S3 Vectors bucket name."
  type        = string
}

variable "vector_bucket_arn" {
  description = "S3 Vectors bucket ARN; index ARNs are <arn>/index/*."
  type        = string
}

variable "mail_from_address" {
  type = string
}

variable "ses_identity_arn" {
  description = "ARN of the SES domain identity the function may send from."
  type        = string
}
