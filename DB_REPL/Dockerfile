FROM postgres:18
COPY --chmod=755 replica-entrypoint.sh /usr/local/bin/replica-entrypoint.sh
ENTRYPOINT ["/usr/local/bin/replica-entrypoint.sh"]
