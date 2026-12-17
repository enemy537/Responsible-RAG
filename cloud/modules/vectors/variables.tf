variable "name_prefix" {
  description = "Prefix of every resource name."
  type        = string
}

variable "index_names" {
  description = "Vector indexes to create (knowledge base and user profiles)."
  type        = list(string)
  default     = ["kb-chunks", "profiles-chunks"] # S3 Vectors index names need >= 3 chars; must match backend cfg.vectors.s3vectors_*_index
}

variable "dimension" {
  description = "Embedding dimension (Titan Text Embeddings v2, 1024)."
  type        = number
  default     = 1024
}
