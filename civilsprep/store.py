"""Local index: SQLite (with FTS5 keyword search) plus embedding vectors.

Retrieval is hybrid: BM25 keyword search and cosine vector search are
merged with reciprocal rank fusion, which handles both exact terms
("Article 356") and paraphrased questions well.
"""
from __future__ import annotations

import re
import sqlite3
import threading
import time
from pathlib import Path

import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    path TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    sections INTEGER NOT NULL,
    chunks INTEGER NOT NULL,
    added_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page INTEGER,
    ord INTEGER NOT NULL,
    text TEXT NOT NULL,
    heading TEXT NOT NULL DEFAULT '',
    emb BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_doc ON chunks(doc_id);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, tokenize='porter unicode61');
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""

_WORD = re.compile(r"[\w]+", re.UNICODE)


class Store:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript(SCHEMA)
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(chunks)")}
        if "heading" not in cols:  # upgrade an index made by v0.1
            self.db.execute("ALTER TABLE chunks ADD COLUMN heading TEXT NOT NULL DEFAULT ''")
        self._matrix: np.ndarray | None = None
        self._ids: np.ndarray | None = None

    # -- meta ------------------------------------------------------------
    def get_meta(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def set_meta(self, key: str, value: str) -> None:
        with self._lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, value))

    # -- documents -------------------------------------------------------
    def documents(self) -> list[dict]:
        rows = self.db.execute(
            "SELECT id, path, name, sections, chunks, added_at FROM documents ORDER BY name COLLATE NOCASE"
        ).fetchall()
        return [dict(zip(("id", "path", "name", "sections", "chunks", "added_at"), r)) for r in rows]

    def document(self, doc_id: int) -> dict | None:
        return next((d for d in self.documents() if d["id"] == doc_id), None)

    def fingerprints(self) -> dict[str, str]:
        return dict(self.db.execute("SELECT path, fingerprint FROM documents").fetchall())

    def remove_document(self, path: str) -> None:
        with self._lock, self.db:
            row = self.db.execute("SELECT id FROM documents WHERE path=?", (path,)).fetchone()
            if not row:
                return
            self.db.execute(
                "DELETE FROM chunks_fts WHERE rowid IN (SELECT id FROM chunks WHERE doc_id=?)", (row[0],)
            )
            self.db.execute("DELETE FROM chunks WHERE doc_id=?", (row[0],))
            self.db.execute("DELETE FROM documents WHERE id=?", (row[0],))
        self._matrix = None

    def clear(self) -> None:
        with self._lock, self.db:
            self.db.execute("DELETE FROM chunks_fts")
            self.db.execute("DELETE FROM chunks")
            self.db.execute("DELETE FROM documents")
        self._matrix = None

    def add_document(self, path: str, name: str, fingerprint: str, sections: int,
                     chunks: list[tuple], embeddings: list[list[float]]) -> int:
        self.remove_document(path)
        with self._lock, self.db:
            cur = self.db.execute(
                "INSERT INTO documents (path, name, fingerprint, sections, chunks, added_at) VALUES (?,?,?,?,?,?)",
                (path, name, fingerprint, sections, len(chunks), time.time()),
            )
            doc_id = cur.lastrowid
            for row, vec in zip(chunks, embeddings):
                page, order, text = row[:3]
                heading = row[3] if len(row) > 3 else ""
                arr = np.asarray(vec, dtype=np.float32)
                arr /= (np.linalg.norm(arr) or 1.0)
                c = self.db.execute(
                    "INSERT INTO chunks (doc_id, page, ord, text, heading, emb) VALUES (?,?,?,?,?,?)",
                    (doc_id, page, order, text, heading, arr.tobytes()),
                )
                self.db.execute("INSERT INTO chunks_fts (rowid, text) VALUES (?, ?)",
                                (c.lastrowid, f"{heading}\n{text}" if heading else text))
        self._matrix = None
        return doc_id

    def doc_chunks(self, doc_id: int) -> list[dict]:
        rows = self.db.execute(
            "SELECT c.id, c.page, c.text, d.name, d.id, c.heading FROM chunks c JOIN documents d ON d.id=c.doc_id "
            "WHERE c.doc_id=? ORDER BY c.ord", (doc_id,)
        ).fetchall()
        return [_row(r) for r in rows]

    # -- search ----------------------------------------------------------
    def _load_matrix(self) -> None:
        if self._matrix is not None:
            return
        rows = self.db.execute("SELECT id, emb FROM chunks").fetchall()
        if not rows:
            self._ids, self._matrix = np.zeros(0, dtype=np.int64), np.zeros((0, 1), dtype=np.float32)
            return
        self._ids = np.array([r[0] for r in rows], dtype=np.int64)
        self._matrix = np.vstack([np.frombuffer(r[1], dtype=np.float32) for r in rows])

    def vector_search(self, query_vec: list[float], k: int, doc_id: int | None = None) -> list[int]:
        with self._lock:
            self._load_matrix()
            if self._matrix is None or len(self._ids) == 0:
                return []
            q = np.asarray(query_vec, dtype=np.float32)
            if q.shape[0] != self._matrix.shape[1]:
                raise ValueError("The embedding model changed. Please rebuild the library index.")
            q /= (np.linalg.norm(q) or 1.0)
            scores = self._matrix @ q
            ids = self._ids
            if doc_id is not None:
                allowed = {r[0] for r in self.db.execute("SELECT id FROM chunks WHERE doc_id=?", (doc_id,))}
                mask = np.isin(ids, list(allowed))
                ids, scores = ids[mask], scores[mask]
            order = np.argsort(-scores)[:k]
            return [int(ids[i]) for i in order]

    def keyword_search(self, query: str, k: int, doc_id: int | None = None) -> list[int]:
        words = [w for w in _WORD.findall(query.lower()) if len(w) > 1]
        if not words:
            return []
        match = " OR ".join(f'"{w}"' for w in words[:30])
        sql = "SELECT f.rowid FROM chunks_fts f JOIN chunks c ON c.id=f.rowid WHERE chunks_fts MATCH ?"
        args: list = [match]
        if doc_id is not None:
            sql += " AND c.doc_id=?"
            args.append(doc_id)
        sql += " ORDER BY bm25(chunks_fts) LIMIT ?"
        args.append(k)
        try:
            return [r[0] for r in self.db.execute(sql, args)]
        except sqlite3.OperationalError:
            return []

    def hybrid_search(self, queries: list[tuple[str, list[float]]] | str, query_vec=None, k: int = 6,
                      doc_id: int | None = None) -> list[dict]:
        """Reciprocal rank fusion of keyword and vector results, for one or more query variants."""
        if isinstance(queries, str):
            queries = [(queries, query_vec)]
        pool = max(k * 4, 20)
        ranked: dict[int, float] = {}
        for text, vec in queries:
            for ranking in (self.vector_search(vec, pool, doc_id), self.keyword_search(text, pool, doc_id)):
                for rank, cid in enumerate(ranking):
                    ranked[cid] = ranked.get(cid, 0.0) + 1.0 / (60 + rank)
        best = sorted(ranked, key=ranked.get, reverse=True)[:k]
        return self.get_chunks(best)

    def get_chunks(self, ids: list[int]) -> list[dict]:
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        rows = self.db.execute(
            f"SELECT c.id, c.page, c.text, d.name, d.id, c.heading FROM chunks c JOIN documents d ON d.id=c.doc_id "
            f"WHERE c.id IN ({marks})", ids
        ).fetchall()
        by_id = {r[0]: _row(r) for r in rows}
        return [by_id[i] for i in ids if i in by_id]

    def stats(self) -> dict:
        docs = self.db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        chunks = self.db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        return {"documents": docs, "chunks": chunks}


def _row(r) -> dict:
    return {"chunk_id": r[0], "page": r[1], "text": r[2], "doc_name": r[3], "doc_id": r[4],
            "heading": r[5] if len(r) > 5 else ""}
