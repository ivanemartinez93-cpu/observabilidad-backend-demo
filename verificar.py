import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler


opener = build_opener(ProxyHandler({}))
APP = "http://127.0.0.1:18800"
GRAFANA = "http://127.0.0.1:18300"
TEMPO = "http://127.0.0.1:18320"
LOKI = "http://127.0.0.1:18310"
PROM = "http://127.0.0.1:18909"
OK = 24
SLOW = 5
ERRORS = 4


def get(base, path, params=None):
    address = base + path + ("?" + urlencode(params) if params else "")
    try:
        with opener.open(address, timeout=5) as result:
            return result.status, json.load(result)
    except HTTPError as exc:
        try:
            return exc.code, json.load(exc)
        except ValueError:
            return exc.code, {}


def request(kind):
    paths = {"healthy": "/checks", "slow": "/test/slow", "error": "/test/error"}
    status, payload = get(APP, paths[kind])
    assert status == (500 if kind == "error" else 200), (kind, status, payload)
    identifier = payload["detail"]["trace_id"] if kind == "error" else payload["trace_id"]
    return kind, identifier


def repeated(callback, seconds=50):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            current = callback()
            if current:
                return current
        except URLError:
            pass
        time.sleep(1)
    raise RuntimeError("Se agotó la espera de confirmación")


def prometheus(query):
    status, payload = get(PROM, "/api/v1/query", {"query": query})
    assert status == 200 and payload["status"] == "success", payload
    return payload["data"]["result"]


def trace(identifier):
    status, data = get(TEMPO, "/api/traces/" + identifier)
    assert status in (200, 404), (status, identifier)
    return data if status == 200 else None


def logs_for(identifier):
    expression = '{service_name="verification-demo"} |= "ERROR" | json | trace_id="' + identifier + '"'
    status, data = get(LOKI, "/loki/api/v1/query_range", {"query": expression, "limit": 5})
    assert status == 200, (status, data)
    return data["data"]["result"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    params = parser.parse_args()
    repeated(lambda: get(GRAFANA, "/api/health")[0] == 200)
    repeated(lambda: get(APP, "/openapi.json")[0] == 200)

    ids = {kind: [] for kind in ("healthy", "slow", "error")}
    with ThreadPoolExecutor(max_workers=5) as workers:
        for round_number in range(4):
            work = ["healthy"] * 6 + ["error"] + ["slow"] * (2 if round_number == 0 else 1)
            for kind, identifier in workers.map(request, work):
                ids[kind].append(identifier)
            time.sleep(2)

    error_id = ids["error"][0]
    repeated(lambda: logs_for(error_id))
    recovered_trace = repeated(lambda: trace(error_id))
    assert error_id not in ("0" * 32, "")
    assert '"key": "request.id"' not in json.dumps(recovered_trace)
    for identifier in ids["error"] + ids["slow"]:
        repeated(lambda: trace(identifier))

    combined_id = ids["healthy"][0]
    retained_healthy = sum(trace(identifier) is not None for identifier in ids["healthy"])
    assert retained_healthy < OK, "Sanity check: no se observó descarte del tráfico sano"
    request_series = repeated(lambda: prometheus("probe_requests_total"))
    assert sum(float(s["value"][1]) for s in request_series) >= OK + SLOW + ERRORS
    assert all("request_id" not in s["metric"] and "trace_id" not in s["metric"] for s in request_series)
    percentile = repeated(lambda: prometheus(
        'histogram_quantile(0.95, sum by (le) (rate(probe_duration_seconds_bucket[5m])))'
    ))
    dashboard = repeated(lambda: get(GRAFANA, "/api/dashboards/uid/verification-red")[1].get("dashboard"))
    proof = {
        "solicitudes_de_prueba": {kind: len(values) for kind, values in ids.items()},
        "trazas_error_y_lentas_recuperadas": ERRORS + SLOW,
        "trazas_sanas_conservadas": retained_healthy,
        "trazas_sanas_descartadas": OK - retained_healthy,
        "trace_id_error_ejemplo": error_id,
        "trace_id_sano_ejemplo": combined_id,
        "metrica_series": len(request_series),
        "p95_segundos": float(percentile[0]["value"][1]),
        "dashboard_uid": dashboard["uid"],
        "loki_tempo_correlacionados": True,
    }
    params.output.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(proof, indent=2))


if __name__ == "__main__":
    main()
