provider "aws" {
  region              = var.region
  allowed_account_ids = [var.aws_account_id] # refuse any other account

  default_tags {
    tags = local.tags
  }
}

# CloudFront certificates must live in us-east-1 (C2).
provider "aws" {
  alias               = "us_east_1"
  region              = "us-east-1"
  allowed_account_ids = [var.aws_account_id]

  default_tags {
    tags = local.tags
  }
}

# Bedrock Rerank is called here (IAM scoping in C4 only).
provider "aws" {
  alias               = "us_west_2"
  region              = "us-west-2"
  allowed_account_ids = [var.aws_account_id]

  default_tags {
    tags = local.tags
  }
}

locals {
  name_prefix = "${var.project}-${var.env}" # every resource: "${local.name_prefix}-<name>"
  tags = {
    project = var.project
    env     = var.env
    owner   = var.owner
  }
}

# Module wiring. Modules take shared inputs as plain variables and never read root variables.
# Lambda artifacts come from `make build-lambdas` (backend/dist/, task B4).

module "dns" {
  source      = "./modules/dns"
  domain_name = var.domain_name
  providers   = { aws.us_east_1 = aws.us_east_1 }
}

module "layers" {
  source          = "./modules/layers"
  name_prefix     = local.name_prefix
  deps_core_zip   = var.layer_zips.core
  deps_api_zip    = var.layer_zips.api
  deps_ingest_zip = var.layer_zips.ingest
}

module "data" {
  source       = "./modules/data"
  name_prefix  = local.name_prefix
  site_origins = ["https://${var.domain_name}", "https://www.${var.domain_name}", "http://localhost:5173"]
}

module "vectors" {
  source      = "./modules/vectors"
  name_prefix = local.name_prefix
}

module "mail" {
  source      = "./modules/mail"
  domain_name = var.domain_name
  zone_id     = module.dns.zone_id
}

module "observability" {
  source                = "./modules/observability"
  name_prefix           = local.name_prefix
  alert_email           = var.alert_email
  budget_thresholds_usd = var.budget_thresholds_usd
  api_id                = module.api.api_id
  lambda_function_names = [module.api.function_name, module.ingest.function_name, module.archive.function_name]
  bedrock_model_id      = var.model_answer
  alerts_zip            = var.alerts_zip
  deps_core_layer_arn   = module.layers.deps_core_layer_arn
  alerts_table_arn      = module.data.table_arns["alerts"]
  dynamodb_table_prefix = "${local.name_prefix}-"
}

module "ingest" {
  source              = "./modules/ingest"
  name_prefix         = local.name_prefix
  region              = var.region
  lambda_zip_path     = var.ingest_zip
  layer_arns          = [module.layers.deps_core_layer_arn, module.layers.deps_ingest_layer_arn]
  uploads_bucket_name = module.data.uploads_bucket
  uploads_bucket_arn  = module.data.uploads_bucket_arn
  dynamodb_table_arns = [module.data.table_arns["sources"], module.data.table_arns["alerts"], module.data.table_arns["users"]]
  table_prefix        = "${local.name_prefix}-"
  vectors_bucket_name = module.vectors.bucket_name
  vector_index_arns   = values(module.vectors.index_arns)
  embedding_model     = var.model_embedding
  alarm_topic_arn     = module.observability.alerts_topic_arn
}

module "archive" {
  source                   = "./modules/archive"
  name_prefix              = local.name_prefix
  artifact_path            = var.archiver_zip
  deps_core_layer_arn      = module.layers.deps_core_layer_arn
  conversations_table_arn  = module.data.table_arns["conversations"]
  conversations_table_name = module.data.table_names["conversations"]
  conversations_stream_arn = module.data.conversations_stream_arn
  messages_table_arn       = module.data.table_arns["messages"]
  messages_table_name      = module.data.table_names["messages"]
}

module "api" {
  source                = "./modules/api"
  name_prefix           = local.name_prefix
  region                = var.region
  rerank_region         = var.rerank_region
  model_answer          = var.model_answer
  model_router          = var.model_router
  model_memory          = var.model_memory
  model_fallback        = var.model_fallback
  model_embedding       = var.model_embedding
  model_rerank          = var.model_rerank
  function_zip          = var.api_zip
  layer_arns            = [module.layers.deps_core_layer_arn, module.layers.deps_api_layer_arn]
  reserved_concurrency  = var.reserved_concurrency
  snapstart             = var.api_snapstart
  frontend_url          = "https://${var.domain_name}"
  dynamodb_table_arns   = values(module.data.table_arns)
  dynamodb_table_prefix = "${local.name_prefix}-"
  uploads_bucket_name   = module.data.uploads_bucket
  uploads_bucket_arn    = module.data.uploads_bucket_arn
  queue_url             = module.ingest.queue_url
  queue_arn             = module.ingest.queue_arn
  vector_bucket_name    = module.vectors.bucket_name
  vector_bucket_arn     = module.vectors.bucket_arn
  mail_from_address     = module.mail.from_address
  ses_identity_arn      = module.mail.identity_arn
}

module "edge" {
  source               = "./modules/edge"
  name_prefix          = local.name_prefix
  domain_name          = var.domain_name
  zone_id              = module.dns.zone_id
  certificate_arn      = module.dns.certificate_arn
  api_origin_domain    = module.api.api_origin_domain
  origin_verify_secret = module.api.origin_verify_secret
}
