#!/bin/sh
set -eu

data_parent=$(dirname "$PGDATA")

# Подготовить папку на томе и продолжить от пользователя postgres.
if [ "$(id -u)" -eq 0 ]; then
    install -d -m 700 -o postgres -g postgres "$data_parent"
    install -d -m 750 -o postgres -g postgres /var/log/pg-replica
    exec gosu postgres "$0"
fi

: "${PRIMARY_HOST:?Укажи адрес основной БД}"
: "${REPLICATION_USER:?Укажи пользователя репликации}"
: "${REPLICATION_PASSWORD:?Укажи пароль репликации}"
export PGPASSWORD="$REPLICATION_PASSWORD"

if [ ! -s "$PGDATA/PG_VERSION" ]; then
    echo "Жду основную БД: $PRIMARY_HOST"

    if ! timeout 60 sh -c '
        until pg_isready -q -h "$PRIMARY_HOST" -U "$REPLICATION_USER" -d postgres; do
            sleep 2
        done
    '; then
        echo "Основная БД не ответила за 60 секунд" >&2
        exit 1
    fi

    echo "Копирую данные основной БД"
    staging=$(mktemp -d "$data_parent/.basebackup.XXXXXX")
    trap 'rm -rf -- "$staging"' EXIT

    pg_basebackup \
        -h "$PRIMARY_HOST" \
        -U "$REPLICATION_USER" \
        -D "$staging" \
        -R \
        --no-password

    mv -T -- "$staging" "$PGDATA"
    trap - EXIT
fi

if [ ! -f "$PGDATA/standby.signal" ]; then
    echo "В каталоге данных нет standby.signal. Проверь, что это том реплики." >&2
    exit 1
fi

exec postgres -D "$PGDATA" \
    -c logging_collector=on \
    -c log_directory=/var/log/pg-replica \
    -c log_filename=postgresql.log
