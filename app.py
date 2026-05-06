# -*- coding: utf-8 -*-
"""
NLQ → SPARQL  |  Web Semántica Social 2025/26
Interfaz en Lenguaje Natural para SPARQL mediante LLMs

Fixes aplicados:
  - Extracción robusta del bloque SPARQL de la respuesta del LLM
  - Encoding UTF-8 correcto al llamar a DBpedia (via requests, no SPARQLWrapper)
  - Detección de exit ANTES de llamar al LLM
  - Prompts mejorados con ejemplos reales y correctos
  - Prefijo rdf: incluido siempre que se use rdf:type
  - Normalización de caracteres especiales en URIs
  - Reintento automático con feedback de error al LLM
"""

import os
import re
import sys
import time
import unicodedata

import requests
from dotenv import load_dotenv
from query_templates import match_template

load_dotenv()

# ─── CONFIGURACIÓN ────────────────────────────────────────────────────────────

LLM_BACKEND   = os.getenv("LLM_BACKEND", "ollama").lower()         # "ollama" | "openrouter"
LLM_MODEL     = os.getenv("LLM_MODEL", "mistral:7b-instruct")
OPENROUTER_KEY= os.getenv("OPENROUTER_API_KEY", "")
ENDPOINT      = os.getenv("ENDPOINT", "dbpedia").lower()            # "dbpedia" | "wikidata"

OLLAMA_URL    = "http://localhost:11434/api/generate"
OPENROUTER_URL= "https://openrouter.ai/api/v1/chat/completions"

DBPEDIA_URL   = "https://dbpedia.org/sparql"
WIKIDATA_URL  = "https://query.wikidata.org/sparql"

MAX_RETRIES   = 2          # reintentos si la consulta falla
TIMEOUT_LLM   = 180        # segundos esperando al LLM
TIMEOUT_SPARQL= 30         # segundos esperando al endpoint

# ─── BANNER ───────────────────────────────────────────────────────────────────

BANNER = r"""
 ███╗   ██╗██╗      ██████╗     ███████╗██████╗  █████╗ ██████╗  ██████╗ ██╗
 ████╗  ██║██║     ██╔═══██╗    ██╔════╝██╔══██╗██╔══██╗██╔══██╗██╔═══██╗██║
 ██╔██╗ ██║██║     ██║   ██║    ███████╗██████╔╝███████║██████╔╝██║   ██║██║
 ██║╚██╗██║██║     ██║▄▄ ██║    ╚════██║██╔═══╝ ██╔══██║██╔══██╗██║▄▄ ██║██║
 ██║ ╚████║███████╗╚██████╔╝    ███████║██║     ██║  ██║██║  ██║╚██████╔╝███████╗
 ╚═╝  ╚═══╝╚══════╝ ╚══▀▀═╝     ╚══════╝╚═╝     ╚═╝  ╚═╝╚═╝  ╚═╝ ╚══▀▀═╝╚══════╝
       Interfaz en Lenguaje Natural para SPARQL  ·  Web Semántica Social 2025/26
"""

# ─── PROMPTS ──────────────────────────────────────────────────────────────────

# IMPORTANTE: Los URIs de DBpedia usan nombres en INGLÉS (dbr:Spain, no dbr:España)
# Los FILTER de idioma usan "es" para resultados en español.

