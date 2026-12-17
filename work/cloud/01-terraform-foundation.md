Status: done

# C1 — Terraform foundation

**Goal:** The root module, state backend, providers and naming conventions.
**Spec:** §2.1 (IaC).
**Owns:** `cloud/{main.tf,variables.tf,outputs.tf,backend.tf,versions.tf,README.md}`, `cloud/bootstrap/` (creates the state bucket).
**Depends on:** F1

## Acceptance criteria
- [x] Terraform ≥ 1.10, AWS provider pinned. Providers: default `us-east-2`, aliases `us_east_1` (ACM) and `us_west_2` (rerank IAM scope only).
- [x] S3 state backend with `use_lockfile = true`, versioning and encryption. Bootstrap is a separate tiny stack.
- [x] Default tags: `project`, `env`, `owner`. One `env` variable (`prod`) — no multi-env scaffolding (YAGNI).
- [x] `terraform fmt -check` and `validate` clean (root and bootstrap, via Docker, terraform 1.10). `tflint` not run (not installed); expect unused-variable warnings until C2-C6 consume the variables.

## Notes
- **Layout:** `cloud/{versions,backend,main,variables,outputs}.tf`, `backend.hcl.example`, `bootstrap/main.tf`, `modules/README.md`, `.gitignore` (ignores `.terraform/`, state, `backend.hcl`, `terraform.tfvars`; `.terraform.lock.hcl` files are kept for commit). AWS provider `~> 6.0`.
- **Naming:** `${var.name_prefix}-<name>` where root `local.name_prefix = "${var.project}-${var.env}"`. Tags come from provider `default_tags` (project/env/owner); modules do not tag-merge.
- **Module inputs:** modules declare their own variables; root passes shared values explicitly (`name_prefix`, `region`, model IDs, `rerank_region`, `reserved_concurrency`, `lwa_layer_version`, `domain_name`, `alert_email`, `budget_thresholds_usd`). Modules never read root variables. Aliased providers: declare `configuration_aliases = [aws.us_east_1]` (C2 dns) or `[aws.us_west_2]` and pass `providers = {...}`.
- **Wiring:** `main.tf` has commented `module` stubs tagged with C-task IDs; the owning task uncomments its block and adds root outputs to `outputs.tf` (currently only `name_prefix`). `main.tf` is shared by C2-C6 for these edits only.
- **Variables:** model IDs `model_answer|router|memory|fallback|embedding|rerank` (gpt-oss-120b/20b, qwen3-235b, titan v2, amazon.rerank-v1:0; Bedrock IDs not verified live, confirm with `aws bedrock list-foundation-models`). `lwa_layer_version` default 25 is a guess; verify the latest published version.
- **Validation:** Docker daemon was down; started `colima`. Nothing billable except the state bucket.
