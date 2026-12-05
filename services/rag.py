from collections import Counter
from math import sqrt
import re

import numpy as np

from models.schemas import EMBEDDING_DIM
from services.embeddings import EmbeddingUnavailableError, embed_texts

try:
    import faiss
except (ImportError, OSError):
    faiss = None


class VectorIndex:
    def __init__(self, ids: list[str], texts: list[str], vectors: np.ndarray | None) -> None:
        self._ids = ids.copy()
        self._texts = texts.copy()
        self._vectors = vectors
        self.lexical_fallback = bool(ids) and vectors is None
        self._faiss = faiss.IndexFlatIP(EMBEDDING_DIM) if faiss is not None and ids and vectors is not None else None
        if self._faiss is not None:
            self._faiss.add(vectors)

    @classmethod
    def build(cls, ids: list[str], texts: list[str]) -> "VectorIndex":
        if len(ids) != len(texts):
            raise ValueError("IDs and texts must have the same length")
        if len(set(ids)) != len(ids):
            raise ValueError("Vector index IDs must be unique")
        vectors = None
        if ids:
            try:
                vectors = np.ascontiguousarray(embed_texts(texts), dtype=np.float32)
            except EmbeddingUnavailableError:
                pass
        return cls(ids, texts, vectors)

    def query(self, query_text: str, top_k: int) -> list[tuple[str, float]]:
        if not self._ids or top_k <= 0:
            return []
        if self._vectors is not None and not self.lexical_fallback:
            try:
                vector = np.ascontiguousarray(embed_texts([query_text]), dtype=np.float32)
            except EmbeddingUnavailableError:
                self.lexical_fallback = True
        if self.lexical_fallback:
            query = _tokens(query_text)
            scores = np.array([_term_cosine(query, _tokens(text)) for text in self._texts])
        elif self._faiss is not None:
            # With a small exact index, retrieve all scores to break ties by input order.
            distances, positions = self._faiss.search(vector, len(self._ids))
            scores = np.empty(len(self._ids), dtype=np.float32)
            scores[positions[0]] = distances[0]
        else:
            scores = self._vectors @ vector[0]
        indices = np.argsort(-scores, kind="stable")[:top_k]
        return [(self._ids[i], float(scores[i])) for i in indices]


def _tokens(text: str) -> Counter[str]:
    return Counter(re.findall(r"[^\W_]+", text.casefold()))


def _term_cosine(left: Counter[str], right: Counter[str]) -> float:
    norm = sqrt(sum(count * count for count in left.values()) * sum(count * count for count in right.values()))
    return sum(count * right[word] for word, count in left.items()) / norm if norm else 0.0
