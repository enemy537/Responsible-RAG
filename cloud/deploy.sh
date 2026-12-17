#!/usr/bin/env bash
# Deploy from a laptop. No CI.
#   cloud/deploy.sh init     terraform init with backend.hcl
#   cloud/deploy.sh plan     build lambdas, terraform plan
#   cloud/deploy.sh deploy   build lambdas, apply, build + upload frontend, invalidate, smoke test
# Env: AUTO_APPROVE=1 skips the apply prompt; FORCE_BUILD=1 rebuilds the Lambda zips;
#      VITE_GOOGLE_CLIENT_ID overrides the value read from SSM.
set -euo pipefail

CLOUD="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$CLOUD")"
tf() { "$CLOUD/tf.sh" "$@"; }
log() { printf '\n==> %s\n' "$*"; }
die() { echo "error: $*" >&2; exit 1; }

# The AWS CLI calls below (SSM, S3) must hit the stack's region, not the CLI default.
export AWS_REGION="${AWS_REGION:-$(tf output -raw region 2>/dev/null || echo us-east-2)}"

cmd_init() {
  [ -f "$CLOUD/backend.hcl" ] || die "cloud/backend.hcl missing: copy backend.hcl.example and set the state bucket"
  tf init -backend-config=backend.hcl "$@"
}

# Rebuild only when the inputs changed (lock file, package code, layer lists, build script).
# build.sh itself always rebuilds, so the stamp avoids needless 1+ minute builds.
build_lambdas() {
  local stamp="$ROOT/backend/dist/.build-stamp" now
  now=$(cd "$ROOT/backend" && { cat uv.lock; find src/responsible_rag lambdas layers -type f ! -name '*.pyc' ! -path '*__pycache__*' | LC_ALL=C sort | xargs shasum -a 256; } | shasum -a 256 | cut -c1-16)
  if [ "${FORCE_BUILD:-0}" != 1 ] && [ -f "$stamp" ] && [ "$(cat "$stamp")" = "$now" ] \
     && [ -f "$CLOUD/lambda-artifacts.auto.tfvars.json" ]; then
    log "Lambda artifacts up to date ($now), skipping build (FORCE_BUILD=1 to rebuild)"
    return
  fi
  log "Building Lambda artifacts"
  make -C "$ROOT" build-lambdas
  echo "$now" > "$stamp"
}

confirm_target() {
  # Show which account the apply will touch.
  local who
  who=$(aws sts get-caller-identity --query '[Account,Arn]' --output text 2>/dev/null) \
    || die "no AWS credentials (aws sts get-caller-identity failed)"
  echo "AWS identity: $who"
}

frontend_build() {
  local gid="${VITE_GOOGLE_CLIENT_ID:-}"
  if [ -z "$gid" ]; then
    gid=$(aws ssm get-parameter --with-decryption --name "$(tf output -raw ssm_prefix)/google_client_id" \
            --query Parameter.Value --output text 2>/dev/null || true)
  fi
  { [ -z "$gid" ] || [ "$gid" = CHANGE_ME ]; } \
    && die "no Google client id: run 'make cloud-ssm-secrets' or export VITE_GOOGLE_CLIENT_ID"
  log "Building frontend"
  cd "$ROOT/frontend"
  { npm ci --no-audit --no-fund || npm install --no-audit --no-fund; }
  VITE_API_URL=/api/v1 VITE_GOOGLE_CLIENT_ID="$gid" npm run build   # tsc -b + vite build: never ship code that fails the type-check
}

frontend_upload() {
  local bucket="$1" dist="$ROOT/frontend/dist"
  [ -f "$dist/index.html" ] || die "frontend/dist/index.html missing"
  log "Uploading to s3://$bucket"
  # Hashed assets first so the new index.html never points at a missing file.
  aws s3 sync "$dist/assets" "s3://$bucket/assets" --delete \
    --cache-control "public,max-age=31536000,immutable" --only-show-errors
  aws s3 sync "$dist" "s3://$bucket" --delete --exclude 'assets/*' --exclude index.html \
    --cache-control "no-cache" --only-show-errors
  aws s3 cp "$dist/index.html" "s3://$bucket/index.html" \
    --cache-control "no-cache" --content-type "text/html; charset=utf-8" --only-show-errors
}

invalidate() {
  log "Invalidating CloudFront"
  aws cloudfront create-invalidation --distribution-id "$1" --paths "/" "/index.html" \
    --query Invalidation.Id --output text >/dev/null
}

smoke_test() {
  local site="$1" url try
  for url in "$site/api/v1/health" "$site/"; do
    for try in $(seq 1 12); do
      if curl -fsS -o /dev/null --max-time 15 "$url"; then echo "ok   $url"; continue 2; fi
      echo "wait $url (attempt $try/12)"; sleep 10
    done
    die "smoke test failed: $url"
  done
}

cmd_plan() {
  confirm_target
  build_lambdas
  tf plan "$@"
}

cmd_deploy() {
  confirm_target
  build_lambdas
  log "terraform apply"
  if [ "${AUTO_APPROVE:-0}" = 1 ]; then tf apply -auto-approve; else tf apply; fi
  local bucket dist site
  bucket=$(tf output -raw site_bucket); dist=$(tf output -raw distribution_id); site=$(tf output -raw site_url)
  frontend_build
  frontend_upload "$bucket"
  invalidate "$dist"
  log "Smoke test $site"
  smoke_test "$site"
  log "Deployed $site"
}

case "${1:-}" in
  init)   shift; cmd_init "$@" ;;
  plan)   shift; cmd_plan "$@" ;;
  deploy) shift; cmd_deploy "$@" ;;
  *) die "usage: deploy.sh init|plan|deploy" ;;
esac
