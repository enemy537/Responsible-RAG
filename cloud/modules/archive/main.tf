# Bucket names are global: the account id keeps them unique and reusable after a delete.
data "aws_caller_identity" "current" {}

resource "aws_s3_bucket" "archive" {
  bucket = "${var.name_prefix}-archive-${data.aws_caller_identity.current.account_id}"
}

resource "aws_s3_bucket_public_access_block" "archive" {
  bucket                  = aws_s3_bucket.archive.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "archive" {
  bucket = aws_s3_bucket.archive.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "archive" {
  bucket = aws_s3_bucket.archive.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "archive" {
  bucket = aws_s3_bucket.archive.id

  rule {
    id     = "versions-and-tiering"
    status = "Enabled"
    filter {}

    # Erasure completes once noncurrent versions expire.
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
    transition {
      days          = 90
      storage_class = "GLACIER_IR"
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
    expiration {
      expired_object_delete_marker = true
    }
  }

  depends_on = [aws_s3_bucket_versioning.archive]
}

resource "aws_cloudwatch_log_group" "archiver" {
  name              = "/aws/lambda/${var.name_prefix}-archiver"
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

resource "aws_iam_role" "archiver" {
  name               = "${var.name_prefix}-archiver"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

data "aws_iam_policy_document" "archiver" {
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.archiver.arn}:*"]
  }

  statement {
    sid = "Streams"
    actions = [
      "dynamodb:DescribeStream",
      "dynamodb:GetRecords",
      "dynamodb:GetShardIterator",
    ]
    resources = [var.conversations_stream_arn]
  }

  statement {
    sid       = "ListStreams"
    actions   = ["dynamodb:ListStreams"]
    resources = ["*"]
  }

  statement {
    sid       = "ReadSnapshotSource"
    actions   = ["dynamodb:GetItem", "dynamodb:Query"]
    resources = [var.conversations_table_arn, var.messages_table_arn]
  }

  statement {
    sid       = "WriteArchive"
    actions   = ["s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.archive.arn}/conversations/*"]
  }
}

resource "aws_iam_role_policy" "archiver" {
  name   = "archiver"
  role   = aws_iam_role.archiver.id
  policy = data.aws_iam_policy_document.archiver.json
}

resource "aws_lambda_function" "archiver" {
  function_name    = "${var.name_prefix}-archiver"
  role             = aws_iam_role.archiver.arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "lambdas.archiver_handler.handler"
  filename         = var.artifact_path
  source_code_hash = try(filebase64sha256(var.artifact_path), null)
  layers           = [var.deps_core_layer_arn]
  memory_size      = 256
  timeout          = 60

  environment {
    variables = {
      ARCHIVE_BUCKET      = aws_s3_bucket.archive.bucket
      CONVERSATIONS_TABLE = var.conversations_table_name
      MESSAGES_TABLE      = var.messages_table_name
    }
  }

  depends_on = [aws_cloudwatch_log_group.archiver, aws_iam_role_policy.archiver]
}

# Only the conversations stream: every turn updates the conversation item, which
# triggers a full rebuild from the live tables (message items carry no user_id).
resource "aws_lambda_event_source_mapping" "archiver" {
  event_source_arn                   = var.conversations_stream_arn
  function_name                      = aws_lambda_function.archiver.arn
  starting_position                  = "TRIM_HORIZON"
  batch_size                         = 100
  maximum_batching_window_in_seconds = 5
  maximum_retry_attempts             = 5
  function_response_types            = ["ReportBatchItemFailures"]

  # Skip ephemeral items (they carry a ttl); always pass deletions through so erasure propagates.
  filter_criteria {
    filter {
      pattern = jsonencode({
        eventName = ["INSERT", "MODIFY"]
        dynamodb  = { NewImage = { ttl = [{ exists = false }] } }
      })
    }
    filter {
      pattern = jsonencode({ eventName = ["REMOVE"] })
    }
  }
}
