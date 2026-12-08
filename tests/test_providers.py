"""Providers: offline by default, online only with consent and a key; keys never leak."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from civilsprep.config import Settings
from civilsprep.keys import KeyStore
from civilsprep.llm import AnthropicClient, OllamaClient, OllamaError, OpenAICompatClient, make_client


class _Handler(BaseHTTPRequestHandler):
    seen: list = []

    def log_message(self, *a):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.seen.append(("GET", self.path, dict(self.headers), None))
        self._send(200, {"data": [{"id": "model-b"}, {"id": "model-a"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.seen.append(("POST", self.path, {k.lower(): v for k, v in self.headers.items()}, body))
        if self.headers.get("Authorization") == "Bearer bad-key":
            return self._send(401, {"error": "invalid key bad-key"})
        if self.path.endswith("/chat/completions"):
            if "response_format" in body and body["model"] == "no-json":
                return self._send(400, {"error": "response_format unsupported"})
            return self._send(200, {"choices": [{"message": {"content": "<think>hmm</think>Answer [1]"}}]})
        if self.path.endswith("/embeddings"):
            return self._send(200, {"data": [{"index": i, "embedding": [1.0, float(i)]} for i in range(len(body["input"]))]})
        if self.path.endswith("/messages"):
            return self._send(200, {"stop_reason": "end_turn", "content": [
                {"type": "thinking", "thinking": ""}, {"type": "text", "text": "Claude answer [1]"}]})
        self._send(404, {"error": "nope"})


@pytest.fixture
def server():
    _Handler.seen = []
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_openai_compatible_local(server):
    c = OpenAICompatClient("openai_compatible", server + "/v1")
    assert c.chat("m", [{"role": "user", "content": "hi"}]) == "Answer [1]"
    assert c.embed("e", ["a", "b"]) == [[1.0, 0.0], [1.0, 1.0]]
    assert c.list_models() == ["model-a", "model-b"]
    # servers without JSON mode: retried without response_format
    assert c.chat("no-json", [{"role": "user", "content": "hi"}], json_mode=True) == "Answer [1]"


def test_bad_key_is_not_echoed(server):
    c = OpenAICompatClient("openai_compatible", server + "/v1", api_key="bad-key")
    with pytest.raises(OllamaError) as exc:
        c.chat("m", [{"role": "user", "content": "hi"}])
    assert "bad-key" not in str(exc.value)


def test_anthropic_shape(server):
    c = AnthropicClient("sk-test", base_url=server + "/v1")
    out = c.chat("claude-opus-5-5", [{"role": "system", "content": "sys"}, {"role": "user", "content": "q"}],
                 json_mode=True)
    assert out == "Claude answer [1]"
    _, path, headers, body = _Handler.seen[-1]
    assert path == "/v1/messages" and body["system"].startswith("sys")
    assert headers["anthropic-version"] == "2026-10-21" and headers["x-api-key"] == "sk-test"
    assert "temperature" not in body and body["messages"] == [{"role": "user", "content": "q"}]
    assert body["fallbacks"] == "default"


def test_ollama_cpu_option(server):
    with pytest.raises(OllamaError):
        OllamaClient("http://example.com:11434")


def test_cloud_needs_consent_and_key(tmp_path):
    s = Settings(tmp_path / "s.json")
    keys = KeyStore(tmp_path / "k.json")
    s.update({"provider": "openai"})
    with pytest.raises(OllamaError, match="online"):
        make_client("openai", s, keys)
    s.update({"cloud_consent": True})
    with pytest.raises(OllamaError, match="API key"):
        make_client("openai", s, keys)
    keys.set("openai", "sk-abc")
    assert isinstance(make_client("openai", s, keys), OpenAICompatClient)
    assert keys.status() == {"openai": True}
    assert "sk-abc" not in (tmp_path / "k.json").read_text() or not keys.encrypted
    keys.set("openai", "")
    assert keys.status() == {}


def test_remote_custom_server_needs_consent_and_https(tmp_path):
    s = Settings(tmp_path / "s.json")
    s.update({"provider": "openai_compatible", "custom_base_url": "http://10.0.0.5:8000/v1"})
    with pytest.raises(OllamaError, match="online"):
        make_client("openai_compatible", s, None)
    s.update({"cloud_consent": True})
    with pytest.raises(OllamaError, match="https"):
        make_client("openai_compatible", s, None)
    s.update({"custom_base_url": "http://127.0.0.1:1234/v1", "cloud_consent": False})
    assert make_client("openai_compatible", s, None)  # local server: no consent needed


def test_unknown_provider_rejected(tmp_path):
    s = Settings(tmp_path / "s.json")
    with pytest.raises(ValueError):
        s.update({"provider": "evilcorp"})
