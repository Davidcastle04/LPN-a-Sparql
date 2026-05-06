"""
query_templates.py
Plantillas deterministas para preguntas frecuentes.
Evitan depender del LLM en consultas muy comunes y delicadas.
"""

import re
import unicodedata


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[¿?¡!.,;:()]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def match_template(question: str, endpoint: str) -> str | None:
    normalized = _normalize(question)
    endpoint = endpoint.lower().strip()

    if endpoint == "dbpedia":
        return _match_dbpedia(normalized)
    if endpoint == "wikidata":
        return _match_wikidata(normalized)
    return None


def _match_dbpedia(question: str) -> str | None:
    if _mentions_provinces_of_andalusia(question):
        return """PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dbo:  <http://dbpedia.org/ontology/>
PREFIX dbr:  <http://dbpedia.org/resource/>
SELECT ?provinciaLabel WHERE {
  ?provincia rdf:type dbo:Province .
  ?provincia dbo:country dbr:Spain .
  ?provincia dbo:isPartOf dbr:Andalusia .
  ?provincia rdfs:label ?provinciaLabel .
  FILTER(LANG(?provinciaLabel) = "es")
} ORDER BY ?provinciaLabel LIMIT 20"""

    if _mentions_capital_of_japan(question):
        return """PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dbo:  <http://dbpedia.org/ontology/>
PREFIX dbr:  <http://dbpedia.org/resource/>
SELECT ?capitalLabel WHERE {
  dbr:Japan dbo:capital ?capital .
  ?capital rdfs:label ?capitalLabel .
  FILTER(LANG(?capitalLabel) = "es")
} LIMIT 1"""

    if _mentions_provinces_of_spain(question):
        return """PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dbo:  <http://dbpedia.org/ontology/>
PREFIX dbr:  <http://dbpedia.org/resource/>
SELECT ?provinciaLabel WHERE {
  ?provincia rdf:type dbo:Province .
  ?provincia dbo:country dbr:Spain .
  ?provincia rdfs:label ?provinciaLabel .
  FILTER(LANG(?provinciaLabel) = "es")
} ORDER BY ?provinciaLabel LIMIT 20"""

    return None


def _match_wikidata(question: str) -> str | None:
    if _mentions_provinces_of_andalusia(question):
        return """PREFIX wd:  <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX bd: <http://www.bigdata.com/rdf#>
SELECT ?provinciaLabel WHERE {
  ?provincia wdt:P31 wd:Q95074 .
  ?provincia wdt:P131 wd:Q5783 .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en" . }
} ORDER BY ?provinciaLabel LIMIT 20"""

    if _mentions_periodic_table_count(question):
        return """PREFIX wd:  <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
SELECT (COUNT(DISTINCT ?elemento) AS ?cantidad) WHERE {
  ?elemento wdt:P31 wd:Q11344 .
}"""

    if _mentions_capital_of_germany(question):
        return """PREFIX wd:  <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX bd: <http://www.bigdata.com/rdf#>
SELECT ?capitalLabel WHERE {
  wd:Q183 wdt:P36 ?capital .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en" . }
} LIMIT 1"""

    return None


def _mentions_provinces_of_andalusia(question: str) -> bool:
    return (
        "andalucia" in question and
        any(word in question for word in ("provincia", "provincias"))
    )


def _mentions_provinces_of_spain(question: str) -> bool:
    return (
        "espana" in question and
        any(word in question for word in ("provincia", "provincias"))
    )


def _mentions_capital_of_japan(question: str) -> bool:
    return "capital" in question and "japon" in question


def _mentions_capital_of_germany(question: str) -> bool:
    return "capital" in question and "alemania" in question


def _mentions_periodic_table_count(question: str) -> bool:
    return (
        any(word in question for word in ("cuantos", "cuantas")) and
        "elementos" in question and
        "tabla periodica" in question
    )
