# Restaura el histórico desde una copia:  .\scripts\restaurar.ps1 copias\historico_AAAAMMDD_HHMMSS.sqlite
param([Parameter(Mandatory = $true)][string]$Archivo)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path $Archivo)) { throw "No existe $Archivo" }
$nombre = Split-Path $Archivo -Leaf
if (-not (Test-Path (Join-Path 'copias' $nombre))) { throw "La copia debe estar dentro de la carpeta copias" }
docker compose stop gemelo
docker compose run --rm -T gemelo python -m gemelo.mantenimiento restaurar "/app/copias/$nombre"
$codigo = $LASTEXITCODE
docker compose start gemelo
if ($codigo -ne 0) { throw "La restauración ha fallado; el histórico anterior no se ha tocado" }
Write-Host "Histórico restaurado desde $nombre"
