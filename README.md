# 🔍 NLQ → SPARQL
### Interfaz en Lenguaje Natural para SPARQL mediante LLMs

> **Asignatura:** Web Semántica Social · Curso 2025/26  
> **Autores:** Alba Collado Cano (`acc00255@red.ujaen.es`) · David Castillo Serrano (`dcs00037@red.ujaen.es`)  
> **Universidad de Jaén**

---

## 📋 Descripción

Sistema prototipo que transforma preguntas en **español** a consultas **SPARQL** válidas, ejecutándolas automáticamente contra los endpoints públicos de **DBpedia** y **Wikidata**. Utiliza LLMs locales (Ollama) o en la nube (OpenRouter) como motor de traducción.

```
Pregunta: "¿Cuál es la capital de Japón?"
    ↓  LLM (Mistral 7B)
SPARQL generado y validado
    ↓  HTTP → dbpedia.org/sparql
Resultado: "Tokio"
```

---

## 🏗️ Arquitectura del sistema

```
nlq_sparql/
│
├── app.py                  # Punto de entrada — CLI interactiva
├── streamlit_app.py        # Interfaz web (Streamlit)
│
├── input_handler.py        # Normalización Unicode, detección de idioma
├── prompt_builder.py       # Construcción del prompt (few-shot, system prompt)
├── llm_client.py           # Cliente LLM unificado (Ollama / OpenRouter)
├── sparql_validator.py     # Validación sintáctica (rdflib) + limpieza
├── endpoint_client.py      # Ejecución contra DBpedia / Wikidata
├── result_formatter.py     # Presentación tabular (rich / tabulate)
│
├── requirements.txt        # Dependencias Python
├── .env.example            # Plantilla de configuración
└── README.md               # Este fichero
```

**Pipeline de 5 etapas:**

```
[Entrada] → [Prompt Builder] → [LLM] → [Validación SPARQL] → [Endpoint] → [Resultados]
```

---

## ⚙️ Instalación

### Requisitos previos

- **Python 3.10 o superior**
- **pip** actualizado
- **Ollama** (para inferencia local) — ver instrucciones más abajo

### 1. Clonar / descargar el proyecto

```bash
# Si tienes git:
git clone https://github.com/tu-usuario/nlq-sparql.git
cd nlq-sparql

# O simplemente coloca todos los ficheros .py en una carpeta y entra en ella
```

### 2. Crear entorno virtual (recomendado)

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate

# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1

# Windows (CMD)
python -m venv .venv
.venv\Scripts\activate.bat
```

### 3. Instalar dependencias Python

```bash
pip install -r requirements.txt
```

### 4. Configurar variables de entorno

```bash
# Copia la plantilla
cp .env.example .env   # macOS / Linux
copy .env.example .env # Windows

# Edita .env con tu editor favorito
# El valor por defecto (Ollama + Mistral 7B) funciona sin tocar nada
```

---

## 🦙 Instalación de Ollama

Ollama es el motor de inferencia local. Descarga el modelo una vez y no necesitas internet para consultar.

### 🍎 macOS

**Opción A — Instalador gráfico (recomendado):**

1. Ve a [https://ollama.com/download](https://ollama.com/download)
2. Descarga `Ollama-darwin.dmg`
3. Arrastra `Ollama.app` a tu carpeta de Aplicaciones
4. Abre Ollama desde el Launchpad → aparecerá el icono 🦙 en la barra de menú
5. Ollama arranca automáticamente. ¡Listo!

**Opción B — Terminal (Homebrew):**

```bash
brew install ollama
```

**Verificar instalación:**

```bash
ollama --version
# Debería mostrar: ollama version 0.x.x
```

---

### 🪟 Windows

**Requisitos previos:**
- Windows 10 / 11 (64-bit)
- Para aceleración GPU: **tarjeta NVIDIA** con driver ≥ 452.39 y **CUDA 11.8+**

**Pasos:**

1. Ve a [https://ollama.com/download](https://ollama.com/download)
2. Descarga `OllamaSetup.exe`
3. Ejecuta el instalador (no requiere permisos de administrador)
4. Ollama se instala como servicio de Windows y arranca automáticamente

**Verificar instalación** (PowerShell o CMD):

```powershell
ollama --version
```

**Verificar que el servidor está activo:**

```powershell
# Abre http://localhost:11434 en el navegador
# Debe mostrar: "Ollama is running"

# O desde terminal:
curl http://localhost:11434
```

> ⚠️ **Usuarios Windows con GPU NVIDIA:**
> Si Ollama no detecta la GPU automáticamente, instala el driver actualizado desde
> [https://www.nvidia.com/drivers](https://www.nvidia.com/drivers) y asegúrate
> de tener el [CUDA Toolkit](https://developer.nvidia.com/cuda-downloads) instalado.

---

### 📥 Descargar los modelos LLM

Una vez instalado Ollama, descarga el modelo en una **terminal**:

```bash
# Modelo principal (recomendado — buena calidad / tamaño)
ollama pull mistral:7b-instruct      # ~4.1 GB

# Alternativas según tu hardware:
ollama pull phi3:mini                # ~2.3 GB  — ideal para equipos con poca RAM
ollama pull llama3:8b                # ~4.7 GB  — muy buena comprensión de español
ollama pull gemma2:2b                # ~1.6 GB  — ultraligero, menor calidad

