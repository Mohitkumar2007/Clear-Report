"""Verify local BGE-M3 dimension and normalization with synthetic sentences."""

import argparse
import asyncio
import json

import numpy as np

from app.services.rag.embeddings import BgeM3, EmbeddingUnavailable


async def run(device="auto", model_path=None):
    model = BgeM3(device=device, model_path=model_path)
    texts = [
        "Synthetic lab result: 5.2 mmol/L.",
        "ಕೃತಕ ಪ್ರಯೋಗಾಲಯ ಫಲಿತಾಂಶ: 5.2 mmol/L.",
        "काल्पनिक प्रयोगशाला परिणाम: 5.2 mmol/L.",
    ]
    vectors = np.asarray(await model.embed(texts), dtype=np.float32)
    norms = np.linalg.norm(vectors, axis=1)
    if vectors.shape != (3, 1024) or not np.allclose(norms, 1.0, atol=1e-3):
        raise RuntimeError("BGE-M3 smoke verification failed")
    return {"model_id": model.model_name, "model_version": model.model_version,
            "device": model._execution_device(), "shape": list(vectors.shape),
            "normalized": True, "synthetic_only": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    parser.add_argument("--model-path")
    args = parser.parse_args()
    try:
        print(json.dumps(asyncio.run(run(args.device, args.model_path)), indent=2))
    except EmbeddingUnavailable as error:
        parser.exit(2, f"BGE-M3 smoke test unavailable: {error}\n")


if __name__ == "__main__":
    main()
