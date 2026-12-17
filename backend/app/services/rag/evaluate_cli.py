"""Run Phase 3 retrieval evaluation using local BGE-M3 if it is installed."""

import argparse
import json
import time
from pathlib import Path

from app.services.rag.embeddings import BgeM3, EmbeddingUnavailable
from app.services.rag.evaluation import evaluate_retrieval

ROOT = Path(__file__).resolve().parents[4]
DATASET_PATH = ROOT / "evaluation" / "phase3_synthetic.json"


async def _real_vectors(dataset, model):
    start = time.perf_counter()
    query_vectors = {}
    chunk_vectors = {}
    for offset in range(0, len(dataset["queries"]), 64):
        batch = dataset["queries"][offset:offset + 64]
        encoded = await model.embed([query["query"] for query in batch])
        query_vectors.update({query["id"]: vector for query, vector in zip(batch, encoded, strict=True)})
    for offset in range(0, len(dataset["chunks"]), 64):
        batch = dataset["chunks"][offset:offset + 64]
        encoded = await model.embed([chunk["text"] for chunk in batch])
        chunk_vectors.update({chunk["id"]: vector for chunk, vector in zip(batch, encoded, strict=True)})
    return {"queries": query_vectors, "chunks": chunk_vectors}, (time.perf_counter() - start) * 1000


async def run(dataset_path=DATASET_PATH, require_bge=False):
    dataset = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    output = {"dataset_id": dataset["dataset_id"], "synthetic_only": dataset["synthetic_only"]}
    output["lexical-only"] = evaluate_retrieval(dataset, strategy="lexical-only")
    try:
        model = BgeM3()
        vectors, embedding_ms = await _real_vectors(dataset, model)
    except (EmbeddingUnavailable, ImportError) as error:
        output["vector-only"] = {"status": "unavailable", "reason": str(error)}
        output["hybrid"] = {"status": "unavailable", "reason": str(error)}
        if require_bge:
            raise SystemExit("BGE-M3 unavailable; install dependencies and download pinned weights") from error
        return output
    output["embedding_model"] = model.model_version
    output["embedding_dimension"] = model.dimension
    output["embedding_device"] = model._execution_device()
    output["embedding_generation_latency_ms"] = embedding_ms
    output["vector-only"] = evaluate_retrieval(
        dataset, strategy="vector-only", vectors=vectors, vector_model=model.model_version,
    )
    output["hybrid"] = evaluate_retrieval(
        dataset, strategy="hybrid", vectors=vectors, vector_model=model.model_version,
    )
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-bge", action="store_true",
                        help="fail if actual local BGE-M3 embeddings are unavailable")
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    args = parser.parse_args()
    import asyncio
    print(json.dumps(asyncio.run(run(args.dataset, args.require_bge)), indent=2))


if __name__ == "__main__":
    main()
