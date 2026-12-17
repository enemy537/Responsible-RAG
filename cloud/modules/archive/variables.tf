variable "name_prefix" {
  description = "Prefix applied to every resource name."
  type        = string
}

variable "artifact_path" {
  description = "Path to the archiver zip built by B4 (handler lambdas.archiver_handler.handler)."
  type        = string
}

variable "deps_core_layer_arn" {
  description = "ARN of the deps-core layer (C4 layers module)."
  type        = string
}

variable "conversations_table_arn" {
  type = string
}

variable "conversations_table_name" {
  type = string
}

variable "conversations_stream_arn" {
  type = string
}

variable "messages_table_arn" {
  type = string
}

variable "messages_table_name" {
  type = string
}

variable "log_retention_days" {
  type    = number
  default = 30
}
