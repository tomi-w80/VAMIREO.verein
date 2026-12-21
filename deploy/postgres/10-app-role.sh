#!/bin/sh
# Legt beim ersten Start die Laufzeitrolle an (ohne DDL-Rechte). Tabellenrechte vergibt die Migration.
set -eu
APP_PASSWORD="$(cat /run/secrets/db_app_password)"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v app_password="$APP_PASSWORD" -v db="$POSTGRES_DB" <<'SQL'
CREATE ROLE verein_app LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO verein_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SQL
