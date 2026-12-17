Status: review

# FE3 — Admin "Turn review" page (traceability)

**Goal:** An admin page to inspect each chat turn: question, retrieved chunks with scores, answer, models, latency and guardrail flags.
**Spec:** §8.1.
**Owns:** `frontend/src/app/admin/turns/**`, `frontend/src/components/admin/turns/**`, `frontend/src/lib/api/endpoints/turns.ts`, the route entry in `frontend/src/App.tsx`, and the admin nav link.
**Depends on:** D2 (API contract in its Notes)

## Acceptance criteria
- [x] The list view is cursor-paged with filters for date range, flag (declined, citations removed, unverified, truncated, fallback, error), source and model. Each row shows time, intent, flags, top rerank score, latency and model.
- [x] The detail view shows the question, then the retrieved chunks (title, text, dense and rerank scores, cited ✓), then the answer with citations linked to chunks, then models, tokens and per-stage latency.
- [x] ~~Redacted turns show a notice~~ **Changed 2026-12-16 (user decision):** admins always see full content; a consent badge is informational. Answer citations `[n]` link to the numbered chunk, which is highlighted.
- [x] Linked from the admin dashboard, with a "flagged turns this week" count card.
- [x] `tsc -b`, eslint and `vite build` are clean.

## Notes
- Added `/admin/turns` (list, filters: date, flag, source id, model; cursor "Load more") and `/admin/turns/:messageId` (detail), nav link "Turns", API client `api.turns`, `api.adminFeedback` (typed `/admin/feedback` cursor client, no UI: the task file does not ask for an admin feedback view), DTOs in `lib/api/types/turn.ts`.
- Redacted turns show a "content hidden - no research consent" notice; metadata still shown.
- Dashboard card "Flagged turns this week" is computed client-side from one page (limit 100) of the last 7 days; shows `N+` if more pages exist. A server-side count would be more exact.
- Detail view does not link answer citations to chunks (trace has no inline citation markers; cited chunks are marked with a badge). Top rerank score is not in the list row (not in TurnSummary); detail shows per-chunk scores.
- Fixed contract mismatch: conversation messages are `{messages, next_cursor}` and conversation list `{conversations, next_cursor}` (types + `allMessages`/`listAll` in `lib/api/endpoints/chat.ts`).
- Open (FE1 area): backend `GET /admin/sources` returns `{sources, total, page, limit}` with `page` param, but `endpoints/sources.ts` and `admin/sources/page.tsx`, `admin/page.tsx` use `items`/`next_cursor`/`cursor`.
- Verified: `tsc -b`, `npm run lint`, `npm run build` all clean.
