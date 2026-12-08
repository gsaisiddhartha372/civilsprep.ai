"""Reranker, heading-aware chunks, multi-query and the built-in quality test."""
import json

import numpy as np
import pytest

from civilsprep import rerank
from civilsprep.assistant import Assistant
from civilsprep.config import Settings
from civilsprep.ingest import chunk_sections, heading_of
from civilsprep.keys import KeyStore
from civilsprep.quality import run
from civilsprep.readers import Section
from civilsprep.store import Store

from test_core import FakeClient


def test_headings_detected_and_carried():
    assert heading_of("# Fundamental Rights") == "Fundamental Rights"
    assert heading_of("FUNDAMENTAL DUTIES") == "Fundamental Duties"
    assert heading_of("3.2 Emergency Provisions") == "3.2 Emergency Provisions"
    assert heading_of("Chapter 4 The Union Executive") == "Chapter 4 The Union Executive"
    assert heading_of("The President is elected by an electoral college.") is None
    sections = [Section(1, "# Emergency\nArticle 352 deals with national emergency."),
                Section(2, "It can be proclaimed on grounds of war.\nFINANCIAL EMERGENCY\nArticle 360 covers it.")]
    chunks = chunk_sections(sections, size=60, overlap=10)
    by_text = {c.text: c.heading for c in chunks}
    assert any(h == "Emergency" and "352" in t for t, h in by_text.items())
    assert any(h == "Financial Emergency" and "360" in t for t, h in by_text.items())


def _fake_reranker(folder):
    """A tiny ONNX 'cross-encoder' that scores pairs by the count of token id 7 ('liberty')."""
    import onnx
    from onnx import TensorProto, helper
    from tokenizers import Tokenizer, models, pre_tokenizers

    vocab = {"[PAD]": 0, "[UNK]": 1, "article": 2, "21": 3, "protects": 4, "life": 5, "and": 6, "liberty": 7,
             "352": 8, "emergency": 9, "what": 10, "does": 11, "protect": 12}
    tok = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    tok.normalizer = None
    from tokenizers import normalizers
    tok.normalizer = normalizers.Lowercase()
    tok.save(str(folder / "tokenizer.json"))

    ids = helper.make_tensor_value_info("input_ids", TensorProto.INT64, ["b", "s"])
    mask = helper.make_tensor_value_info("attention_mask", TensorProto.INT64, ["b", "s"])
    out = helper.make_tensor_value_info("logits", TensorProto.FLOAT, ["b", 1])
    seven = helper.make_tensor("seven", TensorProto.INT64, [], [7])
    axes = helper.make_tensor("axes", TensorProto.INT64, [1], [1])
    nodes = [
        helper.make_node("Equal", ["input_ids", "seven"], ["eq"]),
        helper.make_node("Cast", ["eq"], ["eqf"], to=TensorProto.FLOAT),
        helper.make_node("Cast", ["attention_mask"], ["mf"], to=TensorProto.FLOAT),
        helper.make_node("Mul", ["eqf", "mf"], ["hits"]),
        helper.make_node("ReduceSum", ["hits", "axes"], ["logits"], keepdims=1),
    ]
    graph = helper.make_graph(nodes, "fake", [ids, mask], [out], initializer=[seven, axes])
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    model.ir_version = 8
    onnx.save(model, str(folder / "model.onnx"))


def test_reranker_scores_pairs(tmp_path):
    _fake_reranker(tmp_path)
    r = rerank.Reranker(tmp_path)
    scores = r.score("what does article 21 protect", ["emergency 352", "life and liberty liberty", "liberty"])
    assert scores[1] > scores[2] > scores[0]


@pytest.fixture
def lib(tmp_path, monkeypatch):
    monkeypatch.setenv("CIVILSPREP_HOME", str(tmp_path / "home"))
    folder = tmp_path / "notes"
    folder.mkdir()
    (folder / "a.txt").write_text("# Emergency\n" + "Article 352 emergency proclaimed by the President on war. " * 8
                                  + "\n\n# Rights\n" + "Article 21 protects life and liberty of every person. " * 8,
                                  encoding="utf-8")
    a = Assistant(Settings(tmp_path / "s.json"), client=FakeClient(), store=Store(tmp_path / "l.db"),
                  keys=KeyStore(tmp_path / "k.json"))
    a.index_folder(str(folder))
    return a, tmp_path


def test_retrieve_uses_reranker_and_multi_query(lib, monkeypatch):
    a, tmp = lib
    rr_dir = rerank.reranker_dir(tmp / "home", "minilm")
    rr_dir.mkdir(parents=True)
    _fake_reranker(rr_dir)
    rerank._cache.clear()
    res = a.retrieve("what does article 21 protect", k=2)
    assert "liberty" in res[0]["text"] and "score" in res[0]
    assert res[0]["heading"] == "Rights"
    calls = []
    monkeypatch.setattr(a, "_chat_json", lambda p: calls.append(p) or {"queries": ["fundamental right to life"]})
    res = a.retrieve("right to life?", k=2, multi_query=True)
    assert calls and res


def test_quality_report(lib):
    a, _ = lib
    cid = a.store.keyword_search("liberty", 1)[0]
    report = run(a, [{"question": "Which article protects liberty?", "chunk_id": cid}], answers=True)
    assert report["hybrid search"]["hit@3"] == 1.0
    assert 0 <= report["answers"]["citation rate"] <= 1
