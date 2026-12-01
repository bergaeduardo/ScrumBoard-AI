#!/usr/bin/env bash
# PostgreSQL backup/restore for ScrumBoard-AI
# Usage:
#   ./scripts/backup.sh                          → create backup
#   ./scripts/backup.sh restore <file.sql.gz>    → restore from backup
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-7}"
DB="${POSTGRES_DB:-scrumboard}"
USER="${POSTGRES_USER:-scrumboard}"
PASSWORD="${POSTGRES_PASSWORD:-scrumboard_pass}"
HOST="${POSTGRES_HOST:-localhost}"
PORT="${POSTGRES_PORT:-5433}"

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="$BACKUP_DIR/${DB}_${TIMESTAMP}.sql.gz"

_pg_env() {
  PGPASSWORD="$PASSWORD"
  export PGPASSWORD
}

cmd_backup() {
  mkdir -p "$BACKUP_DIR"
  _pg_env
  echo "Backing up '$DB' → $BACKUP_FILE"
  pg_dump -h "$HOST" -p "$PORT" -U "$USER" "$DB" | gzip > "$BACKUP_FILE"
  echo "Backup complete: $BACKUP_FILE ($(du -sh "$BACKUP_FILE" | cut -f1))"

  # Rotate old backups
  find "$BACKUP_DIR" -name "${DB}_*.sql.gz" -mtime "+${KEEP_DAYS}" -delete
  local kept
  kept=$(find "$BACKUP_DIR" -name "${DB}_*.sql.gz" | wc -l | tr -d ' ')
  echo "Retention: keeping last ${KEEP_DAYS} days ($kept backup(s) on disk)"
}

cmd_restore() {
  local file="${1:-}"
  if [[ -z "$file" ]]; then
    echo "Error: provide a backup file path" >&2
    echo "Usage: $0 restore <file.sql.gz>" >&2
    exit 1
  fi
  if [[ ! -f "$file" ]]; then
    echo "Error: file not found: $file" >&2
    exit 1
  fi
  _pg_env
  echo "Restoring '$DB' from $file"
  echo "WARNING: this will DROP and recreate the database. Press Ctrl-C to abort."
  sleep 3
  psql -h "$HOST" -p "$PORT" -U "$USER" -c "DROP DATABASE IF EXISTS ${DB};" postgres
  psql -h "$HOST" -p "$PORT" -U "$USER" -c "CREATE DATABASE ${DB};" postgres
  gunzip -c "$file" | psql -h "$HOST" -p "$PORT" -U "$USER" "$DB"
  echo "Restore complete."
}

case "${1:-backup}" in
  backup)  cmd_backup ;;
  restore) cmd_restore "${2:-}" ;;
  *)
    echo "Usage: $0 [backup|restore <file>]" >&2
    exit 1
    ;;
esac
