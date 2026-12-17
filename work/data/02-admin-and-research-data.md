Status: review

# D2 — Admin and data-collection review (consent, erasure, stats, alerts, feedback)

**Goal:** Audit and fix the admin and research-data side on the new data layer. This task is a reviewer first and an implementer second.
**Spec:** §6, §11.
**Owns:** turn-trace capture (`rag/chain.py` and `api/services/chat_service.py`, trace assembly and persistence only), `adapters/mail.py` (`SmtpMailer`, `SesMailer`, per F1 Notes; it replaces the `smtplib` code in auth), `api/routes/admin/{users,alerts,dashboard}.py`, `api/routes/{auth,profile,feedback}.py` (data and auth fixes only), related tests, `docs/runbooks/research-data.md`.
**Depends on:** D1

## Acceptance criteria
- [x] Review report in Notes covering: consent gates (research vs chat history), redaction of the demographic profile, what admins can and cannot see, and gaps against the ethics protocol.
- [x] Known bugs fixed:
  - the password reset token TTL is 60 s but the email says 1 h
  - admin credentials are plaintext env values; replace them with a `role=admin` user and bcrypt, seeded once
  - feedback comments claim anonymous submission, but a token is required
  - the admin user list makes N+1 queries
- [x] `alerts` gets writers: ingest failure, DLQ message, budget alarm (via EventBridge → small handler, or the archiver; keep it minimal).
- [x] Admin can list feedback (paged, newest first).
- [x] **Turn traces (spec §8.1).** The chain returns a `TurnTrace`, and `ChatService` stores it as the `trace` map on the assistant message. The admin API offers `GET /admin/turns` (cursor-paged; filters: date range, flag, source_id, model) and `GET /admin/turns/{message_id}`.
- [x] The consent gate is enforced **server-side**. Question, chunk text and answer are returned only when the user's `research_data_consent` is true; otherwise those fields are omitted and the response sets `"content_redacted": true`. Tests cover both cases.
- [x] Research export: `scripts/export_research.py` reads the S3 archive (or DynamoDB locally), filters to `research_data_consent=true`, and writes JSONL. No emails in the output.

## Notes

### JSON contract for FE3 (published first; admin only, `Authorization: Bearer <admin jwt>`, all under `/api/v1`)

`GET /admin/turns?limit=20&cursor=&date_from=&date_to=&flag=&source_id=&model=&user_id=`
- `limit` 1..100. `cursor` is the opaque `next_cursor` of the previous page. `date_from`/`date_to` are ISO dates or datetimes (UTC, inclusive). `flag` is one of the guardrail flag names below. `source_id` matches any retrieved chunk. `model` matches router, answer or fallback model name. Newest first.
- Response: `{ "turns": [TurnSummary], "next_cursor": string|null, "limit": number }`

