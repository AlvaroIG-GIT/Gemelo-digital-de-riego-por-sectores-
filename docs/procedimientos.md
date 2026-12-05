# Procedimientos de operación del gemelo digital de riego

Requisitos: Docker con Docker Compose, y el repositorio clonado con la carpeta `datos/arnesano` (el dataset).
Todos los comandos se lanzan desde la raíz del repositorio.

## Arranque

    docker compose up -d --build

La primera vez descarga la imagen base de Python y construye la del gemelo. El panel queda en
http://127.0.0.1:8765 (para otro puerto: `PUERTO_PANEL=9000 docker compose up -d`, o en PowerShell
`$env:PUERTO_PANEL=9000; docker compose up -d`).
Comprobar que está sano: `docker compose ps` debe mostrar el estado `healthy` al cabo de unos 40 segundos.

## Parada

    docker compose down

Para el panel y cierra el histórico guardándolo. El histórico sigue en el volumen `historico` y los datos
no se pierden. Para borrar también el histórico: `docker compose down -v` (pide antes una copia de seguridad).

## Reinicio

    docker compose restart gemelo

El reloj simulado vuelve a empezar, pero el histórico anterior se conserva: cada arranque añade una *sesión*.
Las sesiones se ven en http://127.0.0.1:8765/api/sesiones y cada consulta de histórico puede pedir
`sesion=actual`, `sesion=todas` o el identificador de una sesión.

## Copia de seguridad

Con el panel en marcha:

    .\scripts\copia_seguridad.ps1        (PowerShell)
    ./scripts/copia_seguridad.sh         (Linux y Mac)

Crea `copias/historico_AAAAMMDD_HHMMSS.sqlite`. La copia es segura aunque el panel esté escribiendo.
Conviene guardar las copias fuera del equipo (otro disco o la nube).

## Restauración

    .\scripts\restaurar.ps1 copias\historico_AAAAMMDD_HHMMSS.sqlite
    ./scripts/restaurar.sh copias/historico_AAAAMMDD_HHMMSS.sqlite

Para el panel, comprueba que la copia es válida, guarda el histórico actual como
`historico.sqlite.antes_de_restaurar` dentro del volumen, lo sustituye por la copia y arranca de nuevo.
Si la copia no es válida, no se toca nada. La copia debe estar dentro de la carpeta `copias`.

## Pruebas automáticas

    docker compose run --rm gemelo python -m unittest discover -s tests -t .

Debe terminar con `OK` (71 pruebas o más).

## Entorno de desarrollo

    docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build

Usa el código y la maqueta del repositorio sin reconstruir la imagen y empieza un histórico nuevo en cada arranque.

## Actualización de la maqueta o del modelo

- Maqueta: editar `maqueta/maqueta.json` y reconstruir (`docker compose up -d --build`).
- Parámetros del modelo: volver a ejecutar el cuaderno, copiar `parametros_gemelo.json` a `cuaderno/salidas/` y reconstruir.
  Hay que revalidar el modelo (métricas del cuaderno) antes de darlo por bueno.

## Problemas frecuentes

| Síntoma | Qué hacer |
|---|---|
| `port is already allocated` o error 10013 | Otro programa usa el puerto: arrancar con `PUERTO_PANEL=9000` |
| El panel arranca pero no hay sectores o falla al cargar datos | Comprobar que existe `datos/arnesano/02_processed_data/Fusionado/dataset_zone_4.csv` |
| `docker compose ps` no llega a `healthy` | Ver los mensajes con `docker compose logs gemelo` |
| Se ve la versión antigua del panel | Recargar con Ctrl+F5 |

## Copia y restauración sin scripts (Windows con restricciones)

Si Windows no permite ejecutar los scripts de la carpeta `scripts`, los mismos pasos se hacen con comandos directos.

Copia de seguridad (con el panel en marcha):

    $ts = Get-Date -Format "yyyyMMdd_HHmmss"
    docker compose exec -T gemelo python -m gemelo.mantenimiento copia --destino "/app/copias/historico_$ts.sqlite"

Restauración desde la copia más reciente:

    $ultima = (Get-ChildItem copias -Filter *.sqlite | Sort-Object LastWriteTime -Descending | Select-Object -First 1).Name
    docker compose stop gemelo
    docker compose run --rm -T gemelo python -m gemelo.mantenimiento restaurar "/app/copias/$ultima"
    docker compose start gemelo
