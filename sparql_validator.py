"""
sparql_validator.py
Validación sintáctica de consultas SPARQL mediante rdflib.
También limpia la salida bruta del LLM antes de validar.
"""

import re
import unicodedata

try:
    from rdflib.plugins.sparql import prepareQuery
    RDFLIB_AVAILABLE = True
except ImportError:
    RDFLIB_AVAILABLE = False


# ─────────────────────────────────────────────────────────────────────────────
# LIMPIEZA DE SALIDA DEL LLM
# ─────────────────────────────────────────────────────────────────────────────

_MARKDOWN_FENCE_RE = re.compile(r"```(?:sparql|sql|turtle)?\s*", re.IGNORECASE)
_TRAILING_FENCE_RE = re.compile(r"```\s*$", re.MULTILINE)


def clean_llm_output(raw: str) -> str:
    """
    Extrae la consulta SPARQL limpia de la respuesta cruda del LLM.
    Elimina bloques markdown, texto previo y texto posterior.
    """
    # Eliminar bloques markdown
    text = _MARKDOWN_FENCE_RE.sub("", raw)
    text = _TRAILING_FENCE_RE.sub("", text)

    # Buscar desde el primer PREFIX o SELECT
    match = re.search(
        r"(PREFIX\s+\w+:|SELECT\s|ASK\s*\{|CONSTRUCT\s|DESCRIBE\s)",
        text,
        re.IGNORECASE,
    )
    if match:
        text = text[match.start():]

    # Cortar tras la consulta (primer bloque vacío largo o texto explicativo)
    lines = text.splitlines()
    cleaned_lines = []
    blank_streak = 0
    for line in lines:
        if line.strip() == "":
            blank_streak += 1
            if blank_streak > 2:
                break
        else:
            blank_streak = 0
        cleaned_lines.append(line)

    return "\n".join(cleaned_lines).strip()


def sanitize_sparql_query(query: str) -> str:
    """
    Aplica correcciones mecánicas a errores comunes del LLM:
      - variables con acentos o caracteres no ASCII
      - variables escritas como wd:?x o dbr:?x
      - triples envueltos erróneamente en FILTER(...)
    """
    query = _normalize_variable_names(query)
    query = _strip_prefixed_variables(query)
    query = _rewrite_triple_filter_as_triple(query)
    return query.strip()


def _normalize_variable_names(query: str) -> str:
    variable_map = {}

    def replace(match):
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

    return re.sub(r"\?[^\s\.,;\)\(\{\}]+", replace, query)


def _strip_prefixed_variables(query: str) -> str:
    return re.sub(r"\b(?:wd|wdt|dbo|dbr|dbp|rdf|rdfs|xsd):(\?\w+)\b", r"\1", query)


def _rewrite_triple_filter_as_triple(query: str) -> str:
    pattern = re.compile(
        r"FILTER\s*\(\s*([^\s\)]+)\s+([^\s\)]+)\s+([^\s\)]+)\s*\)\s*\.?",
        re.IGNORECASE,
    )

    def replace(match):
        left, predicate, right = match.groups()
        if predicate.upper() in {"=", "!=", "<", ">", "<=", ">=", "IN"}:
            return match.group(0)
        return f"{left} {predicate} {right} ."

    return pattern.sub(replace, query)


# ─────────────────────────────────────────────────────────────────────────────
# VALIDACIÓN
# ─────────────────────────────────────────────────────────────────────────────

def validate_sparql(query: str) -> tuple:
    """
    Valida la sintaxis de una consulta SPARQL.

    Returns:
        (is_valid: bool, error_message: str)
    """
    if not query.strip():
        return False, "La consulta está vacía."

    if not RDFLIB_AVAILABLE:
        # Validación básica sin rdflib
        upper = query.upper()
        if not any(kw in upper for kw in ("SELECT", "ASK", "CONSTRUCT", "DESCRIBE")):
            return False, "No se encontró cláusula SELECT/ASK/CONSTRUCT/DESCRIBE."
        if "WHERE" not in upper and "ASK" not in upper:
            return False, "Falta la cláusula WHERE."
        return True, ""

    try:
        prepareQuery(query)
        return True, ""
    except Exception as exc:
        return False, str(exc)


def quick_sanity_checks(query: str) -> list:
    """
    Comprobaciones heurísticas adicionales que rdflib no siempre captura.
    Devuelve una lista de advertencias (puede estar vacía).
    """
    warnings = []
    upper = query.upper()

    # COUNT sin paréntesis
    if re.search(r"SELECT\s+\?\w+\s+COUNT\s*\(", query, re.IGNORECASE):
        warnings.append(
            "Posible error: COUNT(...) AS ?var debe ir entre paréntesis: (COUNT(...) AS ?var)"
        )

    # GROUP BY sin agregación en SELECT
    if "GROUP BY" in upper and not re.search(
        r"(COUNT|SUM|AVG|MIN|MAX)\s*\(", query, re.IGNORECASE
    ):
        warnings.append("GROUP BY sin función de agregación en SELECT.")

    if re.search(r"\b(?:wd|wdt|dbo|dbr|dbp):\?\w+\b", query):
        warnings.append("Hay variables mal escritas con prefijo, por ejemplo `wd:?x`.")

    if re.search(r"FILTER\s*\(\s*[^\s\)]+\s+(?:wdt:|dbo:|dbp:|rdf:|rdfs:)[^\s\)]+\s+[^\s\)]+\s*\)", query, re.IGNORECASE):
        warnings.append("Se detectó un triple metido dentro de FILTER(...); debe ir como patrón normal.")

    # Variables en SELECT no definidas en WHERE (simplificado)
    select_vars = set(re.findall(r"SELECT\s+(.*?)WHERE", query, re.IGNORECASE | re.DOTALL))
    if not select_vars:
        pass  # No se puede comprobar fácilmente

    return warnings