SYSTEM_DBPEDIA = """\
Eres un experto en SPARQL y en el endpoint público de DBpedia (https://dbpedia.org/sparql).
Tu ÚNICA tarea es traducir la pregunta del usuario (en español) a una consulta SPARQL válida.

REGLAS ESTRICTAS — debes seguirlas SIEMPRE:
1. Responde ÚNICAMENTE con la consulta SPARQL. NADA más: sin explicaciones, sin texto antes ni después.
2. Declara SIEMPRE estos prefijos al inicio (incluso si no los usas todos):
   PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
   PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
   PREFIX dbo:  <http://dbpedia.org/ontology/>
   PREFIX dbr:  <http://dbpedia.org/resource/>
   PREFIX dbp:  <http://dbpedia.org/property/>
   PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
3. Los URIs de recursos SIEMPRE en inglés: dbr:Spain (NO dbr:España), dbr:France, dbr:Albert_Einstein.
4. Para nombres propios con espacios, usa guion bajo: dbr:Albert_Einstein.
5. Añade siempre LIMIT 20 al final (salvo que sea COUNT o ASK).
6. Para obtener etiquetas legibles usa: rdfs:label ?label . FILTER(LANG(?label) = "es")
7. NUNCA incluyas texto después de la última llave de cierre }.
8. Si no puedes generar una consulta útil, escribe: SELECT ?error WHERE { BIND("no_posible" AS ?error) }
9. NUNCA uses FILTER para escribir triples. Esto es incorrecto: FILTER(dbr:Europe dbo:partOf ?pais)
10. Las variables deben ser ASCII y empezar por ?, por ejemplo ?pais, ?persona, ?total

EJEMPLOS CORRECTOS:

Pregunta: ¿Cuál es la capital de Francia?
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dbo:  <http://dbpedia.org/ontology/>
PREFIX dbr:  <http://dbpedia.org/resource/>
PREFIX dbp:  <http://dbpedia.org/property/>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
SELECT ?capitalLabel WHERE {
  dbr:France dbo:capital ?capital .
  ?capital rdfs:label ?capitalLabel .
  FILTER(LANG(?capitalLabel) = "es")
} LIMIT 1

Pregunta: ¿Quién fue Albert Einstein?
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dbo:  <http://dbpedia.org/ontology/>
PREFIX dbr:  <http://dbpedia.org/resource/>
PREFIX dbp:  <http://dbpedia.org/property/>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
SELECT ?abstract WHERE {
  dbr:Albert_Einstein dbo:abstract ?abstract .
  FILTER(LANG(?abstract) = "es")
} LIMIT 1

Pregunta: ¿Cuántas provincias tiene España?
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dbo:  <http://dbpedia.org/ontology/>
PREFIX dbr:  <http://dbpedia.org/resource/>
PREFIX dbp:  <http://dbpedia.org/property/>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
SELECT (COUNT(?provincia) AS ?total) WHERE {
  ?provincia rdf:type dbo:Province .
  ?provincia dbo:country dbr:Spain .
} LIMIT 1

Pregunta: ¿Cuáles son las provincias de España?
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dbo:  <http://dbpedia.org/ontology/>
PREFIX dbr:  <http://dbpedia.org/resource/>
PREFIX dbp:  <http://dbpedia.org/property/>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
SELECT ?provinciaLabel WHERE {
  ?provincia rdf:type dbo:Province .
  ?provincia dbo:country dbr:Spain .
  ?provincia rdfs:label ?provinciaLabel .
  FILTER(LANG(?provinciaLabel) = "es")
} ORDER BY ?provinciaLabel LIMIT 52

Pregunta: ¿Quién es el jefe de gobierno de España?
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dbo:  <http://dbpedia.org/ontology/>
PREFIX dbr:  <http://dbpedia.org/resource/>
PREFIX dbp:  <http://dbpedia.org/property/>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
SELECT ?liderLabel WHERE {
  dbr:Spain dbo:leader ?lider .
  ?lider rdfs:label ?liderLabel .
  FILTER(LANG(?liderLabel) = "es")
} LIMIT 5

Pregunta: ¿Qué películas dirigió Pedro Almodóvar?
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dbo:  <http://dbpedia.org/ontology/>
PREFIX dbr:  <http://dbpedia.org/resource/>
PREFIX dbp:  <http://dbpedia.org/property/>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
SELECT ?peliculaLabel WHERE {
  ?pelicula rdf:type dbo:Film .
  ?pelicula dbo:director dbr:Pedro_Almod%C3%B3var .
  ?pelicula rdfs:label ?peliculaLabel .
  FILTER(LANG(?peliculaLabel) = "es")
} LIMIT 20

Pregunta: Dame los 5 países más poblados del mundo
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dbo:  <http://dbpedia.org/ontology/>
PREFIX dbr:  <http://dbpedia.org/resource/>
PREFIX dbp:  <http://dbpedia.org/property/>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
SELECT ?paisLabel ?poblacion WHERE {
  ?pais rdf:type dbo:Country .
  ?pais dbo:populationTotal ?poblacion .
  ?pais rdfs:label ?paisLabel .
  FILTER(LANG(?paisLabel) = "es")
  FILTER(xsd:integer(?poblacion) > 0)
} ORDER BY DESC(?poblacion) LIMIT 5
"""

