# Gemelo digital de riego: panel, simulador, conectores y servicios en un único contenedor.
# No tiene dependencias externas (solo la biblioteca estándar de Python), así que la construcción es corta.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY src/ src/
COPY tests/ tests/
COPY maqueta/ maqueta/
COPY cuaderno/salidas/parametros_gemelo.json cuaderno/salidas/metricas_validacion.csv cuaderno/salidas/
COPY iniciar_panel.py ejecutar_local.py ./

# Se ejecuta como root dentro del contenedor para que los volúmenes y la carpeta de copias
# funcionen igual en Windows, Mac y Linux. El puerto solo se publica en 127.0.0.1 (ver docker-compose.yml).
RUN mkdir -p salidas_ejecucion copias

EXPOSE 8765
CMD ["python", "iniciar_panel.py", "--host", "0.0.0.0", "--puerto", "8765", "--sin-navegador"]