```
TurnSummary = {
  message_id, conversation_id, user_id,          // user_id is a UUID, never an email
  created_at,                                    // ISO 8601
  research_data_consent: boolean,
  content_redacted: boolean,                     // true => question and answer are absent
  question?: string, answer?: string,            // ONLY when content_redacted is false (key omitted otherwise)
  intent: "question"|"meta"|"smalltalk",
  flags: string[],                               // names set to true in trace.guardrails
  models: { router: string, answer: string, fallback_used: boolean },
  tokens_in: number, tokens_out: number,
  latency_ms: { total: number, route?: number, retrieve?: number, answer?: number },
  retrieved_count: number, cited_count: number, dropped: number
}
```
`GET /admin/turns/{message_id}` returns `TurnDetail` (404 if the message does not exist or has no trace):
```
TurnDetail = TurnSummary minus question/answer, plus {
  question?, answer?, search_query?,             // omitted when content_redacted
  retrieved: [ { source_id, title, dense_score: number, rerank_score: number|null, cited: boolean,
                 text?: string } ],              // `text` omitted when content_redacted
  guardrails: { declined, citations_removed, unverified, truncated, fallback_used, output_replaced: boolean,
                error_code: string|null },
  rating: "up"|"down"|null                       // not implemented: always omitted in v1
}
```
Flag names (for the `flag` filter and `flags`): `declined`, `citations_removed`, `unverified`, `truncated`, `fallback_used`, `output_replaced`, `error`.
**Superseded 2026-12-16 (user decision): admins always see full turn content; `content_redacted` is removed, each `retrieved[]` item gains `number` (the answer's [n]), and consent gates the research export only.** Original contract: redaction is decided server-side from the owner's `research_data_consent`. When false: `content_redacted: true` and `question`, `answer`, `search_query`, `retrieved[].text` are absent; scores, titles, source ids, flags, models, tokens and latency stay. The UI must not try to infer the missing text.

`GET /admin/feedback?limit=50&cursor=` -> `{ "feedback": [ {feedback_id, user_id|null, feedback_type, rating?, subject?, message?, comment?, conversation_id?, message_id?, created_at} ], "next_cursor": string|null, "limit": number }` (newest first; offset-style cursor from D1).

Stored shape: `trace` map on the assistant message item (same keys as `TurnTrace.to_dict()`), plus top-level `user_id` on that item (new; also lets D3 route message stream records).

### Review report (D2)
**Consent gates.** Research consent (`consent.research_data_consent`) gates: admin conversation list (403), profile demographics (redacted unless consent or general mode), turn text (new), export. Chat-history consent only controls TTL (+1 h); ephemeral turns are traced and expire with the message. Both read the same inline `consent` map; no consent record means research = false (safe default).
**Gaps against the ethics protocol (not fixed, need a decision):**
1. Consent withdrawal does not delete earlier exports or S3 snapshots until erasure; research flag changes affect admin views and future exports immediately.
2. Admins can still read all user profile `preferred_name` and `GET /admin/users` emails/names (needed for support). Consider hiding emails behind a click-through audit.
3. No audit log of admin reads of research content. Suggest an `admin_access` item per detail view (small, cheap).
4. `POST /auth/reset-password?token=&password=` puts the new password in the query string (access logs). FE change needed to move it to the body.
5. Anonymous feedback is now open (no token): protected only by API Gateway throttling.
6. Retention (spec Q2) is still undecided: conversations with consent live forever.
7. `trace.question` may contain personal data typed by the user; it is redacted without consent but stored regardless (needed for the 1 h chat to work). Ephemeral traces expire in 1 h.
8. The turn list is a full Scan of `messages` per page (fine at study scale; add a GSI if it grows).
**Bugs fixed.** Reset TTL now 3600 s (matches the email, constant `RESET_TOKEN_TTL_SECONDS`); admin is a seeded bcrypt `role=admin` user (`seed_admin`, lazily on login for `AUTH__ADMIN_EMAIL` or the `admin` shortcut; JWT sub is the user_id, 1 h TTL), `/auth/me` no special case; feedback endpoints use `get_optional_user` (really anonymous); admin user list: one projected Scan of conversations (`ConversationRepository.activity_by_user`) instead of 2 queries per user.
**New/changed.** `rag/trace.py` (`TurnTrace`, `RetrievedChunk`, `active_flags`); `rag/chain.py` builds `result.trace` (stage latency, per-chunk dense/rerank scores, cited, flags); `rag/retrieval.py` `ScoredDocument` gained `dense_score`/`reranked` and `Retriever.retrieve_with_stats()` -> `(scored, dropped)` (chain now calls it; two fake retrievers in tests updated); `adapters/llm.py` `begin_call_log()` ContextVar log (role, model, fallback_used, tokens, latency) fed by `usage` in the response; `ChatService.finish_turn(..., trace=)` stores `trace` and `user_id` on the assistant message; `data/turns.py`, `api/services/turn_review_service.py`, `api/routes/admin/{turns,feedback}.py`, `deps.get_turn_review_service`. `adapters/mail.py` (`SmtpMailer`, `SesMailer`); auth emails go through `get_mailer()`; local mode also returns `dev_verify_url`/`dev_reset_url` (`expose_dev_links()` = app_env local). `api/secrets.py` (SSM read once per process via `get_parameters_by_path`, `CHANGE_ME` = unset, fail closed for jwt_secret) and `api/origin.py` (`OriginVerifyMiddleware`, header `ORIGIN_VERIFY_HEADER` default `x-origin-verify`, constant-time, 403, fails closed, no-op locally; health is NOT exempt). Alerts: `data/alert_events.py` + `lambdas/alerts_handler.py` (SNS budget/CloudWatch alarm, SQS DLQ), `SourceService(alerts=)` writes an ingest alert from `fail_source`. `scripts/export_research.py` + `data/research_export.py`, `docs/runbooks/research-data.md`. Legacy flat auth/admin/google/smtp config fields and `.env.example` lines deleted.
**For C-tasks.** Alerts Lambda `lambdas/alerts_handler.handler` (env as the API: `APP_ENV=aws`, `DYNAMODB__TABLE_PREFIX`; needs `dynamodb:PutItem` on alerts), triggers: SNS topic (budgets + alarms) and the ingest DLQ via SQS event source. API role needs `ssm:GetParametersByPath` on `${SSM_PREFIX}` (plus kms:Decrypt if a CMK is used) and `ses:SendEmail`. Env: `SSM_PREFIX`, optionally `ORIGIN_VERIFY_HEADER`. `mail.from_address` must be a verified SES identity.
**For D3.** Assistant messages now carry top-level `user_id`, so message stream records can be routed.
**For B4/B3.** `source_service.py` now imports ingestion libs lazily; `api/routes/admin/uploads.py` (B3) still imports `ingest.loaders.registry`, `ingest.catalog`, `ingest.worker` eagerly, so `test_api_does_not_import_ingestion_libraries` stays xfail until that file is made lazy (the xfail reason was updated).
**Dependencies.** None to add. `bcrypt`, `pyjwt`, `httpx`, `boto3`, `moto` already present.
**Tests.** `tests/test_d2_admin_research.py` (26 tests); `test_auth_verification.py` updated for the Mailer. Full run: 339 passed, 6 skipped, 1 xfailed; ruff clean.
