terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  fn_name       = "${var.name_prefix}-api"
  origin_header = "x-origin-verify"
  account_id    = data.aws_caller_identity.current.account_id
  partition     = data.aws_partition.current.partition
  # With SnapStart the integration must target a published version (alias).
  invoke_arn = var.snapstart ? aws_lambda_alias.live[0].invoke_arn : aws_lambda_function.api.invoke_arn
  qualifier  = var.snapstart ? aws_lambda_alias.live[0].name : null
}

# ── Secrets (SSM SecureString) ───────────────────────────────────────────────
# Real values are set out-of-band (aws ssm put-parameter --overwrite); Terraform
# only creates the placeholders and never reverts them.
resource "aws_ssm_parameter" "secret" {
  for_each = toset(["jwt_secret", "google_client_id", "google_client_secret", "admin_password"])

  name  = "${var.ssm_prefix}/${each.key}"
  type  = "SecureString"
  value = "CHANGE_ME"

  lifecycle {
    ignore_changes = [value]
  }
}

# Shared with CloudFront (C2). The value necessarily lands in tfstate; keep the state
# bucket private and encrypted.
resource "random_password" "origin_verify" {
  length  = 48
  special = false
}

resource "aws_ssm_parameter" "origin_verify" {
  name  = "${var.ssm_prefix}/origin_verify"
  type  = "SecureString"
  value = random_password.origin_verify.result
}

# ── Function ─────────────────────────────────────────────────────────────────
resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.fn_name}"
  retention_in_days = var.log_retention_days
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "api" {
  name               = local.fn_name
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

data "aws_iam_policy_document" "api" {
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.api.arn}:*"]
  }

  # Foundation models, plus the cross-region inference profile form if one is used.
  statement {
    sid     = "BedrockInvoke"
    actions = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
    resources = concat(
      [for m in distinct([var.model_answer, var.model_router, var.model_memory, var.model_fallback, var.model_embedding]) :
      "arn:${local.partition}:bedrock:${var.region}::foundation-model/${m}"],
      ["arn:${local.partition}:bedrock:${var.region}:${local.account_id}:inference-profile/*"],
    )
  }

  # OpenAI-compatible endpoint (bedrock-mantle.<region>.api.aws). UNVERIFIED action
  # names; see task Notes.
  statement {
    sid       = "BedrockMantle"
    actions   = ["bedrock-mantle:CreateInference", "bedrock-mantle:Get*", "bedrock-mantle:List*"]
    resources = ["arn:${local.partition}:bedrock-mantle:${var.region}:${local.account_id}:project/*"]
  }

  # bedrock:Rerank supports no resource-level permissions: it must be granted on "*".
  # The model it calls is still checked through InvokeModel below.
  statement {
    sid       = "BedrockRerankApi"
    actions   = ["bedrock:Rerank"]
    resources = ["*"]
  }

  statement {
    sid       = "BedrockRerankModel"
    actions   = ["bedrock:InvokeModel"]
    resources = ["arn:${local.partition}:bedrock:${var.rerank_region}::foundation-model/${var.model_rerank}"]
  }

  statement {
    sid       = "S3VectorsQuery"
    actions   = ["s3vectors:QueryVectors", "s3vectors:GetVectors", "s3vectors:GetIndex"]
    resources = [var.vector_bucket_arn, "${var.vector_bucket_arn}/index/*"]
  }

  statement {
    sid     = "DynamoDB"
    actions = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:DeleteItem", "dynamodb:Query", "dynamodb:BatchGetItem", "dynamodb:BatchWriteItem", "dynamodb:TransactWriteItems", "dynamodb:Scan"]
    resources = concat(var.dynamodb_table_arns,
    [for a in var.dynamodb_table_arns : "${a}/index/*"])
  }

  statement {
    sid = "UploadsMultipart"
    actions = [
      "s3:PutObject", "s3:GetObject", "s3:DeleteObject",
      "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts",
    ]
    resources = ["${var.uploads_bucket_arn}/*"]
  }

  statement {
    sid       = "UploadsList"
    actions   = ["s3:ListBucketMultipartUploads"]
    resources = [var.uploads_bucket_arn]
  }

  statement {
    sid       = "QueueSend"
    actions   = ["sqs:SendMessage"]
    resources = [var.queue_arn]
  }

  statement {
    sid     = "MailSend"
    actions = ["ses:SendEmail", "ses:SendRawEmail"]
    # SES authorises the sender identity and, while the account is in the SES sandbox,
    # every recipient identity too: scope to this account's identities, not one ARN.
    resources = [
      var.ses_identity_arn,
      "arn:${local.partition}:ses:${var.region}:${local.account_id}:identity/*",
    ]
  }

  statement {
    sid     = "Secrets"
    actions = ["ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath"]
    # GetParametersByPath is authorised on the path itself; the others on each parameter.
    resources = [
      "arn:${local.partition}:ssm:${var.region}:${local.account_id}:parameter${var.ssm_prefix}",
      "arn:${local.partition}:ssm:${var.region}:${local.account_id}:parameter${var.ssm_prefix}/*",
    ]
  }
}

