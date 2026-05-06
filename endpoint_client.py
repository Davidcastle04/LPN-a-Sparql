"""
endpoint_client.py
Ejecución de consultas SPARQL contra endpoints públicos.
"""

import time
import requests

try:
    from SPARQLWrapper import SPARQLWrapper, JSON, SPARQLExceptions
    SPARQLWRAPPER_AVAILABLE = True
except ImportError:
    SPARQLWRAPPER_AVAILABLE = False


ENDPOINTS = {
    "dbpedia": "https://dbpedia.org/sparql",
    "wikidata": "https://query.wikidata.org/sparql",
}

USER_AGENT = (
    "NLQ-SPARQL-Academic/1.0 "
    "(Academic project; Web Semántica Social 2025/26)"
)


def execute_query(query: str, endpoint: str = "dbpedia", timeout: int = 30) -> dict:
    """
    Ejecuta una consulta SPARQL contra el endpoint indicado.

    Returns:
        {
            "success": bool,
            "results": list[dict],   # lista de bindings
            "columns": list[str],
            "elapsed": float,        # segundos
            "error": str,
            "raw": dict,             # respuesta JSON completa
        }
    """
    url = ENDPOINTS.get(endpoint.lower(), endpoint)

    if SPARQLWRAPPER_AVAILABLE:
        return _execute_with_wrapper(query, url, timeout)
    else:
        return _execute_with_requests(query, url, timeout)


# ─────────────────────────────────────────────────────────────────────────────
# Implementación con SPARQLWrapper
# ─────────────────────────────────────────────────────────────────────────────

def _execute_with_wrapper(query: str, url: str, timeout: int) -> dict:
    t0 = time.perf_counter()
    try:
        sparql = SPARQLWrapper(url, agent=USER_AGENT)
        sparql.setQuery(query)
        sparql.setReturnFormat(JSON)
        sparql.setTimeout(timeout)
        raw = sparql.queryAndConvert()
    except SPARQLExceptions.QueryBadFormed as e:
        return _error_result(str(e), time.perf_counter() - t0)
    except SPARQLExceptions.EndPointNotFound:
        return _error_result(f"Endpoint no encontrado: {url}", time.perf_counter() - t0)
    except Exception as e:
        return _error_result(str(e), time.perf_counter() - t0)

    elapsed = time.perf_counter() - t0
    return _parse_json_results(raw, elapsed)


# ─────────────────────────────────────────────────────────────────────────────
# Implementación con requests (fallback)
# ─────────────────────────────────────────────────────────────────────────────

def _execute_with_requests(query: str, url: str, timeout: int) -> dict:
    t0 = time.perf_counter()
    headers = {
        "Accept": "application/sparql-results+json",
        "User-Agent": USER_AGENT,
    }
    params = {"query": query, "format": "json"}
    try:
        r = requests.get(url, params=params, headers=headers, timeout=timeout)
        r.raise_for_status()
        raw = r.json()
    except requests.exceptions.Timeout:
        return _error_result("Timeout al ejecutar la consulta.", time.perf_counter() - t0)
    except requests.exceptions.HTTPError as e:
        return _error_result(f"HTTP {e.response.status_code}: {e.response.text[:200]}", time.perf_counter() - t0)
    except Exception as e:
        return _error_result(str(e), time.perf_counter() - t0)

    elapsed = time.perf_counter() - t0
    return _parse_json_results(raw, elapsed)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _parse_json_results(raw: dict, elapsed: float) -> dict:
    try:
        columns = raw["head"]["vars"]
        bindings = raw["results"]["bindings"]
        rows = []
        for b in bindings:
            row = {col: b.get(col, {}).get("value", "") for col in columns}
            rows.append(row)
        return {
            "success": True,
            "results": rows,
            "columns": columns,
            "elapsed": round(elapsed, 3),
            "error": "",
            "raw": raw,
        }
    except (KeyError, TypeError) as e:
        return _error_result(f"Error al parsear resultados: {e}", elapsed)


def _error_result(msg: str, elapsed: float) -> dict:
    return {
        "success": False,
        "results": [],
        "columns": [],
        "elapsed": round(elapsed, 3),
        "error": msg,
        "raw": {},
    }
