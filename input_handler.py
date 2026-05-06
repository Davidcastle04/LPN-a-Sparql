"""
input_handler.py
Recepción y normalización de la entrada del usuario.
"""

import unicodedata
import re
import sys

try:
    from langdetect import detect, LangDetectException
    LANGDETECT_AVAILABLE = True
except ImportError:
    LANGDETECT_AVAILABLE = False


CONTROL_CHAR_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


def normalize_text(text: str) -> str:
    """
    Normaliza la cadena de entrada:
      - Unicode NFC
      - Elimina caracteres de control
      - Strip de espacios
    """
    text = unicodedata.normalize("NFC", text)
    text = CONTROL_CHAR_RE.sub("", text)
    text = text.strip()
    return text


def detect_language(text: str) -> str:
    """Detecta el idioma del texto. Devuelve código ISO 639-1."""
    if not LANGDETECT_AVAILABLE:
        return "es"  # Asume español por defecto
    try:
        return detect(text)
    except LangDetectException:
        return "unknown"


def validate_input(text: str) -> tuple:
    """
    Valida que la entrada sea usable.
    Devuelve (valido: bool, mensaje: str)
    """
    if not text:
        return False, "La pregunta está vacía."
    if len(text) < 5:
        return False, "La pregunta es demasiado corta."
    if len(text) > 1000:
        return False, "La pregunta supera el límite de 1000 caracteres."
    return True, ""


def get_input_from_user(prompt_text: str = "🔍 Introduce tu pregunta: ") -> str:
    """Lee una línea de la entrada estándar."""
    try:
        raw = input(prompt_text)
    except (EOFError, KeyboardInterrupt):
        print("\n[!] Saliendo...")
        sys.exit(0)
    return normalize_text(raw)


def process_input(raw_text: str) -> dict:
    """
    Pipeline completo de procesamiento de entrada.
    Devuelve un diccionario con los metadatos de la entrada.
    """
    normalized = normalize_text(raw_text)
    valid, msg = validate_input(normalized)
    lang = detect_language(normalized) if valid else "unknown"

    return {
        "original": raw_text,
        "normalized": normalized,
        "language": lang,
        "valid": valid,
        "error": msg,
        "length": len(normalized),
    }
