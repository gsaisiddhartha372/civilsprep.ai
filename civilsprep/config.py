"""Settings and on-disk locations. Everything lives in one local folder."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_NAME = "CivilsPrep.ai"

DEFAULTS = {
    # Ollama must run on this computer; non-local URLs are refused.
    "ollama_url": "http://127.0.0.1:11434",
    "chat_model": "llama3.2:3b",
    "embed_model": "nomic-embed-text",
    "study_folder": "",
    # Where answers are written. "ollama" = offline on this PC (default).
    "provider": "ollama",
    # For LM Studio / llama.cpp server / Jan / vLLM, or a remote compatible API.
    "custom_base_url": "http://127.0.0.1:1234/v1",
    # Where document search vectors are made. Keeping this local means your
    # whole library is indexed offline even if you use an online chat model.
    "embed_provider": "ollama",
    # Must be ticked before any online provider can be used.
    "cloud_consent": False,
    # Read scanned PDF pages and images with offline OCR.
    "ocr": True,
    # Use Tesseract (if installed) with Hindi + English for OCR.
    "ocr_hindi": False,
    # Cross-encoder that re-orders search results (used once downloaded). "" = off.
    "reranker": "minilm",
    # Ask the chat model for extra phrasings of vague questions (one extra model call).
    "multi_query": False,
    # CPU mode is the safe default: it works on every laptop.
    "cpu_only": True,
    "top_k": 6,
    "num_ctx": 4096,
    "temperature": 0.2,
}

# Curated Ollama models (any other Ollama model name also works).
RECOMMENDED_MODELS = [
    {"name": "llama3.2:1b", "ram": "4 GB", "note": "Tiny and very fast. Basic answers only."},
    {"name": "gemma3:1b", "ram": "4 GB", "note": "Tiny Google model for old laptops."},
    {"name": "llama3.2:3b", "ram": "8 GB", "note": "Recommended for most laptops. Fast on CPU."},
    {"name": "gemma3:4b", "ram": "8 GB", "note": "Good all-rounder, slightly slower."},
    {"name": "phi4-mini", "ram": "8 GB", "note": "Microsoft, good at reasoning for its size."},
    {"name": "qwen2.5:3b", "ram": "8 GB", "note": "Good at structured output (MCQs)."},
    {"name": "mistral:7b", "ram": "16 GB", "note": "Reliable general model."},
    {"name": "llama3.1:8b", "ram": "16 GB", "note": "Better answers, slower on CPU."},
    {"name": "qwen2.5:7b", "ram": "16 GB", "note": "Strong at MCQs and JSON."},
    {"name": "deepseek-r1:8b", "ram": "16 GB", "note": "Thinks step by step. Slow but careful."},
    {"name": "gpt-oss:20b", "ram": "16 GB+", "note": "OpenAI open model. Needs a strong PC."},
    {"name": "gemma3:12b", "ram": "16 GB+", "note": "High quality, needs a strong PC."},
    {"name": "qwen2.5:14b", "ram": "32 GB", "note": "Excellent quality on desktops."},
    {"name": "phi4", "ram": "32 GB", "note": "Microsoft 14B, strong reasoning."},
]

EMBED_MODELS = [
    {"name": "nomic-embed-text", "ram": "small", "note": "Default. Fast, English."},
    {"name": "bge-m3", "ram": "small", "note": "Multilingual: best for Hindi and mixed notes."},
    {"name": "mxbai-embed-large", "ram": "small", "note": "Higher quality English search."},
]


def data_dir() -> Path:
    """Per-user data folder (Windows, macOS and Linux)."""
    override = os.environ.get("CIVILSPREP_HOME")
    if override:
        base = Path(override)
    elif sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        base = Path(os.environ["LOCALAPPDATA"]) / APP_NAME
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


class Settings:
    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "settings.json")
        self.values = dict(DEFAULTS)
        if self.path.exists():
            try:
                stored = json.loads(self.path.read_text(encoding="utf-8"))
                self.values.update({k: v for k, v in stored.items() if k in DEFAULTS})
            except (OSError, ValueError):
                pass  # a broken settings file falls back to defaults
        from .llm import OllamaError, ensure_local
        try:
            ensure_local(self.values["ollama_url"])
        except OllamaError:
            self.values["ollama_url"] = DEFAULTS["ollama_url"]

    def __getitem__(self, key):
        return self.values[key]

    def update(self, changes: dict) -> dict:
        for key, value in changes.items():
            if key not in DEFAULTS:
                continue
            expected = type(DEFAULTS[key])
            if expected is float and isinstance(value, int):
                value = float(value)
            if not isinstance(value, expected):
                raise ValueError(f"Setting {key} must be {expected.__name__}")
            if key in ("provider", "embed_provider"):
                from .llm import PROVIDERS
                if value not in PROVIDERS:
                    raise ValueError(f"Unknown provider {value}")
            if key == "reranker" and value not in ("", "minilm", "multilingual"):
                raise ValueError("Unknown reranker")
            if key == "custom_base_url" and not value.startswith(("http://", "https://")):
                raise ValueError("The server address must start with http:// or https://")
            if key == "ollama_url":
                from .llm import ensure_local
                ensure_local(value)  # refuse non-local addresses before saving
            self.values[key] = value
        self.save()
        return dict(self.values)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.values, indent=2), encoding="utf-8")
