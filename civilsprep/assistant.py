"""The study features: indexing, Q&A with citations, summaries, MCQs and answer evaluation."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Callable

from . import prompts
from .config import Settings, data_dir
from .ingest import OCR, UnsupportedFile, chunk_sections, extract, file_fingerprint, find_documents
from .keys import KeyStore
from .llm import PROVIDERS, OllamaError, endpoint_is_cloud, make_client
from . import rerank
from .store import Store

Progress = Callable[[str, float], None]
EMBED_BATCH = 16
_CITE = re.compile(r"\[(\d{1,2})\]")


class Assistant:
    def __init__(self, settings: Settings | None = None, client=None, store: Store | None = None,
                 keys: KeyStore | None = None):
        self.settings = settings or Settings()
        self.keys = keys or KeyStore(data_dir() / "keys.json")
        self.store = store or Store(data_dir() / "library.sqlite3")
        self.index_lock = threading.Lock()
        self._fixed_client = client  # tests pass a fake client for everything
        self._chat_client = self._embed_client = None

    def reload(self) -> None:
        """Forget cached clients after settings or keys change."""
        self._chat_client = self._embed_client = None

    @property
    def chat_client(self):
        if self._fixed_client:
            return self._fixed_client
        if self._chat_client is None:
            self._chat_client = make_client(self.settings["provider"], self.settings, self.keys)
        return self._chat_client

    @property
    def embed_client(self):
        if self._fixed_client:
            return self._fixed_client
        if self._embed_client is None:
            provider = self.settings["embed_provider"]
            if not PROVIDERS[provider]["embed"]:
                raise OllamaError(f"{PROVIDERS[provider]['label']} cannot make search vectors. Use Ollama.")
            self._embed_client = make_client(provider, self.settings, self.keys)
        return self._embed_client

    @property
    def client(self):  # the offline Ollama client, used for health checks and downloads
        if self._fixed_client:
            return self._fixed_client
        return make_client("ollama", self.settings, self.keys)

    def is_online(self) -> bool:
        s = self.settings
        return any(endpoint_is_cloud(p, s["custom_base_url"]) for p in (s["provider"], s["embed_provider"]))

    def embed_signature(self) -> str:
        s = self.settings
        return f"{s['embed_provider']}:{s['embed_model']}"

    # -- LLM helpers -----------------------------------------------------
    def _chat(self, user: str, json_mode: bool = False, system: str = prompts.SYSTEM) -> str:
        return self.chat_client.chat(
            self.settings["chat_model"],
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=self.settings["temperature"],
            json_mode=json_mode,
        )

    def _chat_json(self, user: str) -> dict:
        text = self._chat(user, json_mode=True)
        return parse_json(text)

    def _embed(self, texts: list[str], kind: str = "document") -> list[list[float]]:
        model = self.settings["embed_model"]
        if "nomic" in model:  # nomic-embed-text expects task prefixes
            texts = [f"search_{kind}: {t}" for t in texts]
        return self.embed_client.embed(model, texts)

    # -- indexing --------------------------------------------------------
    def index_folder(self, folder: str, progress: Progress | None = None, rebuild: bool = False) -> dict:
        root = Path(folder).expanduser()
        if not root.is_dir():
            raise ValueError("Please choose a study folder that exists.")
        if not self.index_lock.acquire(blocking=False):
            raise RuntimeError("Indexing is already running.")
        try:
            signature = self.embed_signature()
            if progress:
                progress("Checking the search model...", 0.0)
            self._embed(["test"], "query")  # fail fast before touching the index
            if rebuild or self.store.get_meta("embed_model") not in (None, signature):
                self.store.clear()
            self.store.set_meta("embed_model", signature)
            ocr = OCR(hindi=self.settings["ocr_hindi"]) if self.settings["ocr"] else None

            files, skipped_types = find_documents(root)
            known = self.store.fingerprints()
            present = {str(p) for p in files}
            for stale in set(known) - present:
                self.store.remove_document(stale)

            added, skipped, failed = 0, 0, []
            for i, path in enumerate(files):
                frac = i / max(len(files), 1)
                fp = file_fingerprint(path)
                if known.get(str(path)) == fp:
                    skipped += 1
                    continue
                if progress:
                    progress(f"Reading {path.name}", frac)
                try:
                    sections = extract(path, ocr, progress=(lambda m: progress(m, frac)) if progress else None)
                    chunks = chunk_sections(sections)
                    if not chunks:
                        hint = "turn on OCR in Settings" if not ocr else "the file may be empty or an image without text"
                        failed.append({"file": path.name, "reason": f"No readable text ({hint})"})
                        continue
                    vectors: list[list[float]] = []
                    for b in range(0, len(chunks), EMBED_BATCH):
                        if progress:
                            done = b / len(chunks)
                            progress(f"Indexing {path.name} ({b}/{len(chunks)} chunks)",
                                     frac + done / max(len(files), 1))
                        batch = chunks[b:b + EMBED_BATCH]
                        vectors.extend(self._embed([f"{c.heading}\n{c.text}" if c.heading else c.text
                                                    for c in batch]))
                    self.store.add_document(
                        str(path), path.name, fp, len(sections),
                        [(c.page, c.order, c.text, c.heading) for c in chunks], vectors,
                    )
                    added += 1
                except OllamaError:
                    raise  # the model server is down or the model is missing: stop and say so once
                except UnsupportedFile as exc:
                    failed.append({"file": path.name, "reason": str(exc)})
                except Exception as exc:  # noqa: BLE001 - report and continue with other files
                    failed.append({"file": path.name, "reason": str(exc)[:200]})
            if progress:
                progress("Library is up to date", 1.0)
            return {"added": added, "unchanged": skipped, "failed": failed, "skipped": skipped_types,
                    **self.store.stats()}
        finally:
            self.index_lock.release()

    # -- retrieval -------------------------------------------------------
    def reranker(self):
        name = self.settings["reranker"]
        if not name:
            return None
        try:
            return rerank.load(data_dir(), name)
        except Exception:  # noqa: BLE001 - a broken download must not stop answering
            return None

    def expand_query(self, query: str) -> list[str]:
        """Multi-query: let the chat model suggest better search phrasings."""
        try:
            data = self._chat_json(prompts.MULTI_QUERY.format(question=query))
            extra = [str(q).strip() for q in data.get("queries", []) if str(q).strip()]
        except (ValueError, OllamaError):
            extra = []
        return [query] + extra[:3]

    def retrieve(self, query: str, doc_id: int | None = None, k: int | None = None,
                 multi_query: bool | None = None, use_reranker: bool = True) -> list[dict]:
        """Hybrid search (keywords + meaning), optional multi-query, then cross-encoder rerank."""
        if self.store.stats()["chunks"] == 0:
            raise ValueError("Your library is empty. Choose a study folder and click 'Index my documents'.")
        k = k or self.settings["top_k"]
        if multi_query is None:
            multi_query = self.settings["multi_query"]
        queries = self.expand_query(query) if multi_query else [query]
        vectors = self._embed(queries, "query")
        model = self.reranker() if use_reranker else None
        candidates = self.store.hybrid_search(list(zip(queries, vectors)), k=max(k * 5, 30) if model else k,
                                              doc_id=doc_id)
        if model and len(candidates) > 1:
            texts = [f"{c['heading']}\n{c['text']}" if c.get("heading") else c["text"] for c in candidates]
            scores = model.score(query, texts)
            order = sorted(range(len(candidates)), key=lambda i: scores[i], reverse=True)
            candidates = [dict(candidates[i], score=round(scores[i], 3)) for i in order]
        return candidates[:k]

    @staticmethod
    def format_sources(chunks: list[dict]) -> str:
        parts = []
        for n, c in enumerate(chunks, start=1):
            where = f", p. {c['page']}" if c["page"] else ""
            topic = f" - {c['heading']}" if c.get("heading") else ""
            parts.append(f"[{n}] ({c['doc_name']}{where}{topic})\n{c['text']}")
        return "\n\n".join(parts)

    @staticmethod
    def source_list(chunks: list[dict]) -> list[dict]:
        return [
            {"n": n, "chunk_id": c["chunk_id"], "doc_id": c["doc_id"], "doc_name": c["doc_name"], "page": c["page"],
             "heading": c.get("heading", ""), "snippet": c["text"][:400]}
            for n, c in enumerate(chunks, start=1)
        ]

    # -- features --------------------------------------------------------
    def ask(self, question: str, doc_id: int | None = None) -> dict:
        question = question.strip()
        if not question:
            raise ValueError("Please type a question.")
        chunks = self.retrieve(question, doc_id)
        answer = self._chat(prompts.ASK.format(sources=self.format_sources(chunks), question=question))
        answer, warnings = check_citations(answer, len(chunks))
        return {"answer": answer, "sources": self.source_list(chunks), "warnings": warnings}

    def summarize(self, doc_id: int, style: str = "", progress: Progress | None = None) -> dict:
        doc = self.store.document(doc_id)
        if not doc:
            raise ValueError("Document not found. Re-index your library.")
        chunks = self.store.doc_chunks(doc_id)
        groups = _group_text(chunks, max_chars=6000)
        # Keep CPU time reasonable on long books: sample evenly across the document.
        if len(groups) > 12:
            step = len(groups) / 12
            groups = [groups[int(i * step)] for i in range(12)]
        notes = []
        for i, text in enumerate(groups):
            if progress:
                progress(f"Reading part {i + 1} of {len(groups)}", i / (len(groups) + 1))
            if len(groups) == 1:
                notes.append(text)
            else:
                notes.append(self._chat(prompts.SUMMARY_PART.format(name=doc["name"], text=text)))
        if progress:
            progress("Writing the summary", len(groups) / (len(groups) + 1))
        extra = f"\nStudent's request: {style.strip()}" if style.strip() else ""
        summary = self._chat(prompts.SUMMARY_FINAL.format(name=doc["name"], text="\n\n".join(notes), style=extra))
        return {"summary": summary, "document": doc["name"], "parts": len(groups)}

    def mcqs(self, topic: str = "", doc_id: int | None = None, n: int = 5, difficulty: str = "moderate") -> dict:
        n = max(1, min(int(n), 15))
        if topic.strip():
            chunks = self.retrieve(topic, doc_id, k=8)
        elif doc_id is not None:
            all_chunks = self.store.doc_chunks(doc_id)
            step = max(1, len(all_chunks) // 8)
            chunks = all_chunks[::step][:8]
        else:
            raise ValueError("Enter a topic or pick a document.")
        data = self._chat_json(prompts.MCQ.format(sources=self.format_sources(chunks), n=n, difficulty=difficulty))
        questions = [q for q in (_clean_mcq(q) for q in data.get("questions", [])) if q]
        if not questions:
            raise ValueError("The model did not return usable questions. Try again or try a bigger model.")
        return {"questions": questions[:n], "sources": self.source_list(chunks)}

    def practice_question(self, topic: str, words: int = 250) -> dict:
        chunks = self.retrieve(topic, k=5)
        data = self._chat_json(prompts.PRACTICE_QUESTION.format(
            sources=self.format_sources(chunks), topic=topic, words=words))
        q = str(data.get("question", "")).strip()
        if not q:
            raise ValueError("Could not create a question. Try a different topic.")
        return {"question": q}

    def evaluate(self, question: str, answer: str, words: int = 250) -> dict:
        if len(answer.split()) < 20:
            raise ValueError("Write at least 20 words before asking for evaluation.")
        chunks = self.retrieve(question, k=5)
        data = self._chat_json(prompts.EVALUATE.format(
            question=question, words=words, sources=self.format_sources(chunks),
            answer=answer, count=len(answer.split())))
        result = {
            "score": _num(data.get("score")),
            "out_of": _num(data.get("out_of")) or 10,
            "word_count": len(answer.split()),
            "word_limit": words,
        }
        for key in ("strengths", "improvements", "missing_points", "model_outline"):
            val = data.get(key, [])
            result[key] = [str(x) for x in val] if isinstance(val, list) else [str(val)]
        result["sources"] = self.source_list(chunks)
        return result


# -- helpers ---------------------------------------------------------------
def check_citations(answer: str, n_sources: int) -> tuple[str, list[str]]:
    """Remove citations that point at sources that don't exist and flag uncited answers."""
    warnings = []
    bad = sorted({int(m) for m in _CITE.findall(answer) if not 1 <= int(m) <= n_sources})
    if bad:
        answer = _CITE.sub(lambda m: m.group(0) if 1 <= int(m.group(1)) <= n_sources else "", answer)
        warnings.append(f"Removed citations to sources that don't exist: {bad}")
    if not _CITE.search(answer) and "don't cover" not in answer.lower():
        warnings.append("This answer has no citations. Check it against your documents before relying on it.")
    return answer, warnings


def parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        data = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("The model returned an unreadable answer. Please try again.")
        data = json.loads(text[start:end + 1])
    if isinstance(data, list):
        data = {"questions": data}
    return data if isinstance(data, dict) else {}


def _clean_mcq(q) -> dict | None:
    if not isinstance(q, dict):
        return None
    options = q.get("options")
    if isinstance(options, dict):
        options = list(options.values())
    if not isinstance(options, list) or len(options) != 4 or not q.get("question"):
        return None
    ans = q.get("answer")
    if isinstance(ans, str):
        letter = ans.strip().upper()[:1]
        ans = "ABCD".index(letter) if letter in "ABCD" and letter else None
    if not isinstance(ans, int) or not 0 <= ans < 4:
        return None
    clean_opts = [re.sub(r"^\(?[A-Da-d][).:]\s*", "", str(o)).strip() for o in options]
    return {"question": str(q["question"]).strip(), "options": clean_opts, "answer": ans,
            "explanation": str(q.get("explanation", "")).strip()}


def _group_text(chunks: list[dict], max_chars: int) -> list[str]:
    groups, buf = [], ""
    for c in chunks:
        if buf and len(buf) + len(c["text"]) > max_chars:
            groups.append(buf)
            buf = ""
        buf += c["text"] + "\n"
    if buf.strip():
        groups.append(buf)
    return groups


def _num(v):
    try:
        return round(float(v), 1)
    except (TypeError, ValueError):
        return None
