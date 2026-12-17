Status: done

# C7 — Deploy from a laptop (`make cloud-deploy`), no CI/CD

**Spec:** §1 (No CI/CD), §10 (Makefile).
**Owns:** `Makefile` (cloud targets), `docs/runbooks/deploy-aws.md`.
**Depends on:** C1–C6, B4, FE1

## Acceptance criteria
- [x] `make cloud-plan` and `make cloud-deploy` run, in order:
  1. `make build-lambdas` (layers are rebuilt only when the lock changes)
  2. `terraform apply`
  3. `vite build`
  4. `aws s3 sync --delete` (hashed assets immutable, `index.html` no-cache)
  5. CloudFront invalidation of `/index.html`
- [x] Smoke test after deploy: `/api/v1/health` and the site root.
- [x] The runbook covers:
  - first-time setup: install Terraform, state bootstrap, SSM secrets, SES production access, DNS delegation at the registrar, Google OAuth redirect URI, KB re-embed (M1)
  - rollback: redeploy the previous git tag
- [x] No GitHub Actions or any CI/CD.

## Notes
**Done (not run against AWS).** `Makefile` (`cloud-init|plan|deploy|ssm-secrets`), `cloud/deploy.sh`, `cloud/tf.sh` (local terraform or Docker fallback), `cloud/ssm-secrets.sh`, `docs/runbooks/deploy-aws.md`, short `cloud/README.md`. Added `ssm_prefix` output (api module and root) for the scripts. `fmt`, `init -backend=false`, `validate` pass (via Docker); scripts pass `bash -n`.
- Layer rebuild skip: `build.sh` always rebuilds, so `deploy.sh` keeps a stamp (`backend/dist/.build-stamp`, hash of `uv.lock`, package code, `lambdas/`, `layers/`) and calls `make build-lambdas` only on change.
- First deploy order: SSM parameters are created by Terraform with `CHANGE_ME`, so secrets are set after the first apply; the frontend build step then fails until `google_client_id` is set (re-run). `ssm-secrets.sh` refuses to create missing parameters, to avoid clashing with Terraform.
- SnapStart left off (`api_snapstart=false`); runbook says how to try it.
- Frontend build uses `npx vite build` (skips `tsc -b` of `npm run build`).
- Open: `hash_key` deprecation warnings in the data module (harmless). `plan`/`apply` never executed; expect to fix IAM issues listed in 04-api Notes on first apply.
