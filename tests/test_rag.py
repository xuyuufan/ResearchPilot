import numpy as np

from models.schemas import EMBEDDING_DIM
from services import embeddings, rag


def _vectors(texts):
    matrix = np.zeros((len(texts), EMBEDDING_DIM), dtype=np.float32)
    for row, text in enumerate(texts):
        matrix[row, :2] = {"first": (1, 0), "next": (0.6, 0.8), "last": (-1, 0)}[text]
    return matrix


def test_faiss_and_numpy_rank_the_same_way(monkeypatch):
    monkeypatch.setattr(rag, "embed_texts", _vectors)
    sources = ["last", "next", "first"]
    preferred = rag.VectorIndex.build(sources, sources).query("first", 3)
    monkeypatch.setattr(rag, "faiss", None)
    fallback = rag.VectorIndex.build(sources, sources).query("first", 3)
    assert [pid for pid, _ in preferred] == [pid for pid, _ in fallback] == ["first", "next", "last"]
    assert np.allclose([score for _, score in preferred], [score for _, score in fallback])


def test_empty_index_avoids_model_loading(monkeypatch):
    def unavailable(*args):
        raise AssertionError("an empty index should never initialize embeddings")

    monkeypatch.setattr(rag, "embed_texts", unavailable)
    assert rag.VectorIndex.build([], []).query("query", 8) == []
    assert embeddings.embed_texts([]).shape == (0, EMBEDDING_DIM)


def test_semantic_cold_start_can_fall_back_to_lexical(monkeypatch):
    def unavailable(*args):
        raise embeddings.EmbeddingUnavailableError("Model weights unavailable")

    monkeypatch.setattr(rag, "embed_texts", unavailable)
    index = rag.VectorIndex.build(["1", "2"], ["a green field", "adaptive retrieval techniques"])
    assert index.lexical_fallback
    assert [pid for pid, _ in index.query("adaptive retrieval", 2)] == ["2", "1"]
