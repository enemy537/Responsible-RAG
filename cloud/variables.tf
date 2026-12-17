variable "project" {
  description = "Project name; prefix of every resource name (project-env-name)."
  type        = string
  default     = "responsible-rag"
}

variable "env" {
  description = "Environment name. Single environment: prod."
  type        = string
  default     = "prod"
}

variable "owner" {
  description = "Value of the owner default tag."
  type        = string
  default     = "responsible-rag"
}

variable "aws_account_id" {
  description = "The only AWS account this stack may touch (the UofC account). Terraform refuses to plan or apply with credentials for any other account."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "aws_account_id must be a 12-digit AWS account id."
  }
}

variable "region" {
  description = "Primary AWS region for all resources."
  type        = string
  default     = "us-east-2"
}

variable "domain_name" {
  description = "Apex domain served by the site (registered elsewhere; a Route 53 zone is created for it)."
  type        = string
}

variable "alert_email" {
  description = "Email that receives budget and alarm notifications."
  type        = string
}

variable "budget_thresholds_usd" {
  description = "Monthly cost thresholds (USD) at which a budget alert is sent."
  type        = list(number)
  default     = [10, 25, 50]
}

variable "rerank_region" {
  description = "Region where bedrock-agent-runtime Rerank is called (no rerank models in us-east-2)."
  type        = string
  default     = "us-west-2"
}

# Chat models are called through Bedrock's OpenAI-compatible endpoint
# (bedrock-mantle), which names them without the runtime "-1:0" suffix:
# list them with GET https://bedrock-mantle.<region>.api.aws/v1/models.
variable "model_answer" {
  description = "Bedrock model ID that writes answers."
  type        = string
  default     = "openai.gpt-oss-120b"
}

variable "model_router" {
  description = "Bedrock model ID for intent routing."
  type        = string
  default     = "openai.gpt-oss-20b"
}

variable "model_memory" {
  description = "Bedrock model ID for conversation memory summaries."
  type        = string
  default     = "openai.gpt-oss-20b"
}

variable "model_fallback" {
  description = "Bedrock model ID used when the answer model is throttled or failing."
  type        = string
  default     = "qwen.qwen3-235b-a22b-2507"
}

variable "model_embedding" {
  description = "Bedrock embedding model ID (1024 dimensions)."
  type        = string
  default     = "amazon.titan-embed-text-v2:0"
}

variable "model_rerank" {
  description = "Bedrock rerank model ID, invoked in rerank_region."
  type        = string
  default     = "amazon.rerank-v1:0"
}

variable "reserved_concurrency" {
  description = "Reserved concurrency of the API Lambda (-1 = none). Keep -1 while the account concurrency limit is 10: Lambda must leave 10 unreserved, and that limit already caps spend. After a quota increase, set e.g. 10."
  type        = number
  default     = -1
}


variable "api_zip" {
  description = "Path to the api function zip built by B4 (relative to this directory)."
  type        = string
  default     = "../backend/dist/api.zip"
}

variable "layer_zips" {
  description = "Paths to the dependency layer zips built by B4."
  type = object({
    core   = string
    api    = string
    ingest = string
  })
  default = {
    core   = "../backend/dist/layers/deps-core.zip"
    api    = "../backend/dist/layers/deps-api.zip"
    ingest = "../backend/dist/layers/deps-ingest.zip"
  }
}

variable "api_snapstart" {
  description = "Enable SnapStart on the API Lambda (decided by the B4 cold-start measurement)."
  type        = bool
  default     = false
}

variable "ingest_zip" {
  description = "Path to the ingest Lambda code zip built by `make build-lambdas`."
  type        = string
  default     = "../backend/dist/ingest.zip"
}

variable "archiver_zip" {
  description = "Path to the archiver Lambda code zip built by `make build-lambdas`."
  type        = string
  default     = "../backend/dist/archiver.zip"
}

variable "alerts_zip" {
  description = "Alerts Lambda zip; make build-lambdas writes the real path to lambda-artifacts.auto.tfvars.json."
  type        = string
  default     = "../backend/dist/alerts.zip"
}
