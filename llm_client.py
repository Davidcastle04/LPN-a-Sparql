"""
llm_client.py
Cliente unificado para Ollama (local) y OpenRouter (remoto).
Configurado mediante variables de entorno (.env).
"""

import os
import requests
from dotenv import load_dotenv

load_dotenv()


class LLMClient:
    """
    Abstracción sobre dos backends de inferencia:
      - ollama   → modelo local vía API REST (http://localhost:11434)
      - openrouter → modelos en la nube vía API compatible con OpenAI
    """

    OLLAMA_URL = "http://localhost:11434/api/generate"
    OR_URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(self):
        self.backend = os.getenv("LLM_BACKEND", "ollama").lower()
        self.or_key = os.getenv("OPENROUTER_API_KEY", "")
        self.model = os.getenv(
            "LLM_MODEL",
            "mistral:7b-instruct" if self.backend == "ollama"
            else "mistralai/mistral-7b-instruct:free",
        )
        self.temperature = float(os.getenv("LLM_TEMPERATURE", "0.1"))
        self.max_tokens = int(os.getenv("LLM_MAX_TOKENS", "512"))

    # ── Método público ────────────────────────────────────────────────────────

    def generate(self, prompt: str) -> str:
        """
        Envía el prompt al backend configurado y devuelve el texto generado.
        Lanza RuntimeError si el backend no está disponible.
        """
        if self.backend == "ollama":
            return self._call_ollama(prompt)
        elif self.backend == "openrouter":
            return self._call_openrouter(prompt)
        else:
            raise ValueError(f"Backend desconocido: '{self.backend}'. Usa 'ollama' o 'openrouter'.")

    def is_available(self) -> bool:
        """Comprueba si el backend está accesible."""
        try:
            if self.backend == "ollama":
                r = requests.get("http://localhost:11434/api/tags", timeout=5)
                return r.status_code == 200
            elif self.backend == "openrouter":
                return bool(self.or_key)
        except requests.exceptions.ConnectionError:
            return False
        return False

    def list_ollama_models(self) -> list:
        """Lista los modelos disponibles en Ollama local."""
        try:
            r = requests.get("http://localhost:11434/api/tags", timeout=5)
            r.raise_for_status()
            return [m["name"] for m in r.json().get("models", [])]
        except Exception:
            return []

    # ── Backends privados ─────────────────────────────────────────────────────

    def _call_ollama(self, prompt: str) -> str:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
                "stop": ["Pregunta:", "==="],
            },
        }
        try:
            r = requests.post(self.OLLAMA_URL, json=payload, timeout=120)
            r.raise_for_status()
        except requests.exceptions.ConnectionError:
            raise RuntimeError(
                "❌ No se puede conectar con Ollama. "
                "¿Está Ollama en ejecución? Ejecuta: ollama serve"
            )
        except requests.exceptions.Timeout:
            raise RuntimeError("❌ Timeout al conectar con Ollama (>120 s).")

        return r.json().get("response", "").strip()

    def _call_openrouter(self, prompt: str) -> str:
        if not self.or_key:
            raise RuntimeError(
                "❌ OPENROUTER_API_KEY no configurada. "
                "Añádela al archivo .env"
            )
        headers = {
            "Authorization": f"Bearer {self.or_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/nlq-sparql",
            "X-Title": "NLQ-SPARQL Academic",
        }
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        try:
            r = requests.post(self.OR_URL, json=payload, headers=headers, timeout=60)
            r.raise_for_status()
        except requests.exceptions.Timeout:
            raise RuntimeError("❌ Timeout al conectar con OpenRouter (>60 s).")
        except requests.exceptions.HTTPError as e:
            raise RuntimeError(f"❌ Error HTTP OpenRouter: {e}")

        return r.json()["choices"][0]["message"]["content"].strip()