# Ver modelos descargados:
ollama list
```

**Tabla orientativa de hardware:**

| Modelo | RAM mínima | VRAM recomendada | Velocidad aprox. (M4) | Velocidad aprox. (i5+RTX4050) |
|--------|-----------|-----------------|----------------------|-------------------------------|
| `phi3:mini` | 4 GB | — | ~60 tok/s | ~20 tok/s |
| `mistral:7b-instruct` | 8 GB | 6 GB | ~40 tok/s | ~15 tok/s |
| `llama3:8b` | 8 GB | 6 GB | ~35 tok/s | ~12 tok/s |
| `gemma2:9b` | 12 GB | 8 GB | ~20 tok/s | Solo CPU |

---

## 🚀 Ejecución

### Arrancar Ollama (si no está corriendo)

```bash
# macOS / Linux
ollama serve

# Windows: Ollama arranca solo como servicio.
# Si necesitas reiniciarlo: busca "Ollama" en la bandeja del sistema y haz clic en "Restart"
```

### CLI interactiva (modo principal)

```bash
# Con DBpedia (por defecto)
python app.py

# Con Wikidata
python app.py --endpoint wikidata

# Con OpenRouter en lugar de Ollama
python app.py --backend openrouter --endpoint dbpedia
```

**Comandos disponibles dentro de la CLI:**

| Comando | Acción |
|---------|--------|
| `salir` / `exit` | Terminar el programa |
| `cambiar` / `switch` | Cambiar entre DBpedia ↔ Wikidata |
| `modelos` | Listar modelos Ollama disponibles |

### Consulta directa (modo no interactivo)

```bash
# Pregunta directa en línea de comandos
python app.py --query "¿Cuál es la capital de Japón?" --endpoint dbpedia

# Con exportación a CSV
python app.py --query "¿Qué novelas escribió Cervantes?" --csv

# Usando OpenRouter
python app.py --backend openrouter --query "¿En qué año nació Einstein?"
```

### Interfaz web (Streamlit)

```bash
streamlit run streamlit_app.py
```

Abre automáticamente [http://localhost:8501](http://localhost:8501) en tu navegador.

---

## 🌐 Usar OpenRouter (alternativa sin instalar Ollama)

Si no quieres instalar Ollama, puedes usar la API gratuita de OpenRouter:

1. Regístrate en [https://openrouter.ai](https://openrouter.ai) (gratuito)
2. Genera una API key en tu perfil
3. Edita el archivo `.env`:

```env
LLM_BACKEND=openrouter
OPENROUTER_API_KEY=sk-or-v1-tu-clave-aqui
LLM_MODEL=mistralai/mistral-7b-instruct:free
```

4. Ejecuta normalmente: `python app.py`

> 📌 El tier gratuito de OpenRouter permite ~50.000 tokens/día y 10-20 req/min,
> suficiente para uso académico y pruebas.

---

## 🧪 Ejemplos de uso

### Preguntas de Nivel 1 — Simples

```
¿Cuál es la capital de Japón?
¿En qué año nació Albert Einstein?
¿Dónde nació Pablo Picasso?
```

### Preguntas de Nivel 2 — Con filtros

```
¿Qué novelas escribió Gabriel García Márquez?
¿Cuáles son las ciudades más pobladas de España?
¿Quiénes son los presidentes de Francia nacidos antes de 1940?
```

### Preguntas de Nivel 3 — Complejas

```
¿Cuál es el río más largo de Europa?
¿Qué países forman parte de la Unión Europea?
¿Cuál es el país europeo con más premios Nobel en física?
```

---

## 🔧 Resolución de problemas

### `❌ No se puede conectar con Ollama`

```bash
# Comprueba que el servicio está activo:
curl http://localhost:11434

# Reinicia el servicio:
ollama serve          # macOS/Linux
# Windows: bandeja del sistema → Ollama → Restart
```

### `❌ El modelo no existe`

```bash
# Verifica qué modelos tienes descargados:
ollama list

# Descarga el modelo configurado en .env:
ollama pull mistral:7b-instruct
```

### `⚠️ La consulta devuelve 0 resultados`

- Prueba a reformular la pregunta con más contexto
- Verifica que la entidad existe en el endpoint elegido
- DBpedia puede no tener etiquetas en español para todas las entidades; Wikidata suele tener mejor cobertura multilingüe

### `Timeout en macOS al ejecutar consultas`

```bash
# Aumenta el timeout en endpoint_client.py (línea del parámetro timeout)
# o simplifica la pregunta
```

---

## 📦 Dependencias

| Paquete | Versión | Uso |
|---------|---------|-----|
| `requests` | 2.31.0 | Llamadas HTTP al LLM y endpoints |
| `rdflib` | 7.0.0 | Validación sintáctica SPARQL |
| `SPARQLWrapper` | 2.0.0 | Ejecución de consultas SPARQL |
| `streamlit` | 1.35.0 | Interfaz web |
| `rich` | 13.7.1 | Salida de consola coloreada |
| `tabulate` | 0.9.0 | Tablas en consola (fallback) |
| `python-dotenv` | 1.0.1 | Variables de entorno |
| `jinja2` | 3.1.3 | Plantillas de prompt |
| `langdetect` | 1.0.9 | Detección de idioma |

---

## 📄 Licencia

Proyecto académico — Universidad de Jaén, Curso 2025/26.  
Libre uso con fines educativos.
