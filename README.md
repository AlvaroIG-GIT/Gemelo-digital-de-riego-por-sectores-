# Gemelo digital de riego por sectores (Arnesano 2025)

Proyecto de la asignatura de Gemelos Digitales. Gemelo digital de una explotación agrícola con riego por sectores: estima la humedad del suelo de cada sector, valida el modelo con datos reales y compara, en simulación, una política de riego basada en el modelo con el riego real de la explotación.

## Estado del proyecto

| Parte | Estado |
|---|---|
| CONOPS (propósito, usuarios, servicios, capacidades) | Hecho, pendiente de cierre final |
| Cuaderno de datos, modelo y validación | Hecho |
| Requisitos y trazabilidad | Pendiente |
| Arquitectura, catálogo de tags y maqueta digital | Pendiente |
| Servicios, simulador en tiempo real y panel | Pendiente |
| Despliegue con Docker | Pendiente |
| Verificación y plan de sostenimiento | Pendiente |

## Contenido

```
cuaderno/
  gemelo_riego_arnesano.ipynb   cuaderno de calidad del dato, modelo, calibración y validación
  salidas/                      resultados que genera el cuaderno
    parametros_gemelo.json      parámetros y métricas del modelo
    metricas_validacion.csv     RMSE y MAE frente a la persistencia
    simulacion_politica.csv     comparación gemelo frente a riego real
    figuras/                    gráficas
datos/                          CSV del dataset (no se versionan, ver abajo)
docs/                           documentación técnica
```

## Datos

Se usa el dataset *Soil Moisture, Irrigation Actuator and Weather Dataset from a Multi-Sector Precision-Irrigation* (Adamo, Colizzi, Dimauro, Guerriero y Lomonte), Mendeley Data, DOI 10.17632/c837v6p8ph.2, licencia CC BY 4.0.

Para ejecutar el cuaderno se necesitan, de la capa `merged` y de la carpeta de eventos, los ficheros `dataset_zone_1.csv` … `dataset_zone_5.csv` y `final_irrigation_events.csv`. Colócalos en `datos/` o indica su ruta con la variable de entorno `GEMELO_DATA`.

## Cómo ejecutar el cuaderno

1. Instala Python 3.11 o superior y las librerías: `pandas`, `numpy`, `scipy`, `matplotlib` y `jupyter`.
2. Coloca los CSV en `datos/`.
3. Abre `cuaderno/gemelo_riego_arnesano.ipynb` y ejecuta todas las celdas. Los resultados se guardan en `cuaderno/salidas/`.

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