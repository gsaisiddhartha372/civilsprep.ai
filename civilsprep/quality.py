"""Built-in quality test for your own library.

    python -m civilsprep.quality make --n 30      # build a test set from your documents
    python -m civilsprep.quality run              # measure search and answer quality

"make" picks random passages from your library and asks the chat model to
write one question that only that passage answers. "run" then checks:

  * hit@1, hit@3, hit@k  how often the right passage is found (and how high)
  * MRR                  mean reciprocal rank of the right passage
  * citation rate        share of answer sentences that carry a [n] citation
  * grounded             share of answers that cite the right passage

Search is measured with and without the reranker and multi-query, so you
can see what each step adds on your own material. Everything runs locally
(or on the provider you chose in Settings).
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

from .assistant import Assistant
from .config import data_dir

QUESTION_PROMPT = """Here is a passage from a UPSC aspirant's study notes:

{text}

Write ONE specific exam-style question that this passage answers and that a student could
search for. Do not copy a whole sentence from the passage. Return JSON only: {{"question": "..."}}"""

DEFAULT_FILE = "quality_set.jsonl"


def make_set(a: Assistant, n: int, seed: int = 7) -> list[dict]:
    rows = a.store.db.execute("SELECT id, text FROM chunks WHERE length(text) > 300").fetchall()
    random.Random(seed).shuffle(rows)
    out = []
    for cid, text in rows:
        if len(out) >= n:
            break
        try:
            q = str(a._chat_json(QUESTION_PROMPT.format(text=text[:1500])).get("question", "")).strip()
        except Exception as exc:  # noqa: BLE001
            print(f"  skipped a passage: {exc}", file=sys.stderr)
            continue
        if q:
            out.append({"question": q, "chunk_id": cid})
            print(f"  [{len(out)}/{n}] {q}")
    return out


def _rank(results: list[dict], chunk_id: int) -> int | None:
    for i, r in enumerate(results, start=1):
        if r["chunk_id"] == chunk_id:
            return i
    return None


def search_metrics(a: Assistant, items: list[dict], k: int, **kw) -> dict:
    ranks, started = [], time.time()
    for it in items:
        ranks.append(_rank(a.retrieve(it["question"], k=k, **kw), it["chunk_id"]))
    n = max(len(items), 1)
    return {
        "hit@1": sum(1 for r in ranks if r == 1) / n,
        "hit@3": sum(1 for r in ranks if r and r <= 3) / n,
        f"hit@{k}": sum(1 for r in ranks if r) / n,
        "MRR": sum(1 / r for r in ranks if r) / n,
        "sec/query": (time.time() - started) / n,
    }


_SENT = re.compile(r"(?<=[.!?])\s+")


def answer_metrics(a: Assistant, items: list[dict]) -> dict:
    cited, total, grounded = 0, 0, 0
    for it in items:
        r = a.ask(it["question"])
        sentences = [s for s in _SENT.split(r["answer"]) if len(s.split()) > 4]
        total += len(sentences)
        cited += sum(1 for s in sentences if re.search(r"\[\d+\]", s))
        used = {int(m) for m in re.findall(r"\[(\d+)\]", r["answer"])}
        right = {s["n"] for s in r["sources"] if s.get("chunk_id") == it["chunk_id"]}
        grounded += bool(used & right)
    n = max(len(items), 1)
    return {"citation rate": cited / max(total, 1), "grounded": grounded / n}


def run(a: Assistant, items: list[dict], answers: bool) -> dict:
    k = a.settings["top_k"]
    report = {"questions": len(items)}
    report["hybrid search"] = search_metrics(a, items, k, use_reranker=False, multi_query=False)
    if a.reranker():
        report["+ reranker"] = search_metrics(a, items, k, use_reranker=True, multi_query=False)
    report["+ multi-query"] = search_metrics(a, items, k, use_reranker=True, multi_query=True)
    if answers:
        report["answers"] = answer_metrics(a, items)
    return report


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m civilsprep.quality", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["make", "run"])
    ap.add_argument("--n", type=int, default=30, help="questions to create (make)")
    ap.add_argument("--file", default=str(data_dir() / DEFAULT_FILE))
    ap.add_argument("--answers", action="store_true", help="also test full answers (slower)")
    args = ap.parse_args(argv)
    a = Assistant()
    path = Path(args.file)
    if args.command == "make":
        items = make_set(a, args.n)
        path.write_text("\n".join(json.dumps(i) for i in items), encoding="utf-8")
        print(f"Saved {len(items)} questions to {path}")
        return
    items = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    report = run(a, items, args.answers)
    for name, val in report.items():
        if isinstance(val, dict):
            print(f"{name:16s} " + "  ".join(f"{k}={v:.2f}" for k, v in val.items()))
        else:
            print(f"{name:16s} {val}")


if __name__ == "__main__":
    main()
