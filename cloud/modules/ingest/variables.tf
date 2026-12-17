variable "name_prefix" {
  description = "Prefix of every resource name."
  type        = string
}

variable "region" {
  description = "Region of the Lambda, Bedrock embeddings and Transcribe."
  type        = string
}

variable "lambda_zip_path" {
  description = "Path to the ingest function zip (package + lambdas/ingest_handler.py)."
  type        = string
}

variable "layer_arns" {
  description = "Layer version ARNs: deps-core and deps-ingest."
  type        = list(string)
}

variable "uploads_bucket_name" {
  description = "Transient uploads bucket (raw files in, transcripts/ prefix out)."
  type        = string
}

variable "uploads_bucket_arn" {
  type = string
}

variable "dynamodb_table_arns" {
  description = "ARNs of the tables the worker writes (sources, alerts)."
  type        = list(string)
}

variable "table_prefix" {
  description = "DYNAMODB__TABLE_PREFIX."
  type        = string
}

variable "vectors_bucket_name" {
  description = "S3 vector bucket name."
  type        = string
}

variable "vector_index_arns" {
  description = "ARNs of the vector indexes the worker writes."
  type        = list(string)
}

variable "embedding_model" {
  description = "Bedrock embedding model ID."
  type        = string
}

variable "alarm_topic_arn" {
  description = "SNS topic notified when the DLQ has messages (from observability). Null = alarm without actions."
  type        = string
  default     = null
}

variable "log_retention_days" {
  type    = number
  default = 14
}

variable "extra_environment" {
  description = "Additional Lambda environment variables."
  type        = map(string)
  default     = {}
}