resource "aws_iam_role_policy" "api" {
  name   = "api"
  role   = aws_iam_role.api.id
  policy = data.aws_iam_policy_document.api.json
}

resource "aws_lambda_function" "api" {
  function_name = local.fn_name
  role          = aws_iam_role.api.arn
  runtime       = "python3.13"
  architectures = ["arm64"]
  handler       = "lambdas.api_handler.handler"
  memory_size   = var.memory_mb
  timeout       = var.timeout_s

  filename         = var.function_zip
  source_code_hash = filebase64sha256(var.function_zip)
  layers           = var.layer_arns

  reserved_concurrent_executions = var.reserved_concurrency
  publish                        = var.snapstart

  dynamic "snap_start" {
    for_each = var.snapstart ? [1] : []
    content {
      apply_on = "PublishedVersions"
    }
  }

  environment {
    variables = {
      APP_ENV                   = "aws"
      FRONTEND_URL              = var.frontend_url
      BLOB__BUCKET              = var.uploads_bucket_name
      QUEUE__QUEUE_URL          = var.queue_url
      VECTORS__S3VECTORS_BUCKET = var.vector_bucket_name
      DYNAMODB__TABLE_PREFIX    = var.dynamodb_table_prefix
      MAIL__FROM_ADDRESS        = var.mail_from_address
      LLM__ANSWER_MODEL         = var.model_answer
      LLM__ROUTER_MODEL         = var.model_router
      LLM__MEMORY_MODEL         = var.model_memory
      LLM__FALLBACK_MODEL       = var.model_fallback
      EMBEDDINGS__MODEL         = var.model_embedding
      RERANK__MODEL             = var.model_rerank
      RERANK__REGION            = var.rerank_region
      # Secrets are not injected as env values (they would land in state); the app
      # reads these SSM parameters at init.
      SSM_PREFIX                = var.ssm_prefix
      ORIGIN_VERIFY_HEADER      = local.origin_header
      AUTH__GOOGLE_REDIRECT_URI = "${var.frontend_url}/api/v1/auth/google/callback"
    }
  }

  depends_on = [aws_cloudwatch_log_group.api, aws_iam_role_policy.api]
}

resource "aws_lambda_alias" "live" {
  count            = var.snapstart ? 1 : 0
  name             = "live"
  function_name    = aws_lambda_function.api.function_name
  function_version = aws_lambda_function.api.version
}

# ── HTTP API ─────────────────────────────────────────────────────────────────
resource "aws_cloudwatch_log_group" "access" {
  name              = "/aws/apigateway/${local.fn_name}"
  retention_in_days = var.log_retention_days
}

resource "aws_apigatewayv2_api" "this" {
  name          = local.fn_name
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = aws_apigatewayv2_api.this.id
  integration_type       = "AWS_PROXY"
  integration_uri        = local.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 29000
}

resource "aws_apigatewayv2_route" "api" {
  api_id    = aws_apigatewayv2_api.this.id
  route_key = "ANY /api/{proxy+}"
  target    = "integrations/${aws_apigatewayv2_integration.lambda.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.this.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_rate_limit  = var.throttle_rate
    throttling_burst_limit = var.throttle_burst
  }

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.access.arn
    format = jsonencode({
      requestId      = "$context.requestId"
      ip             = "$context.identity.sourceIp"
      requestTime    = "$context.requestTime"
      routeKey       = "$context.routeKey"
      status         = "$context.status"
      responseLength = "$context.responseLength"
      integrationMs  = "$context.integrationLatency"
      error          = "$context.error.message"
    })
  }
}

resource "aws_lambda_permission" "apigw" {
  statement_id  = "AllowHttpApiInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  qualifier     = local.qualifier
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.this.execution_arn}/*/*"
}
