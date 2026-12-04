# Gemelo digital de riego por sectores (Arnesano 2025)

Proyecto de la asignatura de Gemelos Digitales. Gemelo digital de una explotación agrícola con riego por sectores: estima la humedad del suelo de cada sector, valida el modelo con datos reales y compara, en simulación, una política de riego basada en el modelo con el riego real de la explotación.

## Estado del proyecto

| Parte | Estado |
|---|---|
| CONOPS (propósito, usuarios, servicios, capacidades) | Hecho, pendiente de cierre final |
| Cuaderno de datos, modelo y validación | Hecho |
| Requisitos y trazabilidad | Hecho |
| Interfaces y catálogo de tags | Hecho |
| Arquitectura y documento de diseño | Hecho |
| Maqueta digital | Hecho |
| Núcleo, simulador, conectores y servicios (ejecución local) | Hecho |
| Panel web | Hecho |
| Despliegue con Docker | Pendiente |
| Verificación y plan de sostenimiento | Pendiente |

## Contenido

```
docs/
  01_CONOPS.pdf                 propósito, usuarios, servicios y capacidades
  02_requisitos.pdf             36 requisitos con trazabilidad
  03_interfaces_y_tags.pdf      protocolo, mensajes V/Q/K y catálogo de tags
cuaderno/
  gemelo_riego_arnesano.ipynb   calidad del dato, modelo, calibración y validación
  salidas/                      resultados que genera el cuaderno
    parametros_gemelo.json      parámetros y métricas del modelo
    metricas_validacion.csv     RMSE y MAE frente a la persistencia
    simulacion_politica.csv     comparación gemelo frente a riego real
    figuras/                    gráficas
datos/
  arnesano/                     dataset original (ver sección Datos)
```

## Datos

Se usa el dataset *Soil Moisture, Irrigation Actuator and Weather Dataset from a Multi-Sector Precision-Irrigation Field Trial* (Adamo, Colizzi, Dimauro, Guerriero y Lomonte), Mendeley Data, DOI 10.17632/c837v6p8ph.2, licencia CC BY 4.0. Está incluido en `datos/arnesano/`.

Los ficheros `README.md`, `DATA_DICTIONARY.md` y `03_code/README.md` de `datos/arnesano/` son la documentación original del dataset, en inglés. La documentación de este proyecto está en `docs/`.

No se incluyen `raw_measurements.csv` (249 MB) y `raw_actuators.csv` (137 MB) por superar el límite de GitHub. No son necesarios para ejecutar el cuaderno, que usa la capa `merged`. Pueden descargarse del dataset original (DOI 10.17632/c837v6p8ph.2).

## Cómo ejecutar el cuaderno

1. Instala Python 3.11 o superior y las librerías `pandas`, `numpy`, `scipy`, `matplotlib` y `jupyter`.
2. Abre `cuaderno/gemelo_riego_arnesano.ipynb` y ejecuta todas las celdas. Encuentra los datos en `datos/arnesano` sin configurar nada.
3. Los resultados se guardan en `cuaderno/salidas/`.

## Cómo ejecutar el gemelo en local

    python -m unittest discover -s tests -t .       # 71 pruebas automáticas
    python ejecutar_local.py --dias 3                # demo en terminal
    python iniciar_panel.py --puerto 8765            # panel web en http://127.0.0.1:8765

## Código

- `src/gemelo/`: calidad del dato, mensajes, maqueta, modelo, decisión, diagnóstico, simulador, conectores, servicios, histórico y panel.
- `tests/`: pruebas automáticas de cada requisito.
- `ejecutar_local.py` e `iniciar_panel.py`: lanzadores de la demo en terminal y del panel web.

## Sectores y alcance

- **Sectores principales:** 4 (calabacín) y 5 (arándano).
- **Sector secundario:** 1 (tomate), con validación débil.
- **Descartados:** 2 (señal casi plana) y 3 (sonda sin lecturas válidas desde junio).

## Limitaciones

- El riego del dataset está reconstruido a partir de señales de válvula, no medido con caudalímetro.
- La sonda de humedad informa de forma intermitente y en escala relativa 0–100.
- El clima procede de reanálisis ERA5, no de una estación en la parcela.
- La explotación incluye cultivos en campo abierto y en maceta, no es un invernadero estricto.
- El ahorro de agua es una estimación en simulación, no una medición.
- La actuación sobre las electroválvulas es simulada.

## Licencia y autoría

Autor: _tu nombre_. Asignatura de Gemelos Digitales, Universidad Intercontinental de la Empresa.
Los datos originales pertenecen a sus autores (CC BY 4.0); cítalos si reutilizas el trabajo.