#!/bin/bash
# Lo ejecuta el entrypoint de MariaDB al crear la BD. Usuario de solo lectura para el agente.
pass_sql="${AGENTE_RO_PASSWORD//\'/\'\'}"
docker_process_sql --database=mysql <<<"CREATE USER IF NOT EXISTS 'agente_ro'@'%' IDENTIFIED BY '${pass_sql}'; GRANT SELECT ON game.* TO 'agente_ro'@'%';"
