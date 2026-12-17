#!/usr/bin/env bash
# Run terraform in cloud/: the local binary if installed, else the hashicorp/terraform Docker image.
# Usage: cloud/tf.sh <terraform args...>
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

if command -v terraform >/dev/null 2>&1; then
  exec terraform "$@"
fi

command -v docker >/dev/null 2>&1 || { echo "terraform is not installed and neither is docker" >&2; exit 1; }
repo="$(cd .. && pwd)"
# cloud/ is writable (.terraform, lock file); the build output is read-only.
# Paths in lambda-artifacts.auto.tfvars.json are relative (../backend/dist/...), so keep the layout.
args=(--rm -i -w /w/cloud
  -v "$repo/cloud:/w/cloud"
  -v "$repo/backend/dist:/w/backend/dist:ro"
  -e AWS_PROFILE -e AWS_REGION -e AWS_DEFAULT_REGION
  -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_SESSION_TOKEN
  -e TF_VAR_domain_name -e TF_VAR_alert_email)
[ -d "$HOME/.aws" ] && args+=(-v "$HOME/.aws:/root/.aws:ro")
[ -t 0 ] && args+=(-t)
exec docker run "${args[@]}" hashicorp/terraform:1.10 "$@"
