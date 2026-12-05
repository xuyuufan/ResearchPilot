from functools import lru_cache
import os
from pathlib import Path
import tempfile
from threading import Lock

import numpy as np

from models.schemas import EMBEDDING_BATCH_SIZE, EMBEDDING_DIM, EMBEDDING_MODEL_NAME

_MODEL_LOCK = Lock()
_INFERENCE_LOCK = Lock()


class EmbeddingUnavailableError(RuntimeError):
    """The local embedding model could not start or run."""


def _cache_directory() -> Path:
    fallback = Path(tempfile.gettempdir()) / "researchpilot-fastembed"
    preferred = Path(os.environ["FASTEMBED_CACHE_PATH"]).expanduser() if os.environ.get(
        "FASTEMBED_CACHE_PATH"
    ) else fallback
    for location in dict.fromkeys((preferred, fallback)):
        try:
            location.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=location):
                pass
        except OSError:
            continue
        return location
    raise OSError("No writable FastEmbed cache directory")


@lru_cache(maxsize=1)
def _load_embedding_model() -> object:
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=EMBEDDING_MODEL_NAME, cache_dir=str(_cache_directory()),
                         threads=1, providers=["CPUExecutionProvider"])


def get_embedding_model() -> object:
    with _MODEL_LOCK:
        return _load_embedding_model()


def embed_texts(texts: list[str]) -> np.ndarray:
    if not texts:
        return np.empty((0, EMBEDDING_DIM), dtype=np.float32)
    try:
        model = get_embedding_model()
        with _INFERENCE_LOCK:
            vectors = np.asarray(list(model.embed(texts, batch_size=EMBEDDING_BATCH_SIZE, parallel=None)),
                                 dtype=np.float32)
    except Exception as exc:
        # FastEmbed can raise model download, cache, tokenizer, or ONNX initialization errors.
        raise EmbeddingUnavailableError("The semantic embedding model is unavailable") from exc
    if vectors.shape != (len(texts), EMBEDDING_DIM) or not np.isfinite(vectors).all():
        raise EmbeddingUnavailableError("Invalid embedding shape or non-finite vector")
    norms = np.linalg.norm(vectors.astype(np.float64), axis=1, keepdims=True)
    np.divide(vectors, norms, out=vectors, where=norms > 0)
    return vectors