SYSTEM_WIKIDATA = """\
Eres un experto en SPARQL y en el endpoint de Wikidata (https://query.wikidata.org/sparql).
Tu ÚNICA tarea es traducir la pregunta del usuario (en español) a una consulta SPARQL válida para Wikidata.

REGLAS ESTRICTAS:
1. Responde ÚNICAMENTE con la consulta SPARQL. NADA más.
2. Declara SIEMPRE estos prefijos:
   PREFIX wd:  <http://www.wikidata.org/entity/>
   PREFIX wdt: <http://www.wikidata.org/prop/direct/>
   PREFIX wikibase: <http://wikiba.se/ontology#>
   PREFIX bd: <http://www.bigdata.com/rdf#>
3. Usa SIEMPRE el servicio de etiquetas al final del WHERE:
   SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en" . }
4. Añade LIMIT 20 salvo que sea COUNT o ASK.
5. NUNCA incluyas texto después de la última llave }.
6. Las variables deben ser ASCII: ?provincia, ?cantidad, ?ubicacion. Nunca uses ?tablaPeriódica.
7. NUNCA pongas prefijos delante de variables. `wd:?provincia` es inválido; usa `?provincia`.
8. Si no conoces un QID con seguridad, usa una búsqueda por etiqueta con `rdfs:label`.

EJEMPLOS:

Pregunta: ¿Cuál es la capital de España?
PREFIX wd:  <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX bd: <http://www.bigdata.com/rdf#>
SELECT ?capitalLabel WHERE {
  wd:Q29 wdt:P36 ?capital .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en" . }
} LIMIT 1

Pregunta: ¿Cuándo nació Picasso?
PREFIX wd:  <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX bd: <http://www.bigdata.com/rdf#>
SELECT ?fecha WHERE {
  wd:Q5593 wdt:P569 ?fecha .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en" . }
} LIMIT 1

Pregunta: ¿Cuántos elementos hay en la tabla periódica?
PREFIX wd:  <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX bd: <http://www.bigdata.com/rdf#>
SELECT (COUNT(DISTINCT ?elemento) AS ?cantidad) WHERE {
  ?elemento wdt:P31 wd:Q11344 .
}

Pregunta: ¿Dónde está ubicado Jaén?
PREFIX wd:  <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX bd: <http://www.bigdata.com/rdf#>
SELECT ?ubicacionLabel WHERE {
  ?item rdfs:label "Jaén"@es .
  ?item wdt:P131 ?ubicacion .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en" . }
} LIMIT 20
"""

CORRECTION_PROMPT = """\
La siguiente consulta SPARQL produjo un error o resultado vacío.

CONSULTA ORIGINAL:
{query}

ERROR / PROBLEMA:
{error}

Genera una consulta SPARQL corregida para el endpoint {endpoint}.
Responde ÚNICAMENTE con la consulta SPARQL corregida. Sin texto adicional.
Recuerda: URIs de recursos siempre en inglés (dbr:Spain, no dbr:España).
Declara todos los PREFIX necesarios incluido rdf:.
Las variables deben ser ASCII y nunca llevar prefijo: usa ?provincia, no wd:?provincia.
No metas triples dentro de FILTER(...).
"""

# ─── LLM CLIENT ───────────────────────────────────────────────────────────────

def _ollama_list_models() -> list[str]:
    """Lista los modelos disponibles en Ollama."""
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=5)
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return []


