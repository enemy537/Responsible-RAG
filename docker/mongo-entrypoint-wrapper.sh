#!/bin/bash
# =============================================================================
# entrypoint-wrapper.sh — MongoDB entrypoint wrapper
# =============================================================================
# 
# Handles "rough restores" where raw WiredTiger files are copied directly
# into /data/db from another machine.  On first startup with imported data,
# MongoDB's normal entrypoint skips init scripts (because /data/db is not
# empty), so the app user may not exist.
#
# This wrapper:
#   1. Checks if /data/db has WiredTiger data files.
#   2. If yes, starts mongod temporarily with --noauth.
#   3. Creates the app user in the target database if missing.
#   4. Shuts mongod down.
#   5. Hands off to the real MongoDB Docker entrypoint.
#
# Environment variables (read from docker-compose.yml):
#   MONGO_APP_USER        — application username (default: rag)
#   MONGO_APP_PASSWORD    — application password (default: ragpassword)
#   MONGO_INITDB_DATABASE — target database       (default: responsible_rag)
# =============================================================================

set -e

APP_USER="${MONGO_APP_USER:-rag}"
APP_PASSWORD="${MONGO_APP_PASSWORD:-ragpassword}"
TARGET_DB="${MONGO_INITDB_DATABASE:-responsible_rag}"

# ── Step 1: Check if we have existing WiredTiger data ───────────────────────
if [ -f /data/db/WiredTiger.wt ] || [ -f /data/db/WiredTiger ]; then
    echo "entrypoint-wrapper: Detected existing WiredTiger data in /data/db"

    # Start mongod with --noauth temporarily
    echo "entrypoint-wrapper: Starting mongod (noauth) to check/create app user..."
    mongod --dbpath /data/db --noauth --fork --logpath /var/log/mongod-prep.log

    # Wait for MongoDB to be ready
    for i in $(seq 1 30); do
        if mongosh --quiet --eval "db.runCommand({ping:1}).ok" 2>/dev/null | grep -q "1"; then
            break
        fi
        sleep 1
    done

    # Create the app user in the target database (tolerates duplicates)
    echo "entrypoint-wrapper: Ensuring user '${APP_USER}' exists in '${TARGET_DB}'..."
    mongosh --quiet --eval "
        const dbh = db.getSiblingDB('${TARGET_DB}');
        try {
            dbh.createUser({
                user: '${APP_USER}',
                pwd: '${APP_PASSWORD}',
                roles: [{ role: 'readWrite', db: '${TARGET_DB}' }]
            });
            print('User created successfully');
        } catch(e) {
            if (e.codeName === 'DuplicateUser' || e.code === 51003) {
                print('User already exists - OK');
            } else {
                print('Warning: ' + e.message);
            }
        }
    "

    # Shutdown the temporary mongod
    echo "entrypoint-wrapper: Shutting down temporary mongod..."
    mongod --dbpath /data/db --shutdown
    echo "entrypoint-wrapper: Preparation complete"
fi

# ── Step 2: Hand off to the real Docker entrypoint ──────────────────────────
echo "entrypoint-wrapper: Starting MongoDB Docker entrypoint..."
exec /usr/local/bin/docker-entrypoint.sh mongod
