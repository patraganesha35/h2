#!/usr/bin/env bash
set -euo pipefail

# MealPass PostgreSQL Production Backup Script
# Usage: ./deploy/scripts/backup_postgres.sh [backup_dir]

BACKUP_DIR="${1:-./backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
POSTGRES_HOST="${POSTGRES_SERVER:-localhost}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
POSTGRES_DB="${POSTGRES_DB:-mealpass}"
POSTGRES_USER="${POSTGRES_USER:-mealpass_user}"

mkdir -p "$BACKUP_DIR"
BACKUP_FILE="${BACKUP_DIR}/mealpass_${POSTGRES_DB}_${TIMESTAMP}.dump"

echo "[backup] Starting compressed pg_dump of ${POSTGRES_DB} -> ${BACKUP_FILE}"
pg_dump \
  --host="$POSTGRES_HOST" \
  --port="$POSTGRES_PORT" \
  --username="$POSTGRES_USER" \
  --format=custom \
  --compress=9 \
  --no-owner \
  --no-privileges \
  --file="$BACKUP_FILE" \
  "$POSTGRES_DB"

sha256sum "$BACKUP_FILE" > "${BACKUP_FILE}.sha256"
echo "[backup] Completed backup and SHA-256 checksum: ${BACKUP_FILE}.sha256"
