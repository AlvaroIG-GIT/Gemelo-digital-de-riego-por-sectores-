#!/usr/bin/env sh
# Restaura el histórico desde una copia:  ./scripts/restaurar.sh copias/historico_AAAAMMDD_HHMMSS.sqlite
set -e
[ -f "$1" ] || { echo "Uso: $0 copias/historico_AAAAMMDD_HHMMSS.sqlite"; exit 1; }
nombre=$(basename "$1")
[ -f "copias/$nombre" ] || { echo "La copia debe estar dentro de la carpeta copias"; exit 1; }
docker compose stop gemelo
codigo=0
docker compose run --rm -T gemelo python -m gemelo.mantenimiento restaurar "/app/copias/$nombre" || codigo=$?
docker compose start gemelo
[ "$codigo" -eq 0 ] || { echo "La restauración ha fallado; el histórico anterior no se ha tocado"; exit 1; }
echo "Histórico restaurado desde $nombre"
