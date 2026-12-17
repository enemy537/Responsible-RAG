#!/usr/bin/env bash
# =============================================================================
# provision-storage.sh — Prepare the ../storage/ directory for docker compose
# =============================================================================
#
# The compose stack keeps all persistent/runtime data OUTSIDE the git repo in
# a sibling directory:  <project>/../storage/  (i.e. the parent of this repo).
# On a fresh machine (local or remote) that directory doesn't exist, so this
# script creates the subdirectories each service expects and sets the correct
# ownership so the containers can read/write them:
#
#   ../storage/mongo/data   → uid 999  (the mongodb user inside mongo:7)
#   ../storage/resources    → uid 1000 (appuser in the backend image)
#   ../storage/uploads      → uid 1000
#   ../storage/qdrant       → qdrant service
#   ../storage/tei-cache    → TEI embedding service
#
# Run from anywhere inside the repo:
#     ./scripts/provision-storage.sh        # mkdir only (no sudo needed)
#     sudo -E ./scripts/provision-storage.sh  # also fixes ownership (recommended)
#
# Note: the Mongo init script and entrypoint wrapper are committed under
# local/mongo/ (referenced directly by local/docker-compose.yml), so they are NOT
# needed here — only the mutable data dirs are.
# =============================================================================

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STORAGE="$(cd "$ROOT/.." && pwd)/storage"

echo "Storage root: $STORAGE"

mkdir -p \
    "$STORAGE/mongo/data" \
    "$STORAGE/qdrant" \
    "$STORAGE/resources" \
    "$STORAGE/uploads" \
    "$STORAGE/tei-cache"

# ── Ownership (best-effort; needs root) ─────────────────────────────────────
if [ "$(id -u)" = "0" ]; then
    echo "Running as root — setting ownership..."
    # MongoDB container user (mongo:7 runs mongod as uid 999)
    chown -R 999:999 "$STORAGE/mongo/data"
    # Backend appuser (uid 1000) reads resources + writes uploads
    chown -R 1000:1000 "$STORAGE/resources" "$STORAGE/uploads"
    # TEI writes its model cache
    chown -R 1000:1000 "$STORAGE/tei-cache"
    echo "Ownership set (mongo data=999:999, backend dirs=1000:1000)."
else
    echo "Not running as root — ownership NOT changed."
    echo "If mongo or backend hit permission errors, re-run as:"
    echo "    sudo -E $0"
fi

echo "Done. You can now run:  docker compose up --build -d"
