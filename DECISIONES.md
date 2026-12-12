# Presupuesto y muestreo de telemetría

El SLI mide la proporción de solicitudes instrumentadas que completan con código menor que 500 y en hasta 500 ms. El objetivo de laboratorio es 99% en 30 días. El presupuesto es 1% de solicitudes, equivalente a 10 cada 1.000. Se mide por contador con outcome=good y outcome=bad, y conserva el total sin depender de las trazas muestreadas.

El plan del colector conserva los errores y las trazas de 500 ms o más, y usa un muestreo probabilístico de 10% como regla para el resto. Los 500 ms hacen visible en la práctica la separación entre respuestas normales y el caso lento de 620 ms. El 10% permite observar tráfico sano con menos volumen. Para uso operativo hacen falta una distribución representativa y un criterio acordado de latencia.

Se elimina request.id del span antes de emitirlo. Tampoco se añade como dimensión de contador o histograma. Con 10.000 solicitudes de identificador único y 3 etiquetas de ruta, una serie por identificador produciría hasta 10.000 combinaciones observadas. Tres series de ruta representarían 9.997 series menos en ese ejemplo hipotético. El recuento real también depende de las combinaciones de status_class y outcome. El trace_id sigue en el log y en el contexto de traza para consultar un caso puntual.

Se descartó un muestreo aleatorio uniforme porque habría perdido parte de los errores junto con el tráfico sano. Límite inicial del Collector de 192 MiB, con margen de picos de 48 MiB. Revisar presión de memoria, ingreso de trazas y pérdida observada al aumentar carga.

Para alertar por desgaste, usar la proporción de solicitudes malas dividida por 0,01. Alertar si el burn rate supera 14,4 simultáneamente en 5 min y 1 h, con tráfico suficiente. El laboratorio incluye las consultas y una prueba de fallas controladas. Las notificaciones quedan fuera de la demo.

## PromQL para evaluar el presupuesto en dos ventanas

La consulta devuelve una serie cuando el desgaste supera 14,4 veces el presupuesto en las dos ventanas y ambas contienen por lo menos 20 solicitudes. Un resultado vacío también puede indicar datos ausentes o tráfico insuficiente. Configurar esos estados por separado antes de usar la regla para avisos.

```promql
(
  ((sum(rate(probe_requests_total{outcome="bad"}[5m])) or vector(0))
    / sum(rate(probe_requests_total[5m])) / 0.01 > 14.4)
  and (sum(increase(probe_requests_total[5m])) >= 20)
)
and
(
  ((sum(rate(probe_requests_total{outcome="bad"}[1h])) or vector(0))
    / sum(rate(probe_requests_total[1h])) / 0.01 > 14.4)
  and (sum(increase(probe_requests_total[1h])) >= 20)
)
```
