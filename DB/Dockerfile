FROM postgres:18
COPY init.sql /docker-entrypoint-initdb.d/
COPY --chmod=755 replication.sh /docker-entrypoint-initdb.d/
