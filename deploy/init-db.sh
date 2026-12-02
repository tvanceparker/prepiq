#!/bin/bash
# Sourced by the official entrypoint on first initialization only.
[[ "$PREPIQ_ADMIN_PASSWORD" =~ ^[a-f0-9]{64}$ ]] || exit 1
docker_process_sql <<EOSQL
CREATE USER IF NOT EXISTS 'prepiq_admin'@'%' IDENTIFIED BY '${PREPIQ_ADMIN_PASSWORD}';
GRANT ALL PRIVILEGES ON prepiq.* TO 'prepiq_admin'@'%';
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'prepiq_app'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON prepiq.* TO 'prepiq_app'@'%';
EOSQL
