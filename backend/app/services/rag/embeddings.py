import asyncio
import math
import os
from pathlib import Path


class EmbeddingUnavailable(RuntimeError):
    pass


class BgeM3:
    """Lazy local BGE-M3. Loading never downloads weights or sends text off-device."""

    DEFAULT_MODEL_ID = "BAAI/bge-m3"
    PINNED_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"

    def __init__(self, model_name=DEFAULT_MODEL_ID, dimension=1024, device="auto",
                 model_path=None):
        if device not in {"auto", "cpu", "cuda"}:
            raise ValueError("Embedding device must be auto, cpu or cuda")
        self.model_name, self.dimension, self.device = model_name, dimension, device
        self.model_path = Path(model_path or os.getenv("BGE_M3_MODEL_PATH") or self.default_model_path())
        self._model = None

    @classmethod
    def default_model_path(cls):
        workspace = Path(__file__).resolve().parents[4]
        return workspace / ".models" / f"bge-m3-{cls.PINNED_REVISION}"

    @classmethod
    def version_for(cls, model_name):
        if model_name == cls.DEFAULT_MODEL_ID:
            return f"{model_name}@{cls.PINNED_REVISION}"
        return model_name

    @property
    def model_version(self):
        return self.version_for(self.model_name)

    def _execution_device(self):
        try:
            import torch
        except Exception as error:
            raise EmbeddingUnavailable("Install the optional local embedding dependencies") from error
        if self.device == "cpu":
            return "cpu"
        available = bool(torch.cuda.is_available())
        if self.device == "cuda" and not available:
            raise EmbeddingUnavailable("CUDA was requested but is unavailable")
        return "cuda" if available else "cpu"

    def _load(self):
        if self._model is not None:
            return self._model
        if not self.model_path.is_dir() or not (self.model_path / "modules.json").is_file():
            raise EmbeddingUnavailable(
                "BGE-M3 weights are missing; download the pinned model to the configured local path"
            )
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(str(self.model_path), device=self._execution_device(),
                                              local_files_only=True, trust_remote_code=False)
        except Exception as error:
            raise EmbeddingUnavailable("Local embedding model is unavailable") from error
        return self._model

    async def embed(self, texts):
        import numpy as np
        if not texts or len(texts) > 64 or any(not text or len(text) > 12000 for text in texts):
            raise ValueError("Embedding batch must contain 1–64 bounded nonempty texts")
        vectors = await asyncio.to_thread(
            lambda: self._load().encode(texts, normalize_embeddings=True, convert_to_numpy=True,
                                        batch_size=8, show_progress_bar=False)
        )
        result = np.asarray(vectors, dtype=np.float32)
        if result.shape != (len(texts), self.dimension) or not np.isfinite(result).all():
            raise EmbeddingUnavailable("Embedding model returned invalid vectors")
        norms = np.linalg.norm(result, axis=1)
        if np.any(norms < 1e-8) or not np.allclose(norms, 1.0, atol=1e-3):
            raise EmbeddingUnavailable("Embedding vectors are not normalized")
        return result.tolist()


def validate_vector(vector, dimension=1024):
    import numpy as np
    result = np.asarray(vector, dtype=np.float32)
    if result.shape != (dimension,) or not np.isfinite(result).all():
        raise ValueError("Invalid embedding vector")
    norm = float(np.linalg.norm(result))
    if not math.isfinite(norm) or abs(norm - 1) > 1e-3:
        raise ValueError("Embedding vector must be normalized")
    return result
