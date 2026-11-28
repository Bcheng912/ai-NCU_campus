"""Lightweight RAG retriever for Traditional Chinese text.

Uses character-bigram TF-IDF + cosine similarity plus a keyword boost.
No external services or embedding model is needed, so it runs offline and
its scores are explainable in a demo. It can be swapped for an embedding
index later without changing the tool interface.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

# Bigrams that appear in almost every question and carry no topic signal.
STOP_BIGRAMS = {
    "申請", "辦理", "怎麼", "什麼", "如何", "請問", "我要", "我想", "想要", "哪裡",
    "可以", "需要", "應該", "該怎", "麼辦", "怎樣", "一下", "知道", "告訴", "學校",
    "中大", "中央", "央大", "大學", "的地", "地方", "在哪", "哪個", "要怎", "一個",
}

_CJK = re.compile(r"[一-鿿]+")
_WORD = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    text = text.lower()
    tokens: list[str] = []
    for run in _CJK.findall(text):
        if len(run) == 1:
            tokens.append(run)
        for i in range(len(run) - 1):
            bg = run[i : i + 2]
            if bg not in STOP_BIGRAMS:
                tokens.append(bg)
    tokens.extend(_WORD.findall(text))
    return tokens


class Retriever:
    MIN_SCORE = 0.15

    def __init__(self, documents: list[dict[str, Any]]):
        self.documents = documents
        self._doc_vectors: list[dict[str, float]] = []
        texts = [self._doc_text(d) for d in documents]
        tokenized = [tokenize(t) for t in texts]
        df: Counter[str] = Counter()
        for toks in tokenized:
            df.update(set(toks))
        n = len(documents)
        self._idf = {t: math.log((n + 1) / (c + 1)) + 1.0 for t, c in df.items()}
        for toks in tokenized:
            self._doc_vectors.append(self._vector(Counter(toks)))

    @staticmethod
    def _doc_text(doc: dict[str, Any]) -> str:
        # Repeat high-signal fields so they weigh more than body text.
        parts = [doc.get("title", "")] * 2
        parts += [doc.get("service", "")] * 2
        parts += [" ".join(doc.get("keywords", []))] * 3
        parts.append(doc.get("content", ""))
        return " ".join(parts)

    def _vector(self, counts: Counter[str]) -> dict[str, float]:
        vec = {t: (1 + math.log(c)) * self._idf.get(t, 1.0) for t, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    def search(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        q_tokens = tokenize(query)
        q_vec = self._vector(Counter(q_tokens)) if q_tokens else {}
        q_lower = query.lower()
        scored = []
        for doc, d_vec in zip(self.documents, self._doc_vectors):
            cosine = sum(w * d_vec.get(t, 0.0) for t, w in q_vec.items())
            keyword_hits = [k for k in doc.get("keywords", []) if k.lower() in q_lower]
            boost = min(0.45, 0.15 * len(keyword_hits))
            score = cosine + boost
            if score >= self.MIN_SCORE and (keyword_hits or cosine >= 0.25):
                scored.append((score, doc, keyword_hits))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {"doc": doc, "score": round(score, 3), "keyword_hits": hits}
            for score, doc, hits in scored[:top_k]
        ]
