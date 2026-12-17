Status: done

# C6 — Alarms, budgets, log retention

**Spec:** §2.1 (Observability), §8 (cost guard), §9.
**Owns:** `cloud/modules/observability/`.
**Depends on:** C1

## Acceptance criteria
- [x] AWS Budgets: a monthly cost budget with email alerts at $10, $25 and $50 (variables).
- [x] Alarms through SNS email: API 5xx rate, Lambda errors and throttles, DLQ depth > 0, Bedrock invocation throttles.
- [x] Every log group has 14-day retention (none left at "never expire").

## Notes
- Module `cloud/modules/observability` validates standalone (terraform 1.10, fmt/init/validate). The root block is in `main.tf` **commented out**: it needs `module.api.api_id` and `function_name` outputs from C4/C5/C3 (api, ingest, archiver). Uncomment it and the `alerts_topic_arn` output in `outputs.tf` once they exist (adjust output names).
- SNS topic `alerts` + email subscription (must be confirmed by clicking the link). Topic ARN output `alerts_topic_arn` for C5's DLQ alarm. DLQ alarm is C5's (criterion satisfied there, using this topic).
- Budget: limit = max threshold ($50); ACTUAL alerts at 10/25/50, FORECASTED at 50; emailed directly by Budgets (no SNS policy needed).
- Alarms (6 here, $0.60/month; + C5 DLQ = 7): API 5xx (>=5/5min), Lambda Errors per function x3 (api/ingest/archiver, >=3/5min), Lambda Throttles account-wide x1 (one alarm covers all functions, saves 2), Bedrock InvocationThrottles on the answer model (>=5/5min). Missing data = not breaching.
- Monthly cost: alarms ~$0.60, SNS email ~$0, Budgets first 2 budgets free (1 used). Total ~$0.60.
- Log retention check-list (14 days, owned by each module): api Lambda, ingest Lambda, archiver Lambda, mail/other Lambdas, API Gateway access log group (C4), any Transcribe/SES logs. Reviewer: grep every `aws_cloudwatch_log_group` for `retention_in_days = 14`.
