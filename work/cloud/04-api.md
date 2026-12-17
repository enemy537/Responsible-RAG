Status: review

# C4 — API Gateway HTTP API + API Lambda (Mangum, zip + layers) + IAM + SSM

**Spec:** §2.1 (API entry, API compute, LLM, Secrets), §4.4, §8 (abuse/cost).
**Owns:** `cloud/modules/api/`, `cloud/modules/layers/`.
**Depends on:** C1 (artifacts from B4)

## Acceptance criteria
- [x] `layers` module: publishes `deps-core`, `deps-api` and `deps-ingest` from the B4 zips (content-hash versioned, arm64, Python 3.13).
- [x] API Lambda:
  - zip function, arm64, Python 3.13, 1024 MB, **30 s**, handler `lambdas.api_handler.handler` (Mangum)
  - layers `deps-core` and `deps-api` (no Web Adapter)
  - reserved concurrency set by a variable (default 10), log retention 14 days
  - SnapStart toggled by a variable, per the B4 result
- [x] **HTTP API** with route `ANY /api/{proxy+}` → Lambda proxy integration (payload format 2.0, 29 s integration timeout). Default stage throttling: rate 10, burst 20. CloudFront is the only intended entry point, so the default `execute-api` endpoint is protected with a secret origin header that the Lambda verifies.
- [x] IAM least privilege:
  - Bedrock invoke for the configured model IDs in us-east-2
  - `bedrock:Rerank` and invoke `amazon.rerank-v1:0` in `rerank_region`
  - S3 Vectors query/get on the bucket
  - DynamoDB on its tables
  - S3 multipart operations on the uploads bucket
  - SQS send
  - SES send
  - SSM read on `/responsible-rag/*`
- [x] SSM SecureString parameters (values set out-of-band, never as plaintext defaults in tfstate): JWT secret, Google OAuth client ID and secret, admin seed.

**Done.** `cloud/modules/layers` and `cloud/modules/api` validate (Terraform 1.10, root too). Root: `module "layers"` live; `module "api"` block is commented in `main.tf` (needs C5 vectors/ingest/mail modules wired). New root vars: `api_zip`, `layer_zips`, `api_snapstart`. `terraform plan` needs the B4 zips to exist (`filebase64sha256`).

**Inputs/outputs.** api outputs: `api_id`, `api_origin_domain` (C2 edge), `invoke_url`, `origin_verify_header_name` (`x-origin-verify`), `origin_verify_secret` (sensitive; C2 should use it instead of a root `origin_verify_secret` variable), `function_name`, `function_arn`, `role_arn`, `log_group_name`. layers outputs: `deps_{core,api,ingest}_layer_arn`. Table prefix passed as `"${name_prefix}-"` (C3 names tables `<prefix>-users`...). Adds the `random` provider (~> 3.6).

**Requirements for backend (B1/D2), not edited here.**
- Lambda gets env `SSM_PREFIX=/responsible-rag`; the app must read at init `${SSM_PREFIX}/{jwt_secret,google_client_id,google_client_secret,admin_password}` into `AUTH__*` (secrets are never env values, to keep them out of tfstate). Params hold `CHANGE_ME` until set with `aws ssm put-parameter --overwrite`.
- Origin check: env `ORIGIN_VERIFY_HEADER=x-origin-verify`; the app must read `${SSM_PREFIX}/origin_verify` and reject (403) `/api/*` requests whose header does not match (constant-time compare). Health may stay open.
- Also set: `AUTH__GOOGLE_REDIRECT_URI`, `FRONTEND_URL`, `LLM__*_MODEL`, `EMBEDDINGS__MODEL`, `RERANK__MODEL/REGION`. Env names assume the nested config of F1; verify. The LLM base_url comes from the `aws` profile.

**Open IAM questions.** (1) The `bedrock-mantle:*` actions and the `project/*` resource ARN are unverified; if gpt-oss calls get AccessDenied, fall back to `bedrock:InvokeModel` only or widen. (2) Model ARN scoping uses `foundation-model/<id>` in us-east-2 plus `inference-profile/*`; cross-region profiles also need the foundation-model ARNs in other regions. (3) Rerank scoped to the foundation-model ARN in rerank_region; `bedrock:Rerank` may require `Resource: *`. (4) Reserved concurrency 10 fails if the account's unreserved quota is under 10 more (new accounts default to 10 total). (5) Layer zips over 50 MB cannot be uploaded directly (need an S3 bucket); deps-ingest may hit this. (6) The origin secret is in tfstate (unavoidable). (7) SnapStart: with it on, the alias `live` is the integration target; keep default false until B4 reports.
