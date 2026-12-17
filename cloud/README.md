# cloud/

Terraform for the AWS deployment (us-east-2): edge, API, data, vectors, ingest, archive, DNS, observability.

Spec: [docs/architecture/README.md](../docs/architecture/README.md). Tasks: [work/cloud/](../work/cloud/).

## Layout

| Path | Purpose |
|---|---|
| `versions.tf` | Terraform >= 1.10, AWS provider `~> 6.0` |
| `backend.tf` | S3 state backend (bucket supplied at init), `use_lockfile = true` |
| `main.tf` | Providers (`us-east-2` default, aliases `us_east_1`, `us_west_2`), default tags, module wiring |
| `variables.tf`, `outputs.tf` | Root inputs and outputs |
| `bootstrap/` | Separate stack that creates the state bucket (local state) |
| `modules/` | One module per concern, see [modules/README.md](modules/README.md) |

## Deploy

First-time setup, routine deploys, rollback, secrets and teardown: [docs/runbooks/deploy-aws.md](../docs/runbooks/deploy-aws.md).

| Command | Does |
|---|---|
| `make cloud-init` | `terraform init` with `backend.hcl` |
| `make cloud-plan` | build Lambdas (if changed), `terraform plan` |
| `make cloud-deploy` | build, apply, frontend build + S3 sync, invalidation, smoke test |
| `make cloud-ssm-secrets` | set the SSM SecureString secrets |

Scripts: `deploy.sh`, `ssm-secrets.sh`, `tf.sh` (local Terraform or the Docker image). `backend.hcl` and `terraform.tfvars` are git-ignored.

## Conventions for modules

- Name every resource `${var.name_prefix}-<name>`; the root passes `name_prefix = local.name_prefix` (`<project>-<env>`).
- Modules receive shared inputs (`name_prefix`, region, model IDs, ...) as plain variables from the root, never reading root variables. Tags come from provider `default_tags`.
- Modules needing a non-default region declare `configuration_aliases` and are called with `providers = { aws.us_east_1 = aws.us_east_1 }`.
- Cross-module wiring goes through module outputs in `main.tf`; expose only what another module or a script needs.
- Nothing billable at idle beyond what the spec lists; no VPC, NAT, WAF.

## Checks (no local Terraform needed)

```sh
docker run --rm -v "$PWD":/w -w /w hashicorp/terraform:1.10 fmt -check -recursive
docker run --rm -v "$PWD":/w -w /w hashicorp/terraform:1.10 init -backend=false
docker run --rm -v "$PWD":/w -w /w hashicorp/terraform:1.10 validate
```
(run in `cloud/` and in `cloud/bootstrap/`)
