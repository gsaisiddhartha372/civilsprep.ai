"""The bridge between the window (JavaScript) and Python.

pywebview calls these methods directly in-process, so the app opens no
network port at all. Long jobs run as background tasks the UI polls.
"""
from __future__ import annotations

import inspect
import os
import subprocess
import sys
import threading
import traceback
import uuid
from pathlib import Path

from . import __version__
from .assistant import Assistant
from .config import EMBED_MODELS, RECOMMENDED_MODELS, data_dir
from .llm import KEY_PAGES, PROVIDERS, OllamaError, endpoint_is_cloud, make_client
from .readers import SUPPORTED, find_soffice, find_tesseract
from . import rerank

HELP_PAGES = KEY_PAGES | {
    "https://ollama.com/download", "https://ollama.com/library",
    "https://www.libreoffice.org/download/download-libreoffice/",
    "https://github.com/tesseract-ocr/tesseract#installing-tesseract",
    "https://lmstudio.ai",
}


class Task:
    def __init__(self):
        self.id = uuid.uuid4().hex
        self.status = "running"
        self.message = "Starting..."
        self.progress: float | None = None
        self.result = None
        self.error: str | None = None

    def as_dict(self) -> dict:
        return {"id": self.id, "status": self.status, "message": self.message,
                "progress": self.progress, "result": self.result, "error": self.error}


