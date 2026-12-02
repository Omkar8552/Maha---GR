"""
GR Sarthi – FAISS Vector Indexer with persistence and incremental ID mapping.

Uses IndexIDMap2(IndexFlatIP) for cosine similarity with L2-normalized vectors.
Supports add_with_ids, remove_ids, persistence, and chunk UUID mapping.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import faiss
import numpy as np

from app.core.config import settings

logger = logging.getLogger("gr_sarthi.indexer")


class FAISSIndexer:
    """FAISS vector index manager supporting incremental addition and persistence."""

    def __init__(
        self,
        dimension: int = settings.embedding_dimension,
        index_path: str = settings.faiss_index_path,
        id_map_path: str = settings.faiss_id_map_path,
    ):
        self.dimension = dimension
        self.index_path = index_path
        self.id_map_path = id_map_path
        self.index: Optional[faiss.IndexIDMap2] = None
        # Mapping: faiss_int_id (as str in JSON) -> chunk_uuid
        self.id_to_chunk_uuid: Dict[int, str] = {}
        self.chunk_uuid_to_id: Dict[str, int] = {}
        self._next_id: int = 1

    @property
    def total_vectors(self) -> int:
        if self.index is None:
            return 0
        return self.index.ntotal

    def load_or_create(self) -> None:
        """Load an existing FAISS index from disk or create an empty one."""
        index_file = Path(f"{self.index_path}.bin")
        map_file = Path(self.id_map_path)

        if index_file.exists() and map_file.exists():
            try:
                logger.info(f"Loading FAISS index from {index_file}")
                self.index = faiss.read_index(str(index_file))
                with open(map_file, "r", encoding="utf-8") as f:
                    raw_map = json.load(f)
                    self.id_to_chunk_uuid = {int(k): v for k, v in raw_map.get("id_to_uuid", {}).items()}
                    self.chunk_uuid_to_id = {v: int(k) for k, v in self.id_to_chunk_uuid.items()}
                    self._next_id = raw_map.get("next_id", max(self.id_to_chunk_uuid.keys(), default=0) + 1)
                logger.info(f"Loaded index with {self.index.ntotal} vectors.")
                return
            except Exception as e:
                logger.error(f"Failed to load existing FAISS index: {e}. Creating new index.")

        # Create new index
        base_index = faiss.IndexFlatIP(self.dimension)
        self.index = faiss.IndexIDMap2(base_index)
        self.id_to_chunk_uuid = {}
        self.chunk_uuid_to_id = {}
        self._next_id = 1
        logger.info(f"Created new empty FAISS IndexIDMap2(IndexFlatIP({self.dimension})).")

    def save(self) -> None:
        """Persist index and UUID map to disk."""
        if self.index is None:
            return

        index_file = Path(f"{self.index_path}.bin")
        index_file.parent.mkdir(parents=True, exist_ok=True)
        map_file = Path(self.id_map_path)
        map_file.parent.mkdir(parents=True, exist_ok=True)

        faiss.write_index(self.index, str(index_file))
        with open(map_file, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "id_to_uuid": {str(k): v for k, v in self.id_to_chunk_uuid.items()},
                    "next_id": self._next_id,
                },
                f,
                indent=2,
            )
        logger.info(f"Saved FAISS index ({self.index.ntotal} vectors) to {index_file}")

    def add_vectors(self, vectors: np.ndarray, chunk_uuids: List[str]) -> List[int]:
        """
        Add batch of float32 normalized vectors with corresponding chunk UUIDs.
        Returns the assigned integer FAISS IDs.
        """
        if self.index is None:
            self.load_or_create()

        if len(vectors) == 0:
            return []

        if len(vectors) != len(chunk_uuids):
            raise ValueError("Number of vectors must match number of chunk UUIDs")

        num_items = len(vectors)
        assigned_ids = list(range(self._next_id, self._next_id + num_items))
        self._next_id += num_items

        ids_array = np.array(assigned_ids, dtype=np.int64)
        vectors = np.ascontiguousarray(vectors, dtype=np.float32)

        self.index.add_with_ids(vectors, ids_array)

        for faiss_id, chunk_uuid in zip(assigned_ids, chunk_uuids):
            self.id_to_chunk_uuid[faiss_id] = chunk_uuid
            self.chunk_uuid_to_id[chunk_uuid] = faiss_id

        self.save()
        return assigned_ids

    def remove_by_chunk_uuids(self, chunk_uuids: List[str]) -> int:
        """Remove vectors associated with specified chunk UUIDs."""
        if self.index is None or not chunk_uuids:
            return 0

        ids_to_remove = [self.chunk_uuid_to_id[uid] for uid in chunk_uuids if uid in self.chunk_uuid_to_id]
        if not ids_to_remove:
            return 0

        ids_array = np.array(ids_to_remove, dtype=np.int64)
        count = self.index.remove_ids(ids_array)

        for faiss_id in ids_to_remove:
            chunk_uuid = self.id_to_chunk_uuid.pop(faiss_id, None)
            if chunk_uuid:
                self.chunk_uuid_to_id.pop(chunk_uuid, None)

        self.save()
        logger.info(f"Removed {count} vectors from FAISS index.")
        return count

    def search(self, query_vector: np.ndarray, top_k: int = 10) -> List[Tuple[str, float, int]]:
        """
        Search for most similar vectors.
        query_vector: shape (d,) or (1, d), normalized float32
        Returns list of tuples: (chunk_uuid, cosine_similarity_score, faiss_id)
        """
        if self.index is None or self.index.ntotal == 0:
            return []

        if query_vector.ndim == 1:
            query_vector = query_vector.reshape(1, -1)

        query_vector = np.ascontiguousarray(query_vector, dtype=np.float32)
        k = min(top_k, self.index.ntotal)

        distances, indices = self.index.search(query_vector, k)

        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx == -1:
                continue
            chunk_uuid = self.id_to_chunk_uuid.get(int(idx))
            if chunk_uuid:
                results.append((chunk_uuid, float(dist), int(idx)))

        return results
