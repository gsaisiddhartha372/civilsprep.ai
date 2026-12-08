"""Offline tests with a fake model, so they run without Ollama."""
import hashlib
import json

import numpy as np
import pytest

from civilsprep.assistant import Assistant, check_citations, parse_json
from civilsprep.config import Settings
from civilsprep.ingest import chunk_sections, extract, Section
from civilsprep.llm import OllamaError, ensure_local
from civilsprep.store import Store


class FakeClient:
    """Bag-of-words hashing embeddings and canned chat replies."""

    def __init__(self):
        self.last_prompt = ""

    def embed(self, model, texts):
        out = []
        for t in texts:
            v = np.zeros(64)
            for w in t.lower().split():
                v[int(hashlib.md5(w.strip(".,:;").encode()).hexdigest(), 16) % 64] += 1
            out.append(v.tolist())
        return out

    def chat(self, model, messages, temperature=0.2, json_mode=False):
        self.last_prompt = messages[-1]["content"]
        if "multiple choice" in self.last_prompt:
            return json.dumps({"questions": [
                {"question": "Article 280 deals with?", "options": ["A) Finance Commission", "B) CAG", "C) EC", "D) UPSC"],
                 "answer": "A", "explanation": "See [1]"},
                {"question": "bad", "options": ["x"], "answer": 0},
            ]})
        if "evaluator" in self.last_prompt:
            return '```json\n{"score": 6, "out_of": 10, "strengths": ["clear intro"], "improvements": ["add data"],' \
                   ' "missing_points": ["Art 280 [1]"], "model_outline": ["Intro"]}\n```'
        if "Mains-style question" in self.last_prompt:
            return '{"question": "Discuss the role of the Finance Commission."}'
        return "The Finance Commission is set up under Article 280 [1]. It is fake [9]."

    def health(self):
        return {"ok": True, "models": []}


@pytest.fixture
def assistant(tmp_path):
    folder = tmp_path / "notes"
    folder.mkdir()
    (folder / "polity.txt").write_text(
        "The Finance Commission is constituted by the President under Article 280 every five years.\n\n"
        "The Comptroller and Auditor General is appointed under Article 148.", encoding="utf-8")
    import docx
    d = docx.Document()
    d.add_paragraph("Monsoon in India is driven by differential heating of land and sea.")
    d.save(folder / "geo.docx")
    (folder / "~$lock.docx").write_text("ignore me")
    a = Assistant(Settings(tmp_path / "s.json"), client=FakeClient(), store=Store(tmp_path / "lib.db"))
    a.test_folder = folder
    return a


def test_index_is_incremental(assistant):
    r1 = assistant.index_folder(str(assistant.test_folder))
    assert r1["added"] == 2 and r1["documents"] == 2 and not r1["failed"]
    r2 = assistant.index_folder(str(assistant.test_folder))
    assert r2["added"] == 0 and r2["unchanged"] == 2
    (assistant.test_folder / "geo.docx").unlink()
    r3 = assistant.index_folder(str(assistant.test_folder))
    assert r3["documents"] == 1


def test_ask_with_citations(assistant):
    assistant.index_folder(str(assistant.test_folder))
    r = assistant.ask("Which article creates the Finance Commission?")
    assert r["sources"][0]["doc_name"] == "polity.txt"
    assert "[9]" not in r["answer"] and "[1]" in r["answer"]
    assert any("don't exist" in w for w in r["warnings"])


def test_keyword_search_finds_exact_terms(assistant):
    assistant.index_folder(str(assistant.test_folder))
    ids = assistant.store.keyword_search("Article 148", 5)
    assert assistant.store.get_chunks(ids)[0]["doc_name"] == "polity.txt"


def test_mcq_validation(assistant):
    assistant.index_folder(str(assistant.test_folder))
    r = assistant.mcqs("Finance Commission", n=5)
    assert len(r["questions"]) == 1
    q = r["questions"][0]
    assert q["answer"] == 0 and q["options"][0] == "Finance Commission"


def test_summary_and_answer_eval(assistant):
    assistant.index_folder(str(assistant.test_folder))
    doc = assistant.store.documents()[0]
    assert assistant.summarize(doc["id"])["summary"]
    q = assistant.practice_question("Finance Commission")["question"]
    ev = assistant.evaluate(q, "word " * 60)
    assert ev["score"] == 6 and ev["missing_points"]
    with pytest.raises(ValueError):
        assistant.evaluate(q, "too short")


def test_empty_library_message(assistant):
    with pytest.raises(ValueError, match="library is empty"):
        assistant.ask("anything")


def test_only_local_ollama_allowed():
    assert ensure_local("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    assert ensure_local("http://localhost:11434")
    for bad in ("http://example.com:11434", "https://127.0.0.1:11434", "http://10.0.0.5:11434"):
        with pytest.raises(OllamaError):
            ensure_local(bad)


def test_settings_reject_remote_and_bad_types(tmp_path):
    s = Settings(tmp_path / "s.json")
    with pytest.raises(ValueError):
        s.update({"top_k": "six"})
    s.update({"top_k": 4, "unknown": 1})
    assert Settings(tmp_path / "s.json")["top_k"] == 4


def test_chunking_and_helpers(tmp_path):
    text = ("Sentence number one is here. " * 120).strip()
    chunks = chunk_sections([Section(3, text)], size=500, overlap=100)
    assert len(chunks) > 3 and all(len(c.text) <= 620 for c in chunks) and chunks[0].page == 3
    assert parse_json('Here: {"a": 1} done') == {"a": 1}
    ans, warns = check_citations("No sources here.", 3)
    assert warns


def test_pdf_extract(tmp_path):
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(200, 200)
    p = tmp_path / "blank.pdf"
    with open(p, "wb") as fh:
        w.write(fh)
    assert extract(p) == []


def test_remote_url_never_saved(tmp_path):
    s = Settings(tmp_path / "s.json")
    with pytest.raises(OllamaError):
        s.update({"ollama_url": "http://evil.example:11434"})
    (tmp_path / "s.json").write_text('{"ollama_url": "http://evil.example"}')
    assert Settings(tmp_path / "s.json")["ollama_url"] == "http://127.0.0.1:11434"
