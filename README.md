# Gemelo digital de riego

> **Asignatura:** Empresa Inteligente y Gemelos Digitales  
> **Autor:** Álvaro Iglesias González  
> **Enfoque:** Gemelo digital en lazo cerrado sobre simulador · Sectores **S1**, **S4** y **S5** · Despliegue con Docker Compose

---

## 1. Motivo y propósito del proyecto

Regular el riego de forma manual o mediante horarios fijos expone el cultivo a dos extremos: **regar en exceso** (desperdiciando agua y lavando el sustrato) o **regar por defecto** (provocando estrés hídrico ante picos de calor o radiación).

Este proyecto implementa un **gemelo digital de riego** que centraliza la lectura de humedad, la estimación y previsión del modelo, la decisión de riego y el seguimiento visual en un panel web, operando en **lazo cerrado sobre un simulador** a partir del dataset de **Arnesano (Apulia, Italia, 2025)**.

| Aspecto | Definición en el proyecto |
| :--- | :--- |
| **Sectores activos** | **S1** (tomate en campo abierto), **S4** (calabacín) y **S5** (arándano) |
| **Exclusiones del alcance** | **S2** (señal casi plana), **S3** (sonda sin lecturas válidas desde junio) y fertirrigación |
| **Lazo de retorno** | Actuación sobre válvulas y estado simulados con trazabilidad de órdenes y control del usuario |
| **Nota sobre caudal en S5** | Existe una discrepancia documentada entre la configuración fusionada (`0,4 L/min`) y el fichero de caudales nominales (`1,1 L/min`), sin afectar al modelo de humedad |

---

## 2. Cómo ponerlo en marcha y verlo

### Levantar el sistema y abrir el panel

Desde la raíz del repositorio, ejecuta:

```bash
docker compose up -d --build
```

Una vez que el servicio aparezca como `healthy` al consultar `docker compose ps`, abre el panel web en tu navegador:

* **URL del panel:** `http://127.0.0.1:8765`

### Comandos útiles de operación y pruebas

| Acción | Comando |
| :--- | :--- |
| **Ver estado del servicio** | `docker compose ps` |
| **Ver registros en vivo** | `docker compose logs -f gemelo` |
| **Ejecutar pruebas automáticas** | `docker compose run --rm gemelo python -m unittest discover -s tests -t .` |
| **Detener conservando datos** | `docker compose down` |

---

## 3. Qué muestra y cómo funciona el panel web

El panel (`src/gemelo/panel_web/index.html`, servido por `panel.py`) reúne en una sola vista la supervisión en directo, las comparativas, la maqueta y los controles de demostración:

| Zona del panel | Qué muestra y qué permite hacer |
| :--- | :--- |
| **Cabecera y control global** | Estado del enlace con el activo, botones de **Pausar / Reanudar**, selector de **Velocidad**, botón para **Cortar / Restaurar enlace** y reloj simulado |
| **Comparativa superior** | Tabla comparativa frente al riego de referencia (tiempo en rango, minutos de válvula, litros estimados y ahorro estimado) junto con la nota de simulación |
| **Esquema en vivo (`SVG`)** | Depósito, tubería principal, sectores con su humedad y calidad/estimación, sondas, válvulas (`V`) sincronizadas en tiempo real con el estado de la tarjeta, pasarela de campo, gemelo digital y meteorología; al pulsar sondas o válvulas se selecciona el elemento en la maqueta |
| **Tarjetas por sector** | Lectura de sonda y calidad (`ok`, `saturado`, `sin_dato`, `sospechoso`, `invalido`), estimación, previsión, estado de válvula, diagnóstico, aviso claro cuando la sonda es sospechosa (indicando que la decisión no se ancla a esa lectura y sigue con el modelo), minutos ordenados hoy, gráfica en `<canvas>`, atascar/liberar sonda (con aviso inmediato en la demostración) y anular última orden |
| **Guion de la demostración** | Accesos rápidos para *Funcionamiento normal*, *Ola de calor*, *Sonda atascada*, *Corte de enlace a ×1440* y *Restablecer todo* |
| **Alertas, decisiones y límite diario** | Historial de alertas (incluidos avisos inmediatos al atascar o liberar manualmente una sonda en demo), decisiones de riego filtradas para mostrar las órdenes efectivas (`minutos > 0`) o anuladas (`anulada`) sin el ruido de las evaluaciones de `0 min`, y el ajuste del **Máximo diario por sector (min)** con nota explicativa del tope diario por sector |
| **Escenario (no se ejecuta)** | Permite probar **Radiación ×** y **Lluvia ×** por sector mostrando el resultado en el panel con indicadores visuales (incluyendo `OBLIGADO A REGAR`, `EXCESO DE AGUA` en rojo y `SIN RIEGO`) sin modificar el estado real ni las válvulas |
| **Maqueta digital** | Árbol jerárquico (`ARN`) y tabla con `Tag`, `V`, `Q` y `K` del elemento seleccionado |

