"""
prompt_builder.py
Construcción del prompt estructurado para el LLM.
Soporta DBpedia y Wikidata con ejemplos few-shot.
"""

# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM PROMPTS
# ─────────────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT_DBPEDIA = """Eres un experto en SPARQL y en el endpoint público de DBpedia.
Tu ÚNICA tarea es traducir preguntas en español a consultas SPARQL válidas
para https://dbpedia.org/sparql

REGLAS OBLIGATORIAS:
1. Responde SOLO con la consulta SPARQL. Sin explicaciones, sin markdown, sin bloques de código.
2. Prefijos obligatorios que DEBES incluir siempre:
   PREFIX dbo: <http://dbpedia.org/ontology/>
   PREFIX dbr: <http://dbpedia.org/resource/>
   PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
   PREFIX dbp: <http://dbpedia.org/property/>
3. Incluye siempre LIMIT 20 al final (o LIMIT 1 para preguntas de un solo dato).
4. Usa FILTER(LANG(?label) = "es") para etiquetas en español.
5. Traduce los nombres propios en español a inglés para construir las URIs de DBpedia.
   Ejemplo: "Alemania" → dbr:Germany, "España" → dbr:Spain.
6. Termina cada triple de la cláusula WHERE con un punto (.).
7. Usa (COUNT(?x) AS ?total) con paréntesis en SELECT al agregar.
"""

SYSTEM_PROMPT_WIKIDATA = """Eres un experto en SPARQL y en el endpoint público de Wikidata.
Tu ÚNICA tarea es traducir preguntas en español a consultas SPARQL válidas
para https://query.wikidata.org/sparql

REGLAS OBLIGATORIAS:
1. Responde SOLO con la consulta SPARQL. Sin explicaciones, sin markdown, sin bloques de código.
2. Prefijos obligatorios:
   PREFIX wd: <http://www.wikidata.org/entity/>
   PREFIX wdt: <http://www.wikidata.org/prop/direct/>
   PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
   PREFIX wikibase: <http://wikiba.se/ontology#>
   PREFIX bd: <http://www.bigdata.com/rdf#>
3. Incluye siempre LIMIT 20.
4. Para obtener etiquetas usa el servicio:
   SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en". }
5. Usa propiedades directas (wdt:Pxxx) cuando sea posible.
6. Los identificadores de entidades son QIDs (ej: wd:Q76 para Barack Obama).
   Usa los QIDs correctos que conoces del entrenamiento.
"""

# ─────────────────────────────────────────────────────────────────────────────
# EJEMPLOS FEW-SHOT
# ─────────────────────────────────────────────────────────────────────────────

FEW_SHOT_DBPEDIA = [
    {
        "question": "¿Cuál es la capital de Francia?",
        "sparql": """PREFIX dbo: <http://dbpedia.org/ontology/>
PREFIX dbr: <http://dbpedia.org/resource/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?capital WHERE {
  dbr:France dbo:capital ?cap .
  ?cap rdfs:label ?capital .
  FILTER(LANG(?capital) = "es")
} LIMIT 1""",
    },
    {
        "question": "¿En qué año nació Albert Einstein?",
        "sparql": """PREFIX dbo: <http://dbpedia.org/ontology/>
PREFIX dbr: <http://dbpedia.org/resource/>
SELECT ?nacimiento WHERE {
  dbr:Albert_Einstein dbo:birthDate ?nacimiento .
} LIMIT 1""",
    },
    {
        "question": "¿Qué novelas escribió Gabriel García Márquez?",
        "sparql": """PREFIX dbo: <http://dbpedia.org/ontology/>
PREFIX dbr: <http://dbpedia.org/resource/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?obra ?titulo WHERE {
  ?obra a dbo:Book ;
        dbo:author dbr:Gabriel_García_Márquez ;
        rdfs:label ?titulo .
  FILTER(LANG(?titulo) = "es")
} LIMIT 20""",
    },
    {
        "question": "¿Cuáles son las ciudades más pobladas de España?",
        "sparql": """PREFIX dbo: <http://dbpedia.org/ontology/>
PREFIX dbr: <http://dbpedia.org/resource/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?ciudad ?nombre ?poblacion WHERE {
  ?ciudad a dbo:City ;
          dbo:country dbr:Spain ;
          dbo:populationTotal ?poblacion ;
          rdfs:label ?nombre .
  FILTER(LANG(?nombre) = "es")
} ORDER BY DESC(?poblacion) LIMIT 10""",
    },
]

FEW_SHOT_WIKIDATA = [
    {
        "question": "¿Cuál es la capital de Alemania?",
        "sparql": """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX bd: <http://www.bigdata.com/rdf#>
SELECT ?capitalLabel WHERE {
  wd:Q183 wdt:P36 ?capital .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en". }
} LIMIT 1""",
    },
    {
        "question": "¿Quién inventó el teléfono?",
        "sparql": """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX bd: <http://www.bigdata.com/rdf#>
SELECT ?inventorLabel WHERE {
  wd:Q11035 wdt:P61 ?inventor .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en". }
} LIMIT 5""",
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# CONSTRUCTOR DE PROMPT
# ─────────────────────────────────────────────────────────────────────────────

def build_prompt(question: str, endpoint: str = "dbpedia") -> str:
    """
    Construye el prompt completo para el LLM.

    Args:
        question: Pregunta en lenguaje natural (español).
        endpoint: "dbpedia" o "wikidata".

    Returns:
        Prompt listo para enviar al LLM.
    """
    endpoint = endpoint.lower().strip()

    if endpoint == "wikidata":
        system = SYSTEM_PROMPT_WIKIDATA
        examples = FEW_SHOT_WIKIDATA
    else:
        system = SYSTEM_PROMPT_DBPEDIA
        examples = FEW_SHOT_DBPEDIA

    # Sección de ejemplos few-shot
    examples_block = "\n".join(
        f"Pregunta: {ex['question']}\nSPARQL:\n{ex['sparql']}\n"
        for ex in examples
    )

    prompt = f"""{system}

=== EJEMPLOS ===
{examples_block}
=== FIN DE EJEMPLOS ===

Ahora traduce la siguiente pregunta. Recuerda: responde ÚNICAMENTE con la consulta SPARQL.

Pregunta: {question}
SPARQL:
"""
    return prompt


def build_correction_prompt(
    original_question: str,
    bad_query: str,
    error_message: str,
    endpoint: str = "dbpedia",
) -> str:
    """
    Prompt para pedir al LLM que corrija una consulta con errores.
    """
    return f"""La siguiente consulta SPARQL generada para el endpoint de {endpoint} contiene errores.

Pregunta original: {original_question}

Consulta con error:
{bad_query}

Error detectado:
{error_message}

Por favor, genera una nueva consulta SPARQL corregida para el endpoint de {endpoint}.
Responde ÚNICAMENTE con la consulta SPARQL corregida, sin explicaciones.

SPARQL corregido:
"""
