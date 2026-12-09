"""
Embedder Interface & Implementations (Spec 04 §7.1, Spec 05V A2)
===================================================

Provides unified interface for document and query vector embeddings:
- Default: FastEmbedder using ONNX 'BAAI/bge-small-en-v1.5' (384 dimensions, ~80 MB RAM).
- LocalEmbedder: sentence-transformers fallback if configured.
- HostedEmbedder: Lightweight deterministic fallback for mock/hosted testing.
- Lazy singleton loading strictly in worker process to respect memory budget.
"""

import os
import math
import logging
from typing import List, Optional

logger = logging.getLogger("maileo.context.embedder")

EMBEDDER_BACKEND = (os.getenv("EMBEDDER_BACKEND") or "fastembed")
EMBEDDING_MODEL_NAME = (os.getenv("EMBEDDING_MODEL_NAME") or "BAAI/bge-small-en-v1.5")
EMBEDDING_DIM = 384


def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    """Computes cosine similarity between two numeric vectors."""
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for a, b in zip(v1, v2):
        dot += a * b
        norm_a += a * a
        norm_b += b * b
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))


class BaseEmbedder:
    model_name: str = "base"
    dimension: int = EMBEDDING_DIM

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        raise NotImplementedError

    def embed_query(self, text: str) -> List[float]:
        raise NotImplementedError


class FastEmbedder(BaseEmbedder):
    """Local ONNX FastEmbed running BAAI/bge-small-en-v1.5 (384 dimensions, CPU-optimized)."""

    def __init__(self, model_name: str = EMBEDDING_MODEL_NAME):
        self.model_name = model_name
        self.dimension = EMBEDDING_DIM
        self._model = None

    def _ensure_model(self):
        if self._model is None:
            try:
                from fastembed import TextEmbedding
                logger.info(f"Loading local ONNX FastEmbed model: {self.model_name}")
                self._model = TextEmbedding(model_name=self.model_name)
            except Exception as e:
                logger.error(f"Failed to load FastEmbed model: {e}")
                raise e
        return self._model

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        model = self._ensure_model()
        vectors = list(model.embed(texts))
        return [v.tolist() for v in vectors]

    def embed_query(self, text: str) -> List[float]:
        if not text:
            return [0.0] * self.dimension
        model = self._ensure_model()
        vectors = list(model.embed([text]))
        return vectors[0].tolist()


class LocalEmbedder(BaseEmbedder):
    """Local SentenceTransformer embedder running CPU-optimized all-MiniLM-L6-v2."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model_name = model_name
        self._model = None

    def _ensure_model(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                logger.info(f"Loading local embedding model: {self.model_name}")
                self._model = SentenceTransformer(self.model_name)
            except Exception as e:
                logger.error(f"Failed to load local SentenceTransformer: {e}")
                raise e
        return self._model

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        model = self._ensure_model()
        vectors = model.encode(texts, batch_size=32, show_progress_bar=False)
        return [v.tolist() for v in vectors]

    def embed_query(self, text: str) -> List[float]:
        if not text:
            return [0.0] * self.dimension
        model = self._ensure_model()
        vector = model.encode(text, show_progress_bar=False)
        return vector.tolist()


class HostedEmbedder(BaseEmbedder):
    """Deterministic fallback / hosted embedder for lightweight environments."""

    def __init__(self, model_name: str = "mock-hosted-v1"):
        self.model_name = model_name
        self.dimension = EMBEDDING_DIM

    def _hash_vector(self, text: str) -> List[float]:
        import hashlib
        h = hashlib.sha256(text.encode("utf-8")).digest()
        vec = []
        for i in range(self.dimension):
            byte_val = h[i % len(h)]
            vec.append((byte_val / 127.5) - 1.0)
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._hash_vector(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._hash_vector(text)


_singleton_embedder: Optional[BaseEmbedder] = None


def get_embedder() -> BaseEmbedder:
    """Returns the singleton embedder instance based on EMBEDDER_BACKEND."""
    global _singleton_embedder
    if _singleton_embedder is None:
        backend = (os.getenv("EMBEDDER_BACKEND") or "fastembed").lower()
        if backend == "hosted":
            _singleton_embedder = HostedEmbedder()
        elif backend in ("fastembed", "local"):
            try:
                _singleton_embedder = FastEmbedder()
            except Exception as e:
                logger.warning(f"Could not initialize FastEmbedder ({e}), falling back to HostedEmbedder.")
                _singleton_embedder = HostedEmbedder()
        else:
            try:
                _singleton_embedder = LocalEmbedder()
            except Exception as e:
                logger.warning(f"Could not initialize LocalEmbedder ({e}), falling back to HostedEmbedder.")
                _singleton_embedder = HostedEmbedder()
    return _singleton_embedder
