"""Keyword search (BM25), with the same functions as retrieval.Retriever."""

import math
import re
from collections import Counter

K1, B = 1.5, 0.75  # the usual BM25 settings


def words(text):
    return re.findall(r"[a-z0-9]+", text.casefold())


class BM25Retriever:
    def __init__(self):
        self._docs = {}

    def index_document(self, prepared):
        chunks = [c for c in prepared["chunks"]
                  if c["text"].strip() and c.get("source_type") != "diagram_ocr"]
        self._docs[prepared["doc_id"]] = [(c, Counter(words(c["text"]))) for c in chunks]
        return prepared["doc_id"]

    def search(self, question, *, doc_id, index_id, top_k=5):
        docs = self._docs[index_id]
        average = sum(sum(count.values()) for _, count in docs) / len(docs)
        scored = []
        for chunk, count in docs:
            length = sum(count.values())
            score = 0.0
            for word in set(words(question)):
                if word not in count:
                    continue
                having = sum(word in other for _, other in docs)
                rarity = math.log(1 + (len(docs) - having + 0.5) / (having + 0.5))
                score += rarity * count[word] * (K1 + 1) / (
                    count[word] + K1 * (1 - B + B * length / average))
            scored.append({**chunk, "score": score,
                           "source_type": chunk.get("source_type") or "text_layer"})
        scored.sort(key=lambda c: c["score"], reverse=True)
        return scored[:top_k]
