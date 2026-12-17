#!/usr/bin/env bash
# Build the Lambda artifacts into backend/dist/ (arm64, Python 3.13, zip + layers).
#   dist/layers/<name>-<hash>.zip   one per layer, hash of its requirements file
#   dist/functions/<fn>-<hash>.zip  package code only (api, ingest, archiver, alerts)
#   ../cloud/lambda-artifacts.auto.tfvars.json  the paths above, picked up by Terraform
# Re-reads uv.lock on every run; fails if code + layers exceed 200 MB unzipped.
set -euo pipefail
export LC_ALL=C   # awk/printf must use "." decimals: a comma locale (79,4) breaks the size check
cd "$(dirname "${BASH_SOURCE[0]}")/.."

LIMIT_MB="${LIMIT_MB:-200}"
DIST=dist
WORK="$DIST/.work"
rm -rf "$WORK" "$DIST/layers" "$DIST/functions"
mkdir -p "$WORK" "$DIST/layers" "$DIST/functions"

hash12() { shasum -a 256 "$1" | cut -c1-12; }
mb() { du -sk "$1" | awk '{printf "%.1f", $1/1024}'; }

# 1. Export the lock and split it by import usage.
uv export --no-default-groups --no-hashes --no-emit-project --frozen 2>/dev/null > "$WORK/export.txt"
python3 layers/split.py "$WORK/export.txt"

# 2. One layer zip per requirements file.
for name in core api ingest; do
  req="layers/deps-$name.txt"
  out="$WORK/layer-$name/python"
  mkdir -p "$out"
  uv pip install --quiet --no-deps --only-binary :all: --python-platform aarch64-manylinux_2_28 --python-version 3.13 \
    --target "$out" -r "$req"
  find "$out" -type d \( -name __pycache__ -o -name tests -o -name test \) -prune -exec rm -rf {} + 2>/dev/null || true
  find "$out" -name '*.pyc' -delete
  # Reproducible zip: sorted entries, fixed mtimes.
  find "$out" -exec touch -t 202001010000 {} +
  zipfile="$DIST/layers/deps-$name-$(hash12 "$req").zip"
  (cd "$WORK/layer-$name" && find python -type f | LC_ALL=C sort | zip -X -q -@ "$OLDPWD/$zipfile")
  echo "layer deps-$name: $(mb "$WORK/layer-$name") MB unzipped, $(du -h "$zipfile" | cut -f1) zipped"
done

# 3. Function zips: the package code only.
code="$WORK/code"
mkdir -p "$code"
cp -R src/responsible_rag "$code/responsible_rag"
cp -R lambdas "$code/lambdas"
find "$code" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true
find "$code" -exec touch -t 202001010000 {} +
codehash=$(cd "$code" && find . -type f | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256 | cut -c1-12)
for fn in api ingest archiver alerts; do
  zipfile="$DIST/functions/$fn-$codehash.zip"
  (cd "$code" && find . -type f | LC_ALL=C sort | zip -X -q -@ "$OLDPWD/$zipfile")
done

# 4. Size check: code + the layers each function uses must stay under the limit.
layers_of() { case "$1" in api) echo "core api";; ingest) echo "core ingest";; *) echo core;; esac; }
fail=0
for fn in api ingest archiver alerts; do
  total=$(mb "$code")
  for l in $(layers_of "$fn"); do total=$(awk -v a="$total" -v b="$(mb "$WORK/layer-$l")" 'BEGIN{print a+b}'); done
  echo "function $fn: $total MB unzipped (limit $LIMIT_MB)"
  awk -v t="$total" -v l="$LIMIT_MB" 'BEGIN{exit !(t>l)}' && { echo "FAIL: $fn exceeds $LIMIT_MB MB" >&2; fail=1; }
done

# 5. Hand the hashed paths to Terraform (relative to cloud/).
fz() { ls "$DIST/functions/$1-"*.zip; }
lz() { ls "$DIST/layers/deps-$1-"*.zip; }
cat > ../cloud/lambda-artifacts.auto.tfvars.json <<JSON
{
  "api_zip": "../backend/$(fz api)",
  "ingest_zip": "../backend/$(fz ingest)",
  "archiver_zip": "../backend/$(fz archiver)",
  "alerts_zip": "../backend/$(fz alerts)",
  "layer_zips": {
    "core": "../backend/$(lz core)",
    "api": "../backend/$(lz api)",
    "ingest": "../backend/$(lz ingest)"
  }
}
JSON
echo "wrote ../cloud/lambda-artifacts.auto.tfvars.json"
exit $fail
