# Observabilidad de un servicio de verificaciones

Demostración reproducible con FastAPI, OpenTelemetry Collector, Prometheus, Loki, Tempo y Grafana. Los datos son sintéticos. La evidencia y el tablero se verificaron en Grafana local. El perfil para Grafana Cloud se incluye por separado y requiere una cuenta y credenciales habilitadas para el destino.

## Ejecutar

```sh
docker compose up --build -d
python verificar.py --output evidencias/validacion-sintetica.json
docker compose logs --tail 200 collector
docker compose stop
```

Abrí [el tablero local](http://127.0.0.1:18300/d/verification-red/) con un intervalo de 15 minutos y ejecutá la prueba nuevamente si necesitás datos recientes. El backend escucha en `127.0.0.1:18800`. `/checks` lee un resumen de ejemplo, `/test/slow` simula una espera de 620 ms y `/test/error` devuelve un 500 deliberado. Borrar los volúmenes no es necesario.

## Instrumentación y diagnóstico

El SDK se inicia en `instrumentation.py` antes de importar FastAPI. Trazas, logs y métricas salen por OTLP al Collector. Los puertos del receptor son 4317 para gRPC y 4318 para HTTP. La configuración incorpora un límite de memoria, procesamiento por lotes, reducción de cardinalidad y muestreo posterior basado en errores, latencia y porcentaje de solicitudes sanas. Las métricas contabilizan todo el tráfico y cada log de error permite consultar su traza por ID.

Abrí el panel de errores, copiá el `trace_id` mostrado y consultalo en el origen Tempo desde Explore o en `http://127.0.0.1:18320/api/traces/<trace_id>`. Consultá [el resultado reproducible](evidencias/validacion-sintetica.json) y [la captura de Grafana](evidencias/dashboard.jpg). La prueba registró 33 solicitudes, recuperó las 9 trazas de errores o lentitud y confirmó que 23 de las 24 trazas sanas quedaron fuera de la muestra. Un solo lote no estima con precisión la tasa de muestreo. En un nuevo lote el resultado probabilístico puede variar.

## Grafana Cloud y objetivos

`otel-collector-config.yaml` incluye `otlphttp/destination` y `basicauth/grafana`. Obtené el endpoint OTLP, el ID de la instancia y un token del stack. Cargalos desde variables de entorno según `.env.example` al cambiar el archivo montado del Collector. La entrega local usa `otel-collector-local.yaml`. El perfil Cloud se puede validar sin enviarlo a la red. Evitá usar el exportador detallado de depuración con tráfico real.

El SLI usa el contador `probe_requests_total{outcome="good"}`. Una solicitud es buena cuando se completa en hasta 500 ms y tiene código menor que 500. El SLO de referencia es 99% en 30 días y admite 10 solicitudes malas cada 1.000. El diseño y supuestos del presupuesto de error están en [las decisiones técnicas](DECISIONES.md). El tablero incluye tráfico, porcentaje de errores HTTP 5xx, latencia p95 calculada a partir del histograma y logs de errores correlacionados por ID. Las alertas de burn rate se plantean como regla operativa de referencia. La prueba utiliza fallas controladas y no configura un canal de notificaciones.
