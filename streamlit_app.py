"""
streamlit_app.py
Interfaz web con Streamlit para demostraciones académicas.

Ejecutar con:
    streamlit run streamlit_app.py
"""

import os
import time
import streamlit as st
from dotenv import load_dotenv
from query_templates import match_template

load_dotenv()

# Módulos del proyecto
from input_handler import process_input
from prompt_builder import build_prompt, build_correction_prompt
from llm_client import LLMClient
from sparql_validator import (
    clean_llm_output,
    sanitize_sparql_query,
    validate_sparql,
    quick_sanity_checks,
)
from endpoint_client import execute_query
from result_formatter import results_to_csv

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURACIÓN DE PÁGINA
# ─────────────────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="NLQ → SPARQL",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# CSS personalizado
st.markdown("""
<style>
    .main-title {
        font-size: 2.4rem;
        font-weight: 800;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.2rem;
    }
    .subtitle {
        color: #666;
        font-size: 0.95rem;
        margin-bottom: 2rem;
    }
    .metric-box {
        background: #f8f9fa;
        border-radius: 10px;
        padding: 1rem;
        border-left: 4px solid #667eea;
    }
    .sparql-block {
        background: #1e1e1e;
        border-radius: 8px;
        padding: 1rem;
        font-family: 'Fira Code', monospace;
        font-size: 0.85rem;
        color: #d4d4d4;
    }
    .success-badge {
        background: #28a745;
        color: white;
        padding: 0.2rem 0.6rem;
        border-radius: 20px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    .error-badge {
        background: #dc3545;
        color: white;
        padding: 0.2rem 0.6rem;
        border-radius: 20px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    div[data-testid="stDataFrame"] {
        border-radius: 8px;
        overflow: hidden;
    }
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR — Configuración
# ─────────────────────────────────────────────────────────────────────────────

with st.sidebar:
    st.image("https://upload.wikimedia.org/wikipedia/commons/thumb/f/f3/SPARQL_logo.svg/200px-SPARQL_logo.svg.png", width=80)
    st.markdown("## ⚙️ Configuración")

    endpoint = st.selectbox(
        "🗄️ Endpoint SPARQL",
        ["dbpedia", "wikidata"],
        format_func=lambda x: "DBpedia" if x == "dbpedia" else "Wikidata",
        help="DBpedia tiene URIs más legibles. Wikidata tiene mayor cobertura.",
    )

    backend_env = os.getenv("LLM_BACKEND", "ollama")
    backend = st.selectbox(
        "🤖 Backend LLM",
        ["ollama", "openrouter"],
        index=0 if backend_env == "ollama" else 1,
    )
    os.environ["LLM_BACKEND"] = backend

    if backend == "ollama":
        model = st.text_input("Modelo Ollama", value=os.getenv("LLM_MODEL", "mistral:7b-instruct"))
        os.environ["LLM_MODEL"] = model
        st.info("💡 Asegúrate de tener Ollama ejecutándose: `ollama serve`")
    else:
        api_key = st.text_input("🔑 OpenRouter API Key", type="password",
                                 value=os.getenv("OPENROUTER_API_KEY", ""))
        if api_key:
            os.environ["OPENROUTER_API_KEY"] = api_key
        model = st.text_input("Modelo OpenRouter",
                               value=os.getenv("LLM_MODEL", "mistralai/mistral-7b-instruct:free"))
        os.environ["LLM_MODEL"] = model

    st.markdown("---")
    st.markdown("### 📊 Métricas de sesión")
    if "total_queries" not in st.session_state:
        st.session_state.total_queries = 0
        st.session_state.successful_queries = 0

    col1, col2 = st.columns(2)
    col1.metric("Consultas", st.session_state.total_queries)
    col2.metric("Éxito", st.session_state.successful_queries)

    st.markdown("---")
    st.markdown("**Web Semántica Social 2025/26**")
    st.markdown("Alba Collado · David Castillo")
    st.caption("Universidad de Jaén")


# ─────────────────────────────────────────────────────────────────────────────
# CUERPO PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

st.markdown('<div class="main-title">🔍 NLQ → SPARQL</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="subtitle">Interfaz en Lenguaje Natural para SPARQL mediante LLMs · '
    f'Endpoint activo: <strong>{"DBpedia" if endpoint == "dbpedia" else "Wikidata"}</strong></div>',
    unsafe_allow_html=True
)

# ── Ejemplos rápidos ──────────────────────────────────────────────────────────
with st.expander("💡 Ejemplos de preguntas", expanded=False):
    examples = {
        "dbpedia": [
            "¿Cuál es la capital de Japón?",
            "¿En qué año nació Albert Einstein?",
            "¿Qué novelas escribió Gabriel García Márquez?",
            "¿Cuáles son las ciudades más pobladas de España?",
            "¿Quiénes son los presidentes de Francia nacidos antes de 1940?",
        ],
        "wikidata": [
            "¿Cuál es la capital de Alemania?",
            "¿Quién inventó el teléfono?",
            "¿En qué año se fundó la ONU?",
            "¿Cuál es la montaña más alta del mundo?",
        ],
    }

    example_cols = st.columns(3)
    for i, ex in enumerate(examples.get(endpoint, examples["dbpedia"])):
        if example_cols[i % 3].button(f"📌 {ex}", key=f"ex_{i}", use_container_width=True):
            st.session_state["prefill"] = ex

# ── Input ─────────────────────────────────────────────────────────────────────
prefill = st.session_state.pop("prefill", "")
question = st.text_input(
    "✏️ Escribe tu pregunta en español",
    value=prefill,
    placeholder="¿Cuál es la capital de Japón?",
    key="question_input",
)

col_run, col_clear = st.columns([1, 5])
run_btn = col_run.button("🚀 Ejecutar", type="primary", use_container_width=True)
if col_clear.button("🗑️ Limpiar historial", use_container_width=False):
    st.session_state["history"] = []
    st.session_state.total_queries = 0
    st.session_state.successful_queries = 0
    st.rerun()

# ── Ejecución ─────────────────────────────────────────────────────────────────
if run_btn and question.strip():
    input_data = process_input(question)

    if not input_data["valid"]:
        st.error(f"❌ {input_data['error']}")
    else:
        client = LLMClient()
        template_query = match_template(input_data["normalized"], endpoint)

        if template_query:
            gen_time = 0.0
            query = template_query
            st.info("Se ha usado una plantilla SPARQL fiable para esta pregunta.")
        else:
            with st.spinner("🤖 El LLM está generando la consulta SPARQL..."):
                t0 = time.perf_counter()
                prompt = build_prompt(input_data["normalized"], endpoint)
                try:
                    raw = client.generate(prompt)
                    gen_time = round(time.perf_counter() - t0, 2)
                    query = clean_llm_output(raw)
                    query = sanitize_sparql_query(query)
                except RuntimeError as e:
                    st.error(str(e))
                    st.stop()

        # Validación
        is_valid, err_msg = validate_sparql(query)

        if not is_valid:
            st.warning(f"⚠️ Consulta con errores: {err_msg}. Intentando corrección automática...")
            with st.spinner("🔧 Corrigiendo..."):
                corr_prompt = build_correction_prompt(question, query, err_msg, endpoint)
                try:
                    corrected = client.generate(corr_prompt)
                    query = clean_llm_output(corrected)
                    query = sanitize_sparql_query(query)
                    is_valid, err_msg = validate_sparql(query)
                except RuntimeError as e:
                    st.error(str(e))
                    st.stop()

        warnings = quick_sanity_checks(query)

        # Mostrar consulta generada
        st.markdown("### 📋 Consulta SPARQL generada")
        m1, m2, m3 = st.columns(3)
        m1.metric("⏱️ Generación", f"{gen_time}s")
        m2.metric("✅ Válida", "Sí" if is_valid else "No")
        m3.metric("🎯 Endpoint", endpoint.upper())

        if warnings:
            for w in warnings:
                st.warning(f"⚠️ {w}")

        st.code(query, language="sparql")

        # Ejecución
        if is_valid:
            with st.spinner(f"⚡ Ejecutando en {endpoint.upper()}..."):
                result = execute_query(query, endpoint)

            st.markdown("### 📊 Resultados")

            st.session_state.total_queries += 1
            if result["success"] and result["results"]:
                st.session_state.successful_queries += 1

            if not result["success"]:
                st.error(f"❌ Error en ejecución: {result['error']}")
            elif not result["results"]:
                st.warning("⚠️ La consulta devolvió 0 resultados.")
                st.info("💡 Prueba a reformular la pregunta o comprueba que la entidad existe en el endpoint.")
            else:
                n = len(result["results"])
                st.success(f"✅ {n} resultado(s) obtenidos en {result['elapsed']}s")
                st.dataframe(result["results"], use_container_width=True)

                # Exportar CSV
                csv_data = results_to_csv(result)
                st.download_button(
                    "⬇️ Descargar CSV",
                    data=csv_data,
                    file_name=f"sparql_{endpoint}_{int(time.time())}.csv",
                    mime="text/csv",
                )

            # Historial
            if "history" not in st.session_state:
                st.session_state["history"] = []
            st.session_state["history"].append({
                "question": question,
                "query": query,
                "endpoint": endpoint,
                "success": result["success"] and bool(result.get("results")),
                "n_results": len(result.get("results", [])),
            })

# ── Historial ─────────────────────────────────────────────────────────────────
if st.session_state.get("history"):
    st.markdown("---")
    st.markdown("### 🕓 Historial de consultas")
    for i, entry in enumerate(reversed(st.session_state["history"][-10:]), 1):
        badge = "✅" if entry["success"] else "❌"
        with st.expander(f"{badge} [{entry['endpoint'].upper()}] {entry['question']}"):
            st.code(entry["query"], language="sparql")
            st.caption(f"Resultados: {entry['n_results']}")
