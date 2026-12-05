#!/usr/bin/env sh
# Crea una copia del histórico en ./copias (el panel debe estar en marcha).
set -e
ts=$(date +%Y%m%d_%H%M%S)
docker compose exec -T gemelo python -m gemelo.mantenimiento copia --destino "/app/copias/historico_$ts.sqlite"
echo "Copia guardada en copias/historico_$ts.sqlite"