class Api:
    def __init__(self, assistant: Assistant | None = None):
        self._assistant = assistant or Assistant()
        self._tasks: dict[str, Task] = {}
        self._window = None

    def _bind(self, window) -> None:  # called by app.py, not exposed usefully to JS
        self._window = window

    # -- task plumbing ---------------------------------------------------
    def _run(self, fn, *args, **kwargs) -> dict:
        task = Task()
        self._tasks[task.id] = task

        def progress(message: str, frac: float | None = None):
            task.message, task.progress = message, frac

        def worker():
            try:
                if "progress" in inspect.signature(fn).parameters:
                    kwargs["progress"] = progress
                task.result = fn(*args, **kwargs)
                task.status = "done"
            except (ValueError, RuntimeError, OllamaError) as exc:
                task.error, task.status = str(exc), "error"
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                task.error, task.status = f"Unexpected error: {exc}", "error"

        threading.Thread(target=worker, daemon=True).start()
        return {"task_id": task.id}

    def task(self, task_id: str) -> dict:
        task = self._tasks.get(task_id)
        if not task:
            return {"status": "error", "error": "Unknown task"}
        out = task.as_dict()
        if task.status != "running":
            self._tasks.pop(task_id, None)
        return out

    # -- app info and settings ------------------------------------------
    def info(self) -> dict:
        a = self._assistant
        return {
            "version": __version__,
            "platform": sys.platform,
            "settings": dict(a.settings.values),
            "data_dir": str(data_dir()),
            "recommended_models": RECOMMENDED_MODELS,
            "embed_models": EMBED_MODELS,
            "providers": {k: {kk: v[kk] for kk in ("label", "cloud", "embed", "needs_key", "suggested",
                                                     "embed_suggested", "base_url")} | {"key_url": v.get("key_url", "")}
                          for k, v in PROVIDERS.items()},
            "keys": a.keys.status(),
            "key_encrypted": a.keys.encrypted,
            "file_types": sorted(SUPPORTED),
            "tools": {"tesseract": bool(find_tesseract()), "libreoffice": bool(find_soffice())},
            "library": a.store.stats(),
            "rerankers": {k: {"label": v["label"], "installed": rerank.is_installed(data_dir(), k)}
                          for k, v in rerank.RERANKERS.items()},
        }

    def save_settings(self, changes: dict) -> dict:
        try:
            values = self._assistant.settings.update(changes)
            self._assistant.reload()
            return {"ok": True, "settings": values}
        except (ValueError, OllamaError) as exc:
            return {"ok": False, "error": str(exc)}

    def status(self) -> dict:
        """Is the chosen model server reachable, and are the chosen models there?"""
        a, s = self._assistant, self._assistant.settings
        out = {"online": a.is_online(), "provider": s["provider"],
               "label": PROVIDERS[s["provider"]]["label"], "problems": []}
        checked: dict[str, dict] = {}
        for role, provider, model in (("chat", s["provider"], s["chat_model"]),
                                      ("search", s["embed_provider"], s["embed_model"])):
            if provider not in checked:
                try:
                    client = a.chat_client if role == "chat" else a.embed_client
                    checked[provider] = client.health()
                except OllamaError as exc:
                    checked[provider] = {"ok": False, "models": [], "error": str(exc)}
            h = checked[provider]
            if not h["ok"]:
                out["problems"].append(h.get("error", "Not reachable"))
            elif provider == "ollama" and not _has_model(h["models"], model):
                out["problems"].append(f"Model missing: {model}. Download it in Settings.")
        out["ok"] = not out["problems"]
        out["ollama_models"] = checked.get("ollama", {}).get("models", [])
        if "ollama" not in checked:
            try:
                out["ollama_models"] = a.client.list_models()
            except OllamaError:
                out["ollama_models"] = []
        return out

    def ollama_status(self) -> dict:  # kept for older UIs
        return self._assistant.client.health()

    def list_models(self, provider: str) -> dict:
        """Ask a provider which models it offers (needs its key for online ones)."""
        try:
            client = make_client(provider, self._assistant.settings, self._assistant.keys)
            return {"ok": True, "models": client.list_models()}
        except OllamaError as exc:
            return {"ok": False, "error": str(exc), "models": []}

    def set_key(self, provider: str, key: str) -> dict:
        if provider not in PROVIDERS or not PROVIDERS[provider]["needs_key"] and provider != "openai_compatible":
            return {"ok": False, "error": "This provider does not use a key."}
        try:
            self._assistant.keys.set(provider, key)
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        self._assistant.reload()
        return {"ok": True, "keys": self._assistant.keys.status()}

    def open_url(self, url: str) -> dict:
        """Open a help or sign-up page in the normal web browser (allow-listed pages only)."""
        if url not in HELP_PAGES:
            return {"ok": False}
        import webbrowser
        webbrowser.open(url)
        return {"ok": True}

    def pull_model(self, name: str) -> dict:
        def job(progress):
            progress(f"Downloading {name} (one time only)...", None)
            self._assistant.client.pull(name, progress=lambda s, f: progress(f"{name}: {s}", f))
            return {"model": name}
        return self._run(job)

    def download_reranker(self, name: str) -> dict:
        if name not in rerank.RERANKERS:
            return {"task_id": None}

        def job(progress):
            rerank.download(data_dir(), name, progress)
            self._assistant.settings.update({"reranker": name})
            return {"reranker": name}
        return self._run(job)

    def choose_folder(self) -> dict:
        import webview

        if not self._window:
            return {"ok": False}
        folder_dialog = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG
        picked = self._window.create_file_dialog(folder_dialog)
        if not picked:
            return {"ok": False}
        folder = picked[0] if isinstance(picked, (list, tuple)) else picked
        self._assistant.settings.update({"study_folder": folder})
        return {"ok": True, "folder": folder}

    def open_path(self, path: str) -> dict:
        """Open a study folder or indexed document with the default program."""
        p = Path(path)
        allowed = {d["path"] for d in self._assistant.store.documents()}
        allowed.add(self._assistant.settings["study_folder"])
        if str(p) not in allowed or not p.exists():
            return {"ok": False, "error": "Only your own indexed documents can be opened."}
        if sys.platform == "win32":
            os.startfile(str(p))  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(p)])
        return {"ok": True}

    # -- library ---------------------------------------------------------
    def documents(self) -> list[dict]:
        return self._assistant.store.documents()

    def index(self, rebuild: bool = False) -> dict:
        folder = self._assistant.settings["study_folder"]
        return self._run(self._assistant.index_folder, folder, rebuild=bool(rebuild))

    # -- study features --------------------------------------------------
    def ask(self, question: str, doc_id: int | None = None) -> dict:
        return self._run(self._assistant.ask, question, doc_id)

    def summarize(self, doc_id: int, style: str = "") -> dict:
        return self._run(self._assistant.summarize, int(doc_id), style)

    def mcqs(self, topic: str = "", doc_id: int | None = None, n: int = 5, difficulty: str = "moderate") -> dict:
        return self._run(self._assistant.mcqs, topic, doc_id, n, difficulty)

    def practice_question(self, topic: str, words: int = 250) -> dict:
        return self._run(self._assistant.practice_question, topic, int(words))

    def evaluate(self, question: str, answer: str, words: int = 250) -> dict:
        return self._run(self._assistant.evaluate, question, answer, int(words))


def _has_model(installed: list[str], name: str) -> bool:
    return any(m == name or m == f"{name}:latest" or m.split(":")[0] == name for m in installed)