---

## 4. Funcionamiento de cada archivo del código (`src/gemelo/`)

| Archivo | Función dentro del gemelo digital |
| :--- | :--- |
| `sistema.py` | Ensambla los módulos sobre el bus y coordina el funcionamiento general del sistema |
| `bus.py` | Implementa el bus de mensajes interno con suscripciones y valores retenidos |
| `mensajes.py` | Define la estructura de los mensajes con valor (`v`), calidad (`q`) y marca temporal (`k`) |
| `calidad.py` | Aplica las reglas de validación, recorte y clasificación de calidad de las señales |
| `datos.py` | Carga y prepara los datos del dataset de referencia para su uso en el sistema |
| `simulador.py` | Gestiona el reloj simulado, la reproducción/simulación del activo, las válvulas, la comparativa y la inyección de fallos (corte de enlace y sonda atascada/liberada) |
| `conectores.py` | Implementa `ConectorSim` y `ConectorMet` para traducir señales, asignar calidad, controlar la falta de datos y suministrar información meteorológica |
| `modelo.py` | Ejecuta `ServicioModelo` con los parámetros cargados desde `cuaderno/salidas/parametros_gemelo.json` y evalúa la validez de las estimaciones |
| `diagnostico.py` | Ejecuta `ServicioDiagnostico` para detectar anomalías en las sondas y emitir alertas |
| `decision.py` | Ejecuta `ServicioDecision` para calcular minutos de riego en las horas programadas, aplicar el límite diario y gestionar la anulación de órdenes |
| `historico.py` | Persiste en SQLite, organizada por sesiones, la información de señales, decisiones y alertas |
| `mantenimiento.py` | Gestiona las operaciones de copia de seguridad y restauración del histórico |
| `maqueta.py` | Lee `maqueta/maqueta.json` y expone sectores, elementos, bandas, caudales y tags |
| `panel.py` | Sirve la interfaz web, los eventos en directo (`SSE`), los endpoints HTTP, las alertas inmediatas de sonda, el filtrado de decisiones (`minutos > 0` o `anulada`) y las peticiones de control y escenarios |
| `panel_web/index.html` | Interfaz web del panel en HTML, CSS y JavaScript (`SVG` y `<canvas>`) con válvulas sincronizadas, aviso de sonda sospechosa, nota del límite diario y escenarios hipotéticos |
| `ejecutar_local.py` | Punto de entrada y utilidades para ejecución local y comparativas desde línea de comandos |

---

## 5. Resto de archivos y documentación del repositorio

| Ruta | Contenido y motivo en el repositorio |
| :--- | :--- |
| `maqueta/maqueta.json` | Fuente estructurada con la jerarquía, sectores, bandas, caudales y tags del sistema |
| `maqueta/maqueta.gltf` | Modelo geométrico esquemático en formato gITF 2.0 con jerarquía y metadatos |
| `cuaderno/` y `cuaderno/salidas/parametros_gemelo.json` | Cuaderno de análisis/calibración/validación y fichero JSON de parámetros consumido por el modelo |
| `datos/arnesano/` | Datos del dataset de Arnesano (2025) utilizados como referencia |
| `scripts/copia_seguridad.ps1`, `scripts/copia_seguridad.sh`, `scripts/restaurar.ps1`, `scripts/restaurar.sh` | Scripts para realizar copias de seguridad y restaurar el histórico en Windows y Linux/macOS |
| `Dockerfile`, `docker-compose.yml`, `docker-compose.dev.yml` | Definición del contenedor, volúmenes, red local (`127.0.0.1:8765`, configurable con `PUERTO_PANEL`) y entorno de desarrollo |
| `tests/` | Suite de pruebas automáticas ejecutables con `unittest` |
| `docs/01_CONOPS.md` | Concepto de operaciones: propósito, alcance, actores, objetivos, servicios, capacidades, escenarios, OV-1 y limitaciones |
| `docs/02_requisitos.md` | Requisitos (`REQ-01` a `REQ-37`), componentes, métodos de verificación y trazabilidad |
| `docs/03_interfaces_y_tags.md` | Conectores, formato de mensajes, calidades, catálogo de tags, endpoints y desconexión |
| `docs/04_diseno.md` | Diseño del sistema: arquitectura por capas, comparativa demo vs. despliegue real, módulos, flujos, operación y evolución |
| `docs/05_maqueta_digital.md` | Maqueta digital: jerarquía, trazabilidad con el dataset, bandas, caudal de `S5` y uso en los módulos |
| `docs/procedimientos.md` | Guía operativa de arranque, parada, reinicio, copias, restauración, pruebas, desarrollo y resolución de problemas |