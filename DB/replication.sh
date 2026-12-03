#!/bin/sh
set -eu

: "${REPLICATION_PASSWORD:?Задай пароль репликации}"

psql -X -v ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv repl_password REPLICATION_PASSWORD
CREATE ROLE replicator WITH LOGIN REPLICATION PASSWORD :'repl_password';
SQL

printf '\nhost replication replicator samenet scram-sha-256\n' \
    >> "$PGDATA/pg_hba.conf"
