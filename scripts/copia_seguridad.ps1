# Crea una copia del histórico en .\copias (el panel debe estar en marcha).
$ErrorActionPreference = 'Stop'
$ts = Get-Date -Format 'yyyyMMdd_HHmmss'
docker compose exec -T gemelo python -m gemelo.mantenimiento copia --destino "/app/copias/historico_$ts.sqlite"
if ($LASTEXITCODE -ne 0) { throw "La copia ha fallado" }
Write-Host "Copia guardada en copias\historico_$ts.sqlite"
