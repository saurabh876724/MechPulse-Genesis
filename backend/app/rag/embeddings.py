"""Local sentence-embedding service (CPU by default, model loaded once)."""

from __future__ import annotations

import threading

from .exceptions import EmbeddingModelError

EXPECTED_DIMENSIONS = 384


class EmbeddingService:
    """Wraps a Sentence Transformers model; one instance is reused per process."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2", device: str = "cpu", backend: str = "onnx") -> None:
        self.model_name = model_name
        self.device = device
        self.backend = backend
        self._model = None
        self._lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def _load(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    try:
                        import torch

                        torch.set_num_threads(2)
                        from sentence_transformers import SentenceTransformer

                        self._model = SentenceTransformer(
                            self.model_name, device=self.device, backend=self.backend
                        )
                    except Exception as error:
                        raise EmbeddingModelError(
                            f"Embedding model {self.model_name!r} could not be loaded: {error}"
                        ) from error
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise EmbeddingModelError("Embedding input must be non-empty text.")
        model = self._load()
        try:
            vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        except Exception as error:
            raise EmbeddingModelError(f"Embedding inference failed: {error}") from error
        result = [[float(value) for value in vector] for vector in vectors]
        for vector in result:
            if len(vector) != EXPECTED_DIMENSIONS:
                raise EmbeddingModelError(
                    f"Unexpected embedding dimension {len(vector)} (expected {EXPECTED_DIMENSIONS})."
                )
        return result

    def embed_query(self, text: str) -> list[float]:
        return self.embed([text])[0]

    def status(self) -> dict:
        return {"model_name": self.model_name, "device": self.device, "loaded": self.loaded}
