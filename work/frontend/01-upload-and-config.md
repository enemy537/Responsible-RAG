Status: review

# FE1 — Frontend changes required by the new backend

**Goal:** Adapt the SPA to multipart uploads, admin-supplied media, cursor paging and same-origin deploys. No visual redesign here.
**Spec:** §1 decisions, §2.1 (Uploads), §6.
**Owns:** `frontend/src/lib/api/**`, `frontend/src/components/admin/AddSourceWizard.tsx`, `frontend/src/app/admin/sources/**`, `frontend/src/app/chat/**` (paging only), `frontend/vite.config.ts`.
**Depends on:** F1 (API contracts from B3 and D1, which are agreed in their Notes)

## Acceptance criteria
- [x] Multipart upload:
  - compute SHA-256 in a Web Worker
  - `POST …/uploads`, then `PUT` the parts in parallel (4 at a time) with an overall progress bar, retrying failed parts
  - `…/complete`; abort on cancel
  - works unchanged against local and AWS
- [x] Add-source wizard: the YouTube download path is removed. For audio and video the admin uploads the file and may paste the original URL as the reference. Web page URLs still work.
- [x] Source detail shows the reference (original filename, URL, size, hash) and status, including `transcribing`.
- [x] Messages and conversations use cursor paging.
- [x] Google sign-in and email/password both remain.
- [x] `VITE_API_URL` defaults to the same-origin `/api/v1`, so there is no CORS config.
- [x] `tsc -b`, eslint and `vite build` are clean.

## Notes

**Verification (frontend/):** `npx tsc -b` clean, `npx eslint .` clean, `npx vite build` clean (the hash worker is emitted as its own chunk). The incremental SHA-256 was checked against node `crypto` for 11 sizes around the block boundaries (all equal). Not exercised end to end against a running backend. `npm ci` fails because `package-lock.json` is already out of sync with `package.json` (missing optional platform packages); I used `npm install --no-package-lock`. No dependency was added: SHA-256 is hand-written in `lib/api/upload/sha256.ts` because Web Crypto cannot hash incrementally and files can be 2 GB.

**Contract:** implemented against B3's Notes as written. It lives in `lib/api/endpoints/uploads.ts` (one file). `lib/api/upload/multipart.ts` does the hash, 4 parallel parts, 3 attempts per part with backoff, overall progress (hashing is the first 10%), and abort on cancel or permanent failure.

**Assumptions to confirm with D1 / the coordinator**
- Paged lists return `{items, next_cursor}` with `?cursor=&limit=`. `GET /admin/sources` keeps its `q`, `source_type`, `status`, `sort` and `dir` filters; the old `total` and `page` are gone, so the source table now shows a lower bound with a "+" and Next/Previous using stored cursors.
- `GET /chat/conversations` returns `{items, next_cursor}`. **Messages:** I assumed `GET /chat/conversations/{id}/messages?cursor=&limit=` returning `{items, next_cursor}` oldest first, and that `GET /chat/conversations/{id}` no longer embeds `messages`. D1 has not written this yet, so this is the one to check. The SPA follows cursors up to 4 conversation pages and 20 message pages and shows everything; there is no "load earlier" UI (FE2).
- `SourceResponseDTO` gains optional `original_filename`, `size_bytes`, `sha256`, and the status values `uploading` and `transcribing`.
- The S3 bucket CORS must allow `PUT` from the site origin and expose `ETag`. `putPart` sends no `Authorization` to presigned URLs, and sends it only to same-origin URLs (local).
- `lib/utils/metadataExtractor.ts` still calls `GET /metadata`, which B3 removes. It already falls back to empty metadata, so the web-page flow works and the form is filled by hand. Either drop the call or keep the route.
- `lib/api/endpoints/users.ts` (admin user conversations) was not touched; D2 may change its paging.

**Files outside Owns that I edited (minimal):** `FileUploadZone.tsx` (rewritten: picks a file, the upload runs after the metadata step because the API takes metadata at creation), `UrlInputCard.tsx`, `SourceTypeSelector.tsx`, `SourceTable.tsx` (footer: `hasMore`), `ProcessingStatus.tsx`, `MetadataForm.tsx` and `schemas/source.schema.ts` (URL optional for uploaded files), `types/source.ts`, `hooks/useChat.ts`, `app/admin/page.tsx`, `lib/utils/metadataExtractor.ts` (YouTube helpers removed; `BASE_URL`). `youtube` stays in the `SourceType` union only to display legacy sources; it cannot be created.

**Dev proxy:** `VITE_API_URL` already defaulted to `/api/v1`; `vite.config.ts` now proxies `/api` to `VITE_DEV_API_TARGET` (default `http://localhost:8000`) so dev is same-origin too.
