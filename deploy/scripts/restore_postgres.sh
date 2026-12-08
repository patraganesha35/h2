#!/usr/bin/env bash
set -euo pipefail

# MealPass PostgreSQL Verified Restore Script
# Usage: ./deploy/scripts/restore_postgres.sh <backup_dump_file>

if [ "$#" -lt 1 ]; then
  echo "Usage: $0 <backup_dump_file>"
  exit 1
fi

BACKUP_FILE="$1"
POSTGRES_HOST="${POSTGRES_SERVER:-localhost}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
POSTGRES_DB="${POSTGRES_DB:-mealpass}"
POSTGRES_USER="${POSTGRES_USER:-mealpass_user}"

if [ -f "${BACKUP_FILE}.sha256" ]; then
  echo "[restore] Verifying SHA-256 checksum..."
  sha256sum -c "${BACKUP_FILE}.sha256"
fi

echo "[restore] Restoring ${BACKUP_FILE} into ${POSTGRES_DB} (${POSTGRES_HOST}:${POSTGRES_PORT})..."
pg_restore \
  --host="$POSTGRES_HOST" \
  --port="$POSTGRES_PORT" \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  --single-transaction \
  "$BACKUP_FILE"

echo "[restore] Verification query: checking alembic_version..."
psql \
  --host="$POSTGRES_HOST" \
  --port="$POSTGRES_PORT" \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" \
  -c "SELECT version_num FROM alembic_version;"
