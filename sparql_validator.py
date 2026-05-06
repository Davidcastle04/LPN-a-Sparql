"""
sparql_validator.py
Validación sintáctica de consultas SPARQL mediante rdflib.
También limpia la salida bruta del LLM antes de validar.
"""

import re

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

    # Variables en SELECT no definidas en WHERE (simplificado)
    select_vars = set(re.findall(r"SELECT\s+(.*?)WHERE", query, re.IGNORECASE | re.DOTALL))
    if not select_vars:
        pass  # No se puede comprobar fácilmente

    return warnings
