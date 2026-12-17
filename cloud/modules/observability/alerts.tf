# Alerts: AWS Budgets and CloudWatch alarms publish to the SNS topic; the alerts
# Lambda copies each notification into the `alerts` table for the admin dashboard.
# The ingest DLQ is not consumed here: its depth alarm reaches the topic, and the
# failed jobs stay in the DLQ for redrive.

data "aws_caller_identity" "current" {}

data "aws_iam_policy_document" "topic" {
  statement {
    sid       = "OwnerAccount"
    actions   = ["SNS:Publish", "SNS:Subscribe", "SNS:GetTopicAttributes"]
    resources = [aws_sns_topic.alerts.arn]
    principals {
      type        = "AWS"
      identifiers = [data.aws_caller_identity.current.account_id]
    }
  }

  statement {
    sid       = "CloudWatchAlarms"
    actions   = ["SNS:Publish"]
    resources = [aws_sns_topic.alerts.arn]
    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }

  statement {
    sid       = "Budgets"
    actions   = ["SNS:Publish"]
    resources = [aws_sns_topic.alerts.arn]
    principals {
      type        = "Service"
      identifiers = ["budgets.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_sns_topic_policy" "alerts" {
  arn    = aws_sns_topic.alerts.arn
  policy = data.aws_iam_policy_document.topic.json
}

resource "aws_cloudwatch_log_group" "alerts" {
  name              = "/aws/lambda/${var.name_prefix}-alerts"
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

resource "aws_iam_role" "alerts" {
  name               = "${var.name_prefix}-alerts"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

data "aws_iam_policy_document" "alerts" {
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.alerts.arn}:*"]
  }

  statement {
    sid       = "WriteAlerts"
    actions   = ["dynamodb:PutItem"]
    resources = [var.alerts_table_arn]
  }
}

resource "aws_iam_role_policy" "alerts" {
  name   = "alerts"
  role   = aws_iam_role.alerts.id
  policy = data.aws_iam_policy_document.alerts.json
}

resource "aws_lambda_function" "alerts" {
  function_name    = "${var.name_prefix}-alerts"
  role             = aws_iam_role.alerts.arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "lambdas.alerts_handler.handler"
  filename         = var.alerts_zip
  source_code_hash = try(filebase64sha256(var.alerts_zip), null)
  layers           = [var.deps_core_layer_arn]
  memory_size      = 256
  timeout          = 30

  environment {
    variables = {
      APP_ENV                = "aws"
      DYNAMODB__TABLE_PREFIX = var.dynamodb_table_prefix
    }
  }

  depends_on = [aws_cloudwatch_log_group.alerts, aws_iam_role_policy.alerts]
}

resource "aws_lambda_permission" "sns" {
  statement_id  = "AllowSNS"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.alerts.function_name
  principal     = "sns.amazonaws.com"
  source_arn    = aws_sns_topic.alerts.arn
}

resource "aws_sns_topic_subscription" "alerts_lambda" {
  topic_arn  = aws_sns_topic.alerts.arn
  protocol   = "lambda"
  endpoint   = aws_lambda_function.alerts.arn
  depends_on = [aws_lambda_permission.sns]
}
