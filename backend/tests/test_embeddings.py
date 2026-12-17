import sys
from types import ModuleType

import numpy as np
import pytest

from app.services.rag.embeddings import BgeM3, EmbeddingUnavailable


def test_missing_bge_weights_fail_gracefully_without_remote_fallback(tmp_path):
    model = BgeM3(model_path=tmp_path / "missing")
    with pytest.raises(EmbeddingUnavailable, match="weights are missing"):
        model._load()


def test_model_metadata_is_pinned_to_immutable_hub_revision():
    model = BgeM3()
    assert model.model_version == (
        "BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181"
    )


@pytest.mark.parametrize(("device", "cuda_available", "expected"), [
    ("auto", False, "cpu"), ("auto", True, "cuda"), ("cpu", True, "cpu"),
    ("cuda", True, "cuda"),
])
def test_bge_device_selection(device, cuda_available, expected, monkeypatch):
    torch = ModuleType("torch")
    torch.cuda = type("Cuda", (), {"is_available": staticmethod(lambda: cuda_available)})()
    monkeypatch.setitem(sys.modules, "torch", torch)
    assert BgeM3(device=device)._execution_device() == expected


def test_explicit_cuda_unavailable_is_reported(tmp_path, monkeypatch):
    torch = ModuleType("torch")
    torch.cuda = type("Cuda", (), {"is_available": staticmethod(lambda: False)})()
    monkeypatch.setitem(sys.modules, "torch", torch)
    model = BgeM3(device="cuda", model_path=tmp_path)
    with pytest.raises(EmbeddingUnavailable, match="CUDA was requested"):
        model._execution_device()


@pytest.mark.asyncio
async def test_local_embedding_contract_returns_normalized_1024_dimensions(tmp_path, monkeypatch):
    (tmp_path / "modules.json").write_text("[]", encoding="utf-8")
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    calls = {}

    class FakeModel:
        def encode(self, texts, **kwargs):
            calls["encode"] = kwargs
            return np.tile(np.eye(1, 1024, 0, dtype=np.float32), (len(texts), 1))

    def create_model(path, **kwargs):
        calls["load"] = (path, kwargs)
        return FakeModel()

    st = ModuleType("sentence_transformers")
    st.SentenceTransformer = create_model
    torch = ModuleType("torch")
    torch.cuda = type("Cuda", (), {"is_available": staticmethod(lambda: False)})()
    monkeypatch.setitem(sys.modules, "sentence_transformers", st)
    monkeypatch.setitem(sys.modules, "torch", torch)

    model = BgeM3(device="auto", model_path=tmp_path)
    vectors = await model.embed(["synthetic English query", "ಕನ್ನಡದ ಕೃತಕ ಪ್ರಶ್ನೆ"])
    assert np.asarray(vectors).shape == (2, 1024)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1)
    assert calls["load"][1] == {"device": "cpu", "local_files_only": True,
                                "trust_remote_code": False}
    assert calls["encode"]["normalize_embeddings"] is True


@pytest.mark.asyncio
async def test_invalid_model_output_dimension_is_reported(tmp_path, monkeypatch):
    (tmp_path / "modules.json").write_text("[]", encoding="utf-8")
    st = ModuleType("sentence_transformers")
    st.SentenceTransformer = lambda *args, **kwargs: type(
        "BadModel", (), {"encode": lambda self, texts, **opts: np.zeros((len(texts), 768))},
    )()
    torch = ModuleType("torch")
    torch.cuda = type("Cuda", (), {"is_available": staticmethod(lambda: False)})()
    monkeypatch.setitem(sys.modules, "sentence_transformers", st)
    monkeypatch.setitem(sys.modules, "torch", torch)
    with pytest.raises(EmbeddingUnavailable, match="invalid vectors"):
        await BgeM3(model_path=tmp_path).embed(["synthetic text"])
