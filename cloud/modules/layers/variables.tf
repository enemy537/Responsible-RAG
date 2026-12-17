variable "name_prefix" {
  description = "Prefix applied to every resource name."
  type        = string
}

variable "deps_core_zip" {
  description = "Path to the deps-core layer zip (B4 output)."
  type        = string
}

variable "deps_api_zip" {
  description = "Path to the deps-api layer zip (B4 output)."
  type        = string
}

variable "deps_ingest_zip" {
  description = "Path to the deps-ingest layer zip (B4 output)."
  type        = string
}
