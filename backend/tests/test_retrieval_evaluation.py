import copy
import json
from pathlib import Path

import pytest

from app.services.rag.evaluation import evaluate_retrieval, fixture_vector

DATASET = Path(__file__).resolve().parents[2] / "evaluation" / "phase3_synthetic.json"


def load_dataset():
    return json.loads(DATASET.read_text(encoding="utf-8"))


def fixture_vectors(dataset):
    return {
        "queries": {query["id"]: fixture_vector(query["query"]) for query in dataset["queries"]},
        "chunks": {chunk["id"]: fixture_vector(chunk["text"]) for chunk in dataset["chunks"]},
    }


def test_synthetic_eval_has_multilingual_labs_medications_and_unanswerables():
    dataset = load_dataset()
    assert dataset["synthetic_only"] is True
    assert len(dataset["chunks"]) >= 18
    assert len(dataset["queries"]) == 60
    assert {query["language"] for query in dataset["queries"]} == {"en-IN", "kn-IN", "hi-IN"}
    assert sum(not query["relevant_chunk_ids"] for query in dataset["queries"]) == 6
    assert {query["question_type"] for query in dataset["queries"]} >= {
        "laboratory", "medication", "report_text", "unanswerable_medication",
        "unanswerable_laboratory",
    }


def test_lexical_only_reports_standard_rag_metrics_latency_and_citation_lineage():
    result = evaluate_retrieval(load_dataset(), k=5, strategy="lexical-only")
    assert result["strategy"] == "lexical-only"
    assert result["query_count"] == 60
    assert result["answerable_query_count"] == 54
    assert result["unanswerable_query_count"] == 6
    assert result["recall"] == pytest.approx(2 / 3)
    assert result["precision"] == pytest.approx(0.1333333)
    assert result["mrr"] == pytest.approx(0.4327778)
    assert result["ndcg"] == pytest.approx(0.4908081)
    assert result["citation_accuracy"] == 1.0
    assert result["retrieval_latency_ms_avg"] >= 0
    assert result["retrieval_latency_ms_p95"] >= result["retrieval_latency_ms_avg"]


@pytest.mark.parametrize("strategy", ["vector-only", "hybrid"])
def test_fixture_vectors_exercise_vector_and_hybrid_evaluation_without_claiming_model_quality(strategy):
    dataset = load_dataset()
    result = evaluate_retrieval(dataset, strategy=strategy, vectors=fixture_vectors(dataset),
                                vector_model="synthetic-hash-v1")
    assert result["strategy"] == strategy
    assert result["embedding_model"] == "synthetic-hash-v1"
    assert 0 <= result["recall"] <= 1
    assert 0 <= result["precision"] <= 1
    assert 0 <= result["mrr"] <= 1
    assert 0 <= result["ndcg"] <= 1
    assert 0 <= result["citation_accuracy"] <= 1


def test_vector_strategies_refuse_to_substitute_fixture_when_vectors_missing():
    with pytest.raises(ValueError, match="require explicit embedding vectors"):
        evaluate_retrieval(load_dataset(), strategy="vector-only")


def test_citation_metric_detects_wrong_source_page_mapping():
    dataset = copy.deepcopy(load_dataset())
    source = next(value for value in dataset["sources"] if value["id"] == "s-p1-glucose")
    source["page"] = 99
    result = evaluate_retrieval(dataset, strategy="lexical-only")
    assert result["citation_accuracy"] < 1.0


def test_evaluation_rejects_non_synthetic_dataset():
    dataset = load_dataset()
    dataset["synthetic_only"] = False
    with pytest.raises(ValueError, match="synthetic-only"):
        evaluate_retrieval(dataset, strategy="lexical-only")
