from instrumentation import setup_telemetry

logger = setup_telemetry()

import asyncio
import json
import os
import time
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from opentelemetry import metrics, trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.trace import Status, StatusCode


app = FastAPI(title="Verificaciones observables")
FastAPIInstrumentor.instrument_app(app)
meter = metrics.get_meter(__name__)
requests = meter.create_counter("probe.requests", description="Solicitudes del ejercicio")
duration = meter.create_histogram("probe.duration", unit="s", description="Duración de la operación")


def observe(route, status, started):
    span = trace.get_current_span()
    elapsed = time.monotonic() - started
    span.set_attribute("request.id", uuid4().hex)
    span.set_attribute("verification.status_class", f"{status // 100}xx")
    trace_id = f"{span.get_span_context().trace_id:032x}"
    failed = status >= 500
    if failed:
        span.set_status(Status(StatusCode.ERROR, "Fallo controlado de verificación"))
    labels = {
        "route": route, "status_class": f"{status // 100}xx",
        "outcome": "bad" if failed or elapsed > 0.5 else "good",
    }
    requests.add(1, labels)
    duration.record(elapsed, labels)
    message = json.dumps({"level": "ERROR" if failed else "INFO", "route": route,
                          "status": status, "trace_id": trace_id, "duration_ms": round(elapsed * 1000)})
    (logger.error if failed else logger.info)(message)
    return trace_id


@app.get("/checks")
async def checks():
    started = time.monotonic()
    file = Path(os.environ.get("EVIDENCE_FILE", "/app/fixture.json"))
    try:
        report = json.loads(file.read_text(encoding="utf-8"))
        result = {name: report[name] for name in (
            "confirmados_productor", "registros_proyeccion", "registros_auditoria",
            "reentrega_reconocida", "republicacion_idempotente",
        )}
    except (OSError, ValueError, KeyError) as exc:
        identifier = observe("/checks", 500, started)
        raise HTTPException(500, {"trace_id": identifier, "message": "Evidencia no disponible"}) from exc
    return {"checks": result, "trace_id": observe("/checks", 200, started)}


@app.get("/test/slow")
async def controlled_latency():
    started = time.monotonic()
    await asyncio.sleep(0.62)
    return {"trace_id": observe("/test/slow", 200, started)}


@app.get("/test/error")
async def controlled_error():
    identifier = observe("/test/error", 500, time.monotonic())
    raise HTTPException(500, {"trace_id": identifier, "message": "Fallo controlado"})
