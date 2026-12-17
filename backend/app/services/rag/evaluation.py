import hashlib
import math
import re
import time

import numpy as np

from app.services.rag.embeddings import validate_vector
from app.services.rag.retrieval import hybrid_retrieve, lexical_score

TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


def fixture_vector(text, dimension=1024):
    """Deterministic test-only vectors; never use as a medical embedding model."""
    vector = np.zeros(dimension, dtype=np.float32)
    for token in TOKEN.findall(text.casefold()):
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        slot = int.from_bytes(digest[:4], "big") % dimension
        sign = 1.0 if digest[4] & 1 else -1.0
        vector[slot] += sign
    norm = float(np.linalg.norm(vector))
    if norm:
        vector /= norm
    return vector.tolist()


def _metrics_for(ranked, query, sources, k):
    relevant = set(query.get("relevant_chunk_ids", []))
    visible = ranked[:k]
    hits = sum(item["_id"] in relevant for item in visible)
    precision = hits / min(k, max(1, len(ranked)))
    recall = hits / len(relevant) if relevant else 0.0
    first = next((rank for rank, item in enumerate(visible, 1) if item["_id"] in relevant), None)
    reciprocal_rank = 1 / first if first else 0.0
    dcg = sum(1 / math.log2(rank + 1) for rank, item in enumerate(visible, 1)
              if item["_id"] in relevant)
    ideal_hits = min(len(relevant), len(visible))
    idcg = sum(1 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    ndcg = dcg / idcg if idcg else 0.0

    source_catalog = {source["id"]: source for source in sources
                      if source["patient_id"] == query["patient_id"]}
    pairs = [(item, source_id) for item in visible for source_id in item["source_ids"]]
    valid = sum(source_id in source_catalog
                and source_catalog[source_id]["document_id"] == item["document_id"]
                and source_catalog[source_id]["version"] == item["document_version"]
                and source_catalog[source_id]["page"] == item["page_number"]
                for item, source_id in pairs)
    citation_accuracy = valid / len(pairs) if pairs else (1.0 if not visible else 0.0)
    return {"recall": recall, "precision": precision, "mrr": reciprocal_rank,
            "ndcg": ndcg, "citation_accuracy": citation_accuracy}


def evaluate_retrieval(dataset, k=5, strategy="hybrid", vectors=None,
                       vector_model="BAAI/bge-m3"):
    """Evaluate a synthetic set with lexical, vector, or production-style hybrid ranks.

    `vectors`, when supplied, has `chunks` and `queries` maps keyed by stable ID.
    Real BGE evaluation must pass these vectors; the hash fixture is only used by
    tests when explicitly requested.
    """
    if k < 1 or not dataset.get("synthetic_only"):
        raise ValueError("Evaluation requires a synthetic-only dataset and positive k")
    if strategy not in {"lexical-only", "vector-only", "hybrid"}:
        raise ValueError("Unknown retrieval strategy")
    if strategy != "lexical-only" and vectors is None:
        raise ValueError("Vector and hybrid evaluation require explicit embedding vectors")

    evaluated = []
    latencies = []
    for query in dataset["queries"]:
        scoped = [item for item in dataset["chunks"] if item["patient_id"] == query["patient_id"]]
        candidates = [{
            "_id": item["id"], "document_id": item["document_id"],
            "document_version": item["version"], "page_number": item["page"],
            "source_ids": [item["source_id"]], "text": item["text"],
            "embedding_model": vector_model,
            "embedding": vectors["chunks"][item["id"]] if vectors is not None else None,
        } for item in scoped]
        lexical_order = [item["id"] for item in sorted(
            scoped, key=lambda item: (-lexical_score(query["query"], item["text"]), item["id"]),
        )]

        start = time.perf_counter()
        if strategy == "lexical-only":
            ranked = [{**candidate, "lexical_score": lexical_score(query["query"], candidate["text"]),
                       "dense_score": 0.0, "keyword_score": 0.0}
                      for candidate in candidates]
            ranked.sort(key=lambda item: (-item["lexical_score"], item["_id"]))
        else:
            query_vector = validate_vector(vectors["queries"][query["id"]])
            for candidate in candidates:
                candidate["embedding"] = validate_vector(candidate["embedding"])
            if strategy == "vector-only":
                ranked = [{**candidate, "dense_score": float(
                    np.dot(candidate["embedding"], query_vector)),
                    "lexical_score": lexical_score(query["query"], candidate["text"]),
                    "keyword_score": 0.0} for candidate in candidates]
                ranked.sort(key=lambda item: (-item["dense_score"], item["_id"]))
            else:
                ranked = hybrid_retrieve(query["query"], query_vector, candidates,
                                         limit=min(len(candidates), 20), keyword_order=lexical_order)
        latencies.append((time.perf_counter() - start) * 1000)
        evaluated.append((query, _metrics_for(ranked, query, dataset.get("sources", []), k)))

    metric_names = ("recall", "precision", "mrr", "ndcg", "citation_accuracy")
    def summarize(rows):
        return {name: sum(value[name] for _, value in rows) / max(1, len(rows))
                for name in metric_names}

    result = summarize(evaluated)
    result.update({
        "by_language": {
            language: summarize([row for row in evaluated if row[0].get("language") == language])
            for language in sorted({query.get("language") for query, _ in evaluated
                                    if query.get("language")})
        },
        "by_question_type": {
            question_type: summarize([row for row in evaluated
                                      if row[0].get("question_type") == question_type])
            for question_type in sorted({query.get("question_type") for query, _ in evaluated
                                         if query.get("question_type")})
        },
    })
    result.update({"strategy": strategy, "k": k, "query_count": len(dataset["queries"]),
                   "answerable_query_count": sum(bool(query.get("relevant_chunk_ids"))
                                                  for query in dataset["queries"]),
                   "unanswerable_query_count": sum(not query.get("relevant_chunk_ids")
                                                    for query in dataset["queries"]),
                   "retrieval_latency_ms_avg": sum(latencies) / max(1, len(latencies)),
                   "retrieval_latency_ms_p95": float(np.percentile(latencies, 95)) if latencies else 0.0,
                   "embedding_model": vector_model if strategy != "lexical-only" else None})
    return result
