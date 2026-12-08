"""Local cross-encoder reranker (ONNX, CPU).

Hybrid search finds ~30 candidate passages quickly. A cross-encoder then
reads the question and each passage *together* and scores how well the
passage answers it. This is the single biggest accuracy boost for RAG on
small local models, and it costs well under a second on a laptop CPU.

The model is downloaded once from Hugging Face (needs internet), then runs
fully offline.
"""
from __future__ import annotations

import threading
import urllib.request
from pathlib import Path
from typing import Callable

import numpy as np

RERANKERS = {
    "minilm": {
        "label": "English, fast (MiniLM-L6, about 90 MB)",
        "repo": "cross-encoder/ms-marco-MiniLM-L6-v2",
        "files": {"model.onnx": "onnx/model.onnx", "tokenizer.json": "tokenizer.json"},
        "max_length": 512,
    },
    "multilingual": {
        "label": "Hindi + English (mMiniLM-L12, about 470 MB)",
        "repo": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        "files": {"model.onnx": "onnx/model.onnx", "tokenizer.json": "tokenizer.json"},
        "max_length": 512,
    },
}


class Reranker:
    def __init__(self, folder: Path, max_length: int = 512, threads: int = 0):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=max_length)
        self.tokenizer.enable_padding()
        opts = ort.SessionOptions()
        if threads:
            opts.intra_op_num_threads = threads
        self.session = ort.InferenceSession(str(folder / "model.onnx"), opts, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}
        self._lock = threading.Lock()

    def score(self, query: str, passages: list[str], batch: int = 16) -> list[float]:
        scores: list[float] = []
        for start in range(0, len(passages), batch):
            enc = self.tokenizer.encode_batch([(query, p) for p in passages[start:start + batch]])
            feed = {
                "input_ids": np.array([e.ids for e in enc], dtype=np.int64),
                "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64),
                "token_type_ids": np.array([e.type_ids for e in enc], dtype=np.int64),
            }
            feed = {k: v for k, v in feed.items() if k in self.inputs}
            with self._lock:
                logits = self.session.run(None, feed)[0]
            logits = np.asarray(logits, dtype=np.float32)
            scores.extend((logits[:, 0] if logits.ndim == 2 else logits).tolist())
        return scores


def reranker_dir(base: Path, name: str) -> Path:
    return base / "rerankers" / name


def is_installed(base: Path, name: str) -> bool:
    folder = reranker_dir(base, name)
    return name in RERANKERS and all((folder / f).exists() for f in RERANKERS[name]["files"])


def download(base: Path, name: str, progress: Callable[[str, float | None], None] | None = None) -> None:
    """One-time download of a reranker from Hugging Face."""
    spec = RERANKERS[name]
    folder = reranker_dir(base, name)
    folder.mkdir(parents=True, exist_ok=True)
    for local, remote in spec["files"].items():
        url = f"https://huggingface.co/{spec['repo']}/resolve/main/{remote}"
        tmp = folder / (local + ".part")
        with urllib.request.urlopen(url, timeout=60) as resp, open(tmp, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while chunk := resp.read(1 << 20):
                out.write(chunk)
                done += len(chunk)
                if progress:
                    progress(f"Downloading reranker: {local}", done / total if total else None)
        tmp.replace(folder / local)


_cache: dict[str, Reranker] = {}


def load(base: Path, name: str) -> Reranker | None:
    if not is_installed(base, name):
        return None
    if name not in _cache:
        _cache[name] = Reranker(reranker_dir(base, name), RERANKERS[name]["max_length"])
    return _cache[name]
