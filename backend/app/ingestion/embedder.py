"""
GR Sarthi – Multilingual embedding generation using SentenceTransformer.
Default model: paraphrase-multilingual-MiniLM-L12-v2 (384 dimensions)
"""

from __future__ import annotations

import logging
from typing import List, Union
import numpy as np

from app.core.config import settings

logger = logging.getLogger("gr_sarthi.embedder")


class MultilingualEmbedder:
    """Generate dense vector embeddings for Marathi, Hindi, and English text."""

    def __init__(self, model_name: str = settings.embedding_model):
        self.model_name = model_name
        self._model = None

    @property
    def model(self):
        if self._model is None:
            from app.core.dependencies import get_embedding_model
            self._model = get_embedding_model()
        return self._model

    def embed_texts(self, texts: List[str], batch_size: int = 32) -> np.ndarray:
        """
        Compute normalized dense embeddings for a list of texts.
        Returns a float32 numpy array of shape (N, embedding_dimension).
        Vectors are L2-normalized so inner product equals cosine similarity.
        """
        if not texts:
            return np.empty((0, settings.embedding_dimension), dtype=np.float32)

        try:
            embeddings = self.model.encode(
                texts,
                batch_size=batch_size,
                show_progress_bar=False,
                normalize_embeddings=True,
                convert_to_numpy=True,
            )
            return embeddings.astype(np.float32)
        except Exception as e:
            logger.error(f"Failed to generate embeddings: {e}")
            raise

    def embed_query(self, query: str) -> np.ndarray:
        """
        Embed a single search query string.
        Returns normalized 1D numpy array of shape (embedding_dimension,).
        """
        embeddings = self.embed_texts([query])
        return embeddings[0]
