# Research data runbook

## What is collected
- Users choose two independent consents: **chat history** (conversations kept; otherwise items expire after 1 h) and **research data** (`consent.research_data_consent`).
- Every assistant message carries a `trace` (question, router output, retrieved chunks with dense and rerank scores, models, tokens, latency, guardrail flags) and the owner's `user_id`. It shares the message TTL, erasure and S3 archive.

## What admins see
- Turn review (`GET /admin/turns`, `/admin/turns/{message_id}`): scores, flags, models, tokens, latency, source ids and titles for every user. Question, search query, chunk text and answer only when the owner has research consent; otherwise `content_redacted: true`. Enforced server-side.
- User profile (`/admin/users/{id}/profile`): demographic fields only with research consent (or general mode). Conversations list requires research consent.
- Admins never see emails in turn data. `user_id` is a UUID.

## Export
```
APP_ENV=aws DYNAMODB__TABLE_PREFIX=<prefix> uv run --project backend python scripts/export_research.py --archive-bucket <bucket> -o research.jsonl
DYNAMODB__ENDPOINT_URL=http://localhost:8000 uv run --project backend python scripts/export_research.py -o research.jsonl
```
Consent is read at export time (users who withdrew are excluded). `--with-profile` adds profile fields of full-profile users. Handle the file as research data: store encrypted, do not share outside the protocol.

## Erasure
`DELETE /profile/data` (user) and `DELETE /admin/users/{id}` remove items from DynamoDB; the Archiver deletes S3 objects; versions expire after 30 days. Re-run exports after erasure requests.

## Admin account and secrets
The admin is a `role=admin` user created on first admin login from `AUTH__ADMIN_EMAIL` / `AUTH__ADMIN_PASSWORD` (bcrypt; the env value is only read to seed). On AWS secrets come from SSM `${SSM_PREFIX}/{jwt_secret,google_client_id,google_client_secret,admin_password,origin_verify}`; `CHANGE_ME` means unset (the API refuses to start serving without a JWT secret).
