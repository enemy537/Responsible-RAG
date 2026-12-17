# modules/

One folder per module, created by the task that owns it. Empty until then.

| Module | Task | Contents |
|---|---|---|
| `edge` | C2 | Site bucket, CloudFront, response headers |
| `dns` | C2 | Route 53 zone, ACM certificate (us-east-1) |
| `layers` | C4 | Lambda layers published from the B4 zips |
| `api` | C4 | API Gateway, API Lambda, IAM, SSM parameters |
| `data` | C3 | DynamoDB tables, uploads bucket |
| `archive` | C3 | Conversation archive bucket, archiver Lambda |
| `vectors` | C5 | S3 Vectors bucket and indexes |
| `ingest` | C5 | SQS, ingest Lambda, Transcribe permissions |
| `mail` | C5 | SES identity and DKIM |
| `observability` | C6 | Alarms, SNS, budgets, log retention |

Conventions: [../README.md](../README.md#conventions-for-modules).
