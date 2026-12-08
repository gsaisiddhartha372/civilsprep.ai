"""Model providers. Uses only the Python standard library.

Offline (default): Ollama, or any other local OpenAI-compatible server
(LM Studio, llama.cpp server, Jan, vLLM) on this computer.

Online (optional, off by default): OpenAI, Anthropic Claude, Google Gemini,
Groq, OpenRouter, or a remote OpenAI-compatible endpoint, using the user's
own API key. These send the question and the matching parts of the user's
documents to that company, so they require explicit consent in Settings.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Callable, Iterable
from urllib.parse import urlparse

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

PROVIDERS: dict[str, dict] = {
    "ollama": {
        "label": "Ollama (offline, on this PC)", "cloud": False, "embed": True, "needs_key": False,
        "base_url": "http://127.0.0.1:11434",
        "suggested": ["llama3.2:3b", "gemma3:4b", "llama3.1:8b", "qwen2.5:7b"],
        "embed_suggested": ["nomic-embed-text", "bge-m3", "mxbai-embed-large"],
    },
    "openai_compatible": {
        "label": "Other local server (LM Studio, llama.cpp, Jan, vLLM)", "cloud": False, "embed": True,
        "needs_key": False, "base_url": "http://127.0.0.1:1234/v1",
        "suggested": [], "embed_suggested": [],
    },
    "openai": {
        "label": "OpenAI (online)", "cloud": True, "embed": True, "needs_key": True,
        "base_url": "https://api.openai.com/v1", "key_url": "https://platform.openai.com/api-keys",
        "suggested": ["gpt-6-luna", "gpt-6.2-astra"],
        "embed_suggested": ["text-embedding-3-small", "text-embedding-3-large"],
    },
    "anthropic": {
        "label": "Anthropic Claude (online)", "cloud": True, "embed": False, "needs_key": True,
        "base_url": "https://api.anthropic.com/v1", "key_url": "https://platform.claude.com/settings/keys",
        "suggested": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"],
        "embed_suggested": [],
    },
    "gemini": {
        "label": "Google Gemini (online)", "cloud": True, "embed": True, "needs_key": True,
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "key_url": "https://aistudio.google.com/apikey",
        "suggested": ["gemini-3.8-flash", "gemini-3.5-flash-lite"],
        "embed_suggested": ["gemini-embedding-001"],
    },
    "groq": {
        "label": "Groq (online, very fast)", "cloud": True, "embed": False, "needs_key": True,
        "base_url": "https://api.groq.com/openai/v1", "key_url": "https://console.groq.com/keys",
        "suggested": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "llama-3.1-8b-instant"],
        "embed_suggested": [],
    },
    "openrouter": {
        "label": "OpenRouter (online, hundreds of models)", "cloud": True, "embed": False, "needs_key": True,
        "base_url": "https://openrouter.ai/api/v1", "key_url": "https://openrouter.ai/keys",
        "suggested": ["openrouter/auto"],
        "embed_suggested": [],
    },
}

KEY_PAGES = {p["key_url"] for p in PROVIDERS.values() if p.get("key_url")}


class OllamaError(RuntimeError):
    """Any problem talking to a model provider (name kept for compatibility)."""


ProviderError = OllamaError


def is_local(url: str) -> bool:
    return (urlparse(url).hostname or "") in LOCAL_HOSTS


def ensure_local(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "http" or (parsed.hostname or "") not in LOCAL_HOSTS:
        raise OllamaError(
            "For your privacy CivilsPrep.ai only talks to Ollama on this computer "
            "(http://127.0.0.1:11434). Remote addresses are not allowed."
        )
    return url.rstrip("/")


def endpoint_is_cloud(provider: str, base_url: str = "") -> bool:
    if provider == "openai_compatible":
        return not is_local(base_url)
    return PROVIDERS[provider]["cloud"]


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


def _strip_thinking(text: str) -> str:
    # Some "reasoning" models print their private thinking first; drop it.
    return _THINK.sub("", text or "").strip()


class _Http:
    """Small JSON-over-HTTP helper. Local endpoints bypass any system proxy."""

    def __init__(self, base_url: str, headers: dict | None = None, timeout: int = 600, secret: str = ""):
        self.base_url = base_url.rstrip("/")
        self.headers = {"Content-Type": "application/json", **(headers or {})}
        self.timeout = timeout
        self._secret = secret
        handlers = [urllib.request.ProxyHandler({})] if is_local(base_url) else []
        self._opener = urllib.request.build_opener(*handlers)

    def _scrub(self, text: str) -> str:
        return text.replace(self._secret, "***") if self._secret else text

    def open(self, path: str, payload: dict | None = None, timeout: int | None = None, method: str | None = None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(self.base_url + path, data=data, headers=self.headers,
                                     method=method or ("POST" if data is not None else "GET"))
        try:
            return self._opener.open(req, timeout=timeout or self.timeout)
        except urllib.error.HTTPError as exc:
            detail = self._scrub(exc.read().decode(errors="replace")[:400])
            if exc.code in (401, 403):
                raise OllamaError(f"The API key was rejected ({exc.code}). Check it in Settings.") from None
            raise OllamaError(f"Error {exc.code} from the model server: {detail}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            raise OllamaError(f"Cannot reach {urlparse(self.base_url).netloc}: {exc}") from None

    def json(self, path: str, payload: dict | None = None, timeout: int | None = None) -> dict:
        with self.open(path, payload, timeout) as resp:
            return json.loads(resp.read().decode())


# ---------------------------------------------------------------------------
class OllamaClient:
    provider = "ollama"

    def __init__(self, base_url: str = "http://127.0.0.1:11434", cpu_only: bool = True,
                 num_ctx: int = 4096, timeout: int = 600):
        self.base_url = ensure_local(base_url)
        self.cpu_only = cpu_only
        self.num_ctx = num_ctx
        self.http = _Http(self.base_url, timeout=timeout)

    def _options(self, **extra) -> dict:
        opts = {"num_ctx": self.num_ctx}
        if self.cpu_only:
            opts["num_gpu"] = 0  # run fully on CPU
        opts.update({k: v for k, v in extra.items() if v is not None})
        return opts

    def health(self) -> dict:
        try:
            version = self.http.json("/api/version", timeout=5).get("version", "?")
            return {"ok": True, "version": version, "models": self.list_models()}
        except OllamaError:
            return {"ok": False, "models": [],
                    "error": "Ollama is not running. Start the Ollama app."}

    def list_models(self) -> list[str]:
        return sorted(m["name"] for m in self.http.json("/api/tags", timeout=10).get("models", []))

    def chat(self, model: str, messages: list[dict], temperature: float = 0.2, json_mode: bool = False) -> str:
        payload = {"model": model, "messages": messages, "stream": False,
                   "options": self._options(temperature=temperature)}
        if json_mode:
            payload["format"] = "json"
        return _strip_thinking(self.http.json("/api/chat", payload).get("message", {}).get("content", ""))

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            return self.http.json("/api/embed", {"model": model, "input": texts, "options": self._options()})["embeddings"]
        except OllamaError as exc:
            if "404" not in str(exc) or "not found" in str(exc).lower():
                raise
        return [self.http.json("/api/embeddings", {"model": model, "prompt": t})["embedding"] for t in texts]

    def pull(self, model: str, progress: Callable[[str, float | None], None] | None = None) -> None:
        """Download a model once. This is the only Ollama step that needs internet."""
        with self.http.open("/api/pull", {"model": model, "stream": True}, timeout=3600) as resp:
            for line in _lines(resp):
                event = json.loads(line)
                if "error" in event:
                    raise OllamaError(event["error"])
                if progress:
                    total, done = event.get("total"), event.get("completed")
                    progress(event.get("status", ""), (done / total) if total and done is not None else None)


# ---------------------------------------------------------------------------
class OpenAICompatClient:
    """OpenAI, Gemini, Groq, OpenRouter, LM Studio, llama.cpp server, vLLM, Jan..."""

    def __init__(self, provider: str, base_url: str, api_key: str = "", timeout: int = 600):
        self.provider = provider
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        if provider == "openrouter":
            headers["X-Title"] = "CivilsPrep.ai"
        self.http = _Http(base_url, headers, timeout, secret=api_key)

    def list_models(self) -> list[str]:
        data = self.http.json("/models", timeout=20).get("data", [])
        return sorted(m.get("id", "") for m in data if m.get("id"))

    def health(self) -> dict:
        try:
            return {"ok": True, "models": self.list_models()}
        except OllamaError as exc:
            return {"ok": False, "models": [], "error": str(exc)}

    def chat(self, model: str, messages: list[dict], temperature: float = 0.2, json_mode: bool = False) -> str:
        payload: dict = {"model": model, "messages": messages}
        # Newer OpenAI reasoning models reject custom temperature; others accept it.
        if self.provider != "openai":
            payload["temperature"] = temperature
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            out = self.http.json("/chat/completions", payload)
        except OllamaError as exc:
            if not ("400" in str(exc) and ("response_format" in payload or "temperature" in payload)):
                raise
            payload.pop("response_format", None)  # some servers lack JSON mode
            payload.pop("temperature", None)
            out = self.http.json("/chat/completions", payload)
        choices = out.get("choices") or []
        if not choices:
            raise OllamaError(f"The model returned no answer: {str(out)[:200]}")
        return _strip_thinking(choices[0].get("message", {}).get("content") or "")

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        out = self.http.json("/embeddings", {"model": model, "input": texts})
        rows = sorted(out.get("data", []), key=lambda d: d.get("index", 0))
        return [r["embedding"] for r in rows]


# ---------------------------------------------------------------------------
class AnthropicClient:
    """Claude via the Messages API (raw HTTP so the installer stays small)."""

    provider = "anthropic"
    API_VERSION = "2026-10-21"
    # Models that accept server-side fallback when a request is declined.
    FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}

    def __init__(self, api_key: str, base_url: str = "https://api.anthropic.com/v1", timeout: int = 600):
        self.http = _Http(base_url, {"x-api-key": api_key, "anthropic-version": self.API_VERSION},
                          timeout, secret=api_key)

    def list_models(self) -> list[str]:
        data = self.http.json("/models?limit=100", timeout=20).get("data", [])
        return [m["id"] for m in data if m.get("id")]

    def health(self) -> dict:
        try:
            return {"ok": True, "models": self.list_models()}
        except OllamaError as exc:
            return {"ok": False, "models": [], "error": str(exc)}

    def chat(self, model: str, messages: list[dict], temperature: float = 0.2, json_mode: bool = False) -> str:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        turns = [m for m in messages if m["role"] != "system"]
        if json_mode:
            system += "\n\nReply with a single valid JSON object only, no other text."
        # API version 2026-10-21 rejects temperature, so it is not sent.
        payload: dict = {"model": model, "max_tokens": 16000, "system": system, "messages": turns}
        headers_extra = {}
        if model in self.FALLBACK_MODELS:
            payload["fallbacks"] = "default"
            headers_extra["anthropic-beta"] = "server-side-fallback-2026-07-01"
        self.http.headers.update(headers_extra)
        try:
            out = self.http.json("/messages", payload)
        finally:
            self.http.headers.pop("anthropic-beta", None)
        if out.get("stop_reason") == "refusal":
            raise OllamaError("Claude declined this request. Try rephrasing it.")
        return "".join(b.get("text", "") for b in out.get("content", []) if b.get("type") == "text").strip()

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        raise OllamaError("Claude has no embedding model. Keep the search model on Ollama.")


def _lines(resp) -> Iterable[str]:
    for raw in resp:
        raw = raw.strip()
        if raw:
            yield raw.decode()


def make_client(provider: str, settings, keys, for_embeddings: bool = False):
    """Build a client for a provider, enforcing the offline-first rules."""
    if provider not in PROVIDERS:
        raise OllamaError(f"Unknown provider: {provider}")
    info = PROVIDERS[provider]
    if provider == "ollama":
        return OllamaClient(settings["ollama_url"], cpu_only=settings["cpu_only"], num_ctx=settings["num_ctx"])
    base_url = settings["custom_base_url"] if provider == "openai_compatible" else info["base_url"]
    if endpoint_is_cloud(provider, base_url):
        if not settings["cloud_consent"]:
            raise OllamaError(
                f"{info['label']} sends your text online. Tick 'I understand' in Settings to allow it, "
                "or switch back to Ollama for fully offline use."
            )
        if urlparse(base_url).scheme != "https":
            raise OllamaError("Online endpoints must use https://")
    key = keys.get(provider) if keys else ""
    if info["needs_key"] and not key:
        raise OllamaError(f"Add your {info['label'].split(' (')[0]} API key in Settings.")
    if provider == "anthropic":
        return AnthropicClient(key)
    return OpenAICompatClient(provider, base_url, key or "")
