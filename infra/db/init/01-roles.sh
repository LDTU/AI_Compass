#!/bin/bash
# Tạo 2 role của §12.3. Postgres image chạy file này một lần, khi khởi tạo cụm DB trống.
set -euo pipefail
: "${APP_OWNER_PASSWORD:?}" "${APP_RUNTIME_PASSWORD:?}"

psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -v owner_password="$APP_OWNER_PASSWORD" -v runtime_password="$APP_RUNTIME_PASSWORD" <<'SQL'
CREATE ROLE app_owner   LOGIN PASSWORD :'owner_password';
CREATE ROLE app_runtime LOGIN PASSWORD :'runtime_password';
GRANT USAGE, CREATE ON SCHEMA public TO app_owner;
GRANT USAGE ON SCHEMA public TO app_runtime;
SQL