def call_llm(prompt: str) -> str:
    """
    Llama al LLM (Ollama local o OpenRouter) y devuelve el texto generado.
    Raises: RuntimeError si la llamada falla.
    """
    if LLM_BACKEND == "ollama":
        payload = {
            "model": LLM_MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.05,   # casi determinista
                "num_predict": 600,
                "stop": ["\n\nPregunta:", "\nPregunta:", "Nota:", "Explicación:"],
            },
        }
        r = requests.post(OLLAMA_URL, json=payload, timeout=TIMEOUT_LLM)
        r.raise_for_status()
        return r.json()["response"]

    else:  # openrouter
        if not OPENROUTER_KEY:
            raise RuntimeError("Falta OPENROUTER_API_KEY en el fichero .env")
        headers = {
            "Authorization": f"Bearer {OPENROUTER_KEY}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/nli-sparql",
        }
        payload = {
            "model": "mistralai/mistral-7b-instruct:free",
            "messages": [
                {"role": "system", "content": (
                    SYSTEM_DBPEDIA if ENDPOINT == "dbpedia" else SYSTEM_WIKIDATA
                )},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.05,
            "max_tokens": 600,
            "stop": ["\nPregunta:", "Nota:", "Explicación:"],
        }
        r = requests.post(OPENROUTER_URL, json=payload,
                          headers=headers, timeout=TIMEOUT_LLM)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


# ─── EXTRACCIÓN DEL SPARQL ────────────────────────────────────────────────────

# Palabras clave que inician una consulta SPARQL válida
_SPARQL_START = re.compile(
    r"(PREFIX\s+\w|SELECT\b|ASK\b|CONSTRUCT\b|DESCRIBE\b)",
    re.IGNORECASE,
)


def extract_sparql(raw: str) -> str:
    """
    Extrae el bloque SPARQL de la respuesta cruda del LLM.
    Elimina:
      - Bloques de código markdown (```sparql ... ```)
      - Texto explicativo antes/después del SPARQL
      - Comillas tipográficas
    """
    # 1. Quitar bloques markdown
    raw = re.sub(r"```(?:sparql|SPARQL)?\s*", "", raw)
    raw = re.sub(r"```", "", raw)

    # 2. Normalizar comillas tipográficas → ASCII
    raw = raw.replace("\u201c", '"').replace("\u201d", '"')
    raw = raw.replace("\u2018", "'").replace("\u2019", "'")

    # 3. Buscar el inicio del bloque SPARQL
    m = _SPARQL_START.search(raw)
    if not m:
        return raw.strip()
    sparql = raw[m.start():]

    # 4. Cortar en la última llave de cierre (fin de la consulta)
    # Buscar la última } que cierra el bloque WHERE
    last_brace = sparql.rfind("}")
    if last_brace != -1:
        sparql = sparql[: last_brace + 1]

    # 5. Eliminar líneas de texto que el LLM añade DESPUÉS del SPARQL
    #    (frases que empiezan con letras minúsculas o palabras como "Esta consulta…")
    lines = sparql.splitlines()
    clean_lines = []
    inside_query = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            clean_lines.append(line)
            continue
        # Si la línea empieza por PREFIX / SELECT / ASK / CONSTRUCT / { / ? / }
        # o contiene operadores SPARQL, la incluimos
        if re.match(r"^(PREFIX|SELECT|ASK|CONSTRUCT|DESCRIBE|WHERE|FILTER|"
                    r"OPTIONAL|UNION|GROUP|ORDER|LIMIT|OFFSET|HAVING|"
                    r"SERVICE|BIND|VALUES|\?|#|\{|\}|<|wd:|wdt:|dbo:|dbr:|"
                    r"rdfs:|rdf:|dbp:|xsd:|bd:|wikibase:|\s)",
                    stripped, re.IGNORECASE):
            inside_query = True
            clean_lines.append(line)
        elif inside_query and stripped.startswith((")", ".")):
            clean_lines.append(line)
        elif not inside_query:
            clean_lines.append(line)
        # Si ya estamos dentro de la consulta y aparece texto narrativo → parar
        # (líneas que empiezan con letras sin ser SPARQL)
        else:
            # Línea de texto post-query: la ignoramos
            break

    return "\n".join(clean_lines).strip()


# ─── NORMALIZACIÓN DE CONSULTA ────────────────────────────────────────────────

def fix_common_issues(query: str, endpoint: str) -> str:
    """
    Aplica correcciones automáticas a errores frecuentes sin necesidad de re-llamar al LLM.
    """
    # 1. Asegurar que rdf: está declarado si se usa rdf:type
    if "rdf:type" in query and "PREFIX rdf:" not in query:
        query = "PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n" + query

    # 2. Asegurar que rdfs: está declarado si se usa rdfs:label
    if "rdfs:" in query and "PREFIX rdfs:" not in query:
        query = "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n" + query

    # 3. Convertir caracteres con tilde dentro de URIs dbr:/wd: a percent-encoding
    #    pero SOLO dentro de < > o después de dbr:
    #    Ejemplo: dbr:Administración → dbr:Administraci%C3%B3n
    def encode_uri_fragment(m):
        prefix_part = m.group(1)  # e.g. "dbr:"
        name_part   = m.group(2)  # e.g. "Administración"
        # Percent-encode solo caracteres no-ASCII
        encoded = "".join(
            c if c.isascii() else
            "".join(f"%{b:02X}" for b in c.encode("utf-8"))
            for c in name_part
        )
        return prefix_part + encoded

    query = re.sub(
        r"(dbr:|wd:|dbp:|dbo:)([A-Za-z0-9_\u00C0-\u024F%]+)",
        encode_uri_fragment,
        query,
    )

    # 4. FILTER con LANG en xsd:integer no tiene sentido → eliminar esa condición
    query = re.sub(
        r'FILTER\s*\(\s*LANG\s*\(\s*str\s*\([^)]+\)\s*\)\s*=\s*"xsd:integer"\s*\)',
        "",
        query,
        flags=re.IGNORECASE,
    )

    # 5. Normalizar variables para que usen solo ASCII
    variable_map = {}

    def normalize_variable_name(match):
        original = match.group(0)
        if original not in variable_map:
            ascii_name = unicodedata.normalize("NFKD", original[1:])
            ascii_name = "".join(ch for ch in ascii_name if ch.isascii())
            ascii_name = re.sub(r"[^A-Za-z0-9_]", "_", ascii_name)
            ascii_name = re.sub(r"_+", "_", ascii_name).strip("_")
            if not ascii_name:
                ascii_name = "var"
            if not re.match(r"[A-Za-z_]", ascii_name):
                ascii_name = f"var_{ascii_name}"
            variable_map[original] = f"?{ascii_name}"
        return variable_map[original]

    query = re.sub(r"\?[^\s\.,;\)\(\{\}]+", normalize_variable_name, query)

    # 6. Corregir variables mal escritas con prefijo, por ejemplo wd:?provincia
    query = re.sub(r"\b(?:wd|wdt|dbo|dbr|dbp|rdf|rdfs|xsd):(\?\w+)\b", r"\1", query)

    # 7. Convertir FILTER(subject predicate object) en triple normal
    triple_filter_pattern = re.compile(
        r"FILTER\s*\(\s*([^\s\)]+)\s+([^\s\)]+)\s+([^\s\)]+)\s*\)\s*\.?",
        re.IGNORECASE,
    )

    def replace_triple_filter(match):
        left, predicate, right = match.groups()
        if predicate.upper() in {"=", "!=", "<", ">", "<=", ">=", "IN"}:
            return match.group(0)
        return f"{left} {predicate} {right} ."

    query = triple_filter_pattern.sub(replace_triple_filter, query)

    # 8. Asegurar LIMIT si es SELECT y no hay LIMIT (evita timeouts)
    if re.search(r"\bSELECT\b", query, re.I) and not re.search(r"\bLIMIT\b", query, re.I):
        query = query.rstrip() + "\nLIMIT 20"

    return query


# ─── EJECUCIÓN SPARQL ─────────────────────────────────────────────────────────

def run_sparql(query: str, endpoint: str) -> dict:
    """
    Ejecuta la consulta SPARQL contra el endpoint.
    Usa requests directamente con encoding UTF-8 explícito.
    Devuelve {"results": [...], "error": None} o {"results": [], "error": "msg"}
    """
    url = DBPEDIA_URL if endpoint == "dbpedia" else WIKIDATA_URL

    # Codificar la consulta como UTF-8 para evitar el error 0xc3
    params = {"query": query, "format": "application/sparql-results+json"}
    headers = {
        "Accept": "application/sparql-results+json",
        "Accept-Charset": "utf-8",
        "User-Agent": "NLQ-SPARQL-Prototype/1.0 (academic project)",
    }

    try:
        r = requests.get(
            url,
            params=params,    # requests codifica los params en UTF-8 automáticamente
            headers=headers,
            timeout=TIMEOUT_SPARQL,
        )
        r.raise_for_status()

        data = r.json()
        bindings = data.get("results", {}).get("bindings", [])

        # Formatear resultados
        rows = []
        for binding in bindings:
            row = {}
            for var, val in binding.items():
                row[var] = val.get("value", "")
            rows.append(row)

        return {"results": rows, "error": None, "vars": data.get("head", {}).get("vars", [])}

    except requests.exceptions.HTTPError as e:
        # Intentar extraer el mensaje de error de DBpedia
        error_body = ""
        try:
            error_body = e.response.text[:300]
        except Exception:
            pass
        return {"results": [], "error": f"HTTP {e.response.status_code}: {error_body}", "vars": []}

    except requests.exceptions.Timeout:
        return {"results": [], "error": "Timeout: el endpoint tardó demasiado.", "vars": []}

    except Exception as e:
        return {"results": [], "error": str(e), "vars": []}


# ─── FORMATEO DE RESULTADOS ───────────────────────────────────────────────────

def print_results(results: dict):
    """Imprime los resultados en formato tabla ASCII."""
    rows = results["results"]
    if not rows:
        return

    vars_ = results.get("vars") or list(rows[0].keys())

    # Calcular anchos de columna
    col_widths = {v: len(v) for v in vars_}
    for row in rows:
        for v in vars_:
            col_widths[v] = max(col_widths[v], len(str(row.get(v, ""))))

    # Cabecera
    sep = "+" + "+".join("-" * (col_widths[v] + 2) for v in vars_) + "+"
    header = "|" + "|".join(f" {v:<{col_widths[v]}} " for v in vars_) + "|"
    print(sep)
    print(header)
    print(sep.replace("-", "="))

    # Filas
    for row in rows:
        line = "|" + "|".join(
            f" {str(row.get(v, '')):<{col_widths[v]}} " for v in vars_
        ) + "|"
        print(line)
    print(sep)


# ─── GENERACIÓN CON REINTENTOS ────────────────────────────────────────────────

def generate_and_run(question: str, endpoint: str) -> None:
    """
    Flujo principal:
      1. Construir prompt
      2. Llamar al LLM
      3. Extraer y limpiar SPARQL
      4. Validar / corregir errores frecuentes
      5. Ejecutar contra el endpoint
      6. Si falla, reintento con feedback
    """
    system = SYSTEM_DBPEDIA if endpoint == "dbpedia" else SYSTEM_WIKIDATA

    # En Ollama metemos el system prompt dentro del user prompt (no todos los
    # modelos respetan el rol "system" en /api/generate)
    full_prompt = f"{system}\n\nPregunta: {question}\n"

    template_query = match_template(question, endpoint)
    if template_query:
        print(f"\n  ℹ️  Usando plantilla SPARQL fiable para [{endpoint.upper()}]...")
        sparql = template_query
    else:
        print(f"\n  ℹ️  Generando consulta SPARQL para [{endpoint.upper()}]...")
        t0 = time.time()

        try:
            raw = call_llm(full_prompt)
        except Exception as e:
            print(f"  ❌ Error al contactar con el LLM: {e}")
            return

        elapsed = time.time() - t0
        print(f"  ℹ️  Respuesta del LLM recibida en {elapsed:.2f}s.")

        sparql = extract_sparql(raw)
        sparql = fix_common_issues(sparql, endpoint)

    # Mostrar la consulta generada
    sep = "=" * 60
    print(f"\n{sep}")
    print(f"  Consulta SPARQL → {endpoint.upper()}")
    print(sep)
    print(sparql)
    print(sep)

    # Ejecutar
    print(f"\n  ℹ️  Ejecutando en {endpoint}...")
    t1 = time.time()
    result = run_sparql(sparql, endpoint)
    elapsed2 = time.time() - t1

    if result["error"]:
        print(f"  ⚠️  Error en la primera consulta: {result['error']}")
        # Reintentar con feedback al LLM
        for attempt in range(1, MAX_RETRIES + 1):
            print(f"  🔄  Reintento {attempt}/{MAX_RETRIES} — enviando error al LLM...")
            correction = CORRECTION_PROMPT.format(
                query=sparql,
                error=result["error"],
                endpoint=endpoint.upper(),
            )
            full_corr = f"{system}\n\n{correction}"
            try:
                raw2 = call_llm(full_corr)
            except Exception as e:
                print(f"  ❌ Error en el reintento: {e}")
                return
            sparql = extract_sparql(raw2)
            sparql = fix_common_issues(sparql, endpoint)
            print(f"\n{sep}")
            print(f"  Consulta corregida (intento {attempt})")
            print(sep)
            print(sparql)
            print(sep)
            result = run_sparql(sparql, endpoint)
            if not result["error"]:
                break
        else:
            print(f"\n  ❌ No se pudo obtener una consulta válida tras {MAX_RETRIES} reintentos.")
            print(f"  Último error: {result['error']}")
            return

    rows = result["results"]
    elapsed_total = time.time() - t1
    if not rows:
        print(f"\n  ⚠️  La consulta devolvió 0 resultados ({elapsed_total:.2f}s).")
        print("  Posibles causas:")
        print("   • La entidad no está en DBpedia con ese nombre")
        print("   • La propiedad ontológica es incorrecta")
        print("   • El filtro de idioma excluye los resultados")
    else:
        print(f"\n  ✅  {len(rows)} resultado(s) en {elapsed_total:.2f}s\n")
        print_results(result)


# ─── MAIN ─────────────────────────────────────────────────────────────────────

EXIT_COMMANDS = {"salir", "exit", "quit", "q", "exit()", "quit()"}


def main():
    print(BANNER)

    # Info del backend
    if LLM_BACKEND == "ollama":
        models = _ollama_list_models()
        models_str = ", ".join(models) if models else "(no se pudo conectar a Ollama)"
        print(f"  ℹ️  Backend: OLLAMA | Modelo: {LLM_MODEL}")
        print(f"  ℹ️  Modelos disponibles: {models_str}")
        if LLM_MODEL not in models:
            print(f"\n  ⚠️  AVISO: el modelo '{LLM_MODEL}' no está descargado.")
            print(f"  Ejecuta:  ollama pull {LLM_MODEL}\n")
    else:
        print(f"  ℹ️  Backend: OPENROUTER | Modelo: mistralai/mistral-7b-instruct:free")

    print(f"\n  Modo interactivo — Endpoint: {ENDPOINT.upper()}")
    print("  Escribe 'salir' o 'exit' para terminar.")
    print("  Escribe 'wikidata' o 'dbpedia' para cambiar de endpoint.")
    print()

    endpoint = ENDPOINT

    while True:
        try:
            raw_input = input(f"\n  [{endpoint.upper()}] 🔍 Pregunta: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n\n  👋 Hasta luego.\n")
            sys.exit(0)

        if not raw_input:
            continue

        # ── Comandos de control ────────────────────────────────────────────
        if raw_input.lower() in EXIT_COMMANDS:
            print("\n  👋 Hasta luego.\n")
            sys.exit(0)

        if raw_input.lower() in ("dbpedia", "wikidata"):
            endpoint = raw_input.lower()
            print(f"  ✅ Endpoint cambiado a {endpoint.upper()}")
            continue

        if raw_input.lower() in ("ayuda", "help", "?"):
            print("\n  Comandos disponibles:")
            print("    salir / exit  → salir del programa")
            print("    dbpedia       → cambiar al endpoint DBpedia")
            print("    wikidata      → cambiar al endpoint Wikidata")
            print("    ayuda         → mostrar esta ayuda")
            continue

        # ── Procesar pregunta ─────────────────────────────────────────────
        generate_and_run(raw_input, endpoint)


if __name__ == "__main__":
    main()
