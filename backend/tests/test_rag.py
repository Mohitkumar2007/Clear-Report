import numpy as np
import pytest
from fastapi import HTTPException

from app.schemas.providers import Answer, Citation
from app.services.rag.chat import bind_chunk_sources, has_retrieval_signal
from app.services.rag.chunking import make_chunks
from app.services.rag.embeddings import validate_vector
from app.services.rag.evidence import validate_answer
from app.services.rag.retrieval import hybrid_retrieve, lexical_score
from app.services.rag.safety import abstention


def vector(index=0):
    result = np.zeros(1024, dtype=np.float32)
    result[index] = 1
    return result.tolist()


def test_dense_cosine_and_lexical_ranking_are_scoped_to_input_candidates():
    candidates = [
        {"_id": "a", "text": "glucose 12.30 mmol/L", "embedding": vector(0), "source_ids": ["s"]},
        {"_id": "b", "text": "hemoglobin result", "embedding": vector(1), "source_ids": ["t"]},
    ]
    ranked = hybrid_retrieve("glucose", vector(0), candidates)
    assert ranked[0]["_id"] == "a"
    assert ranked[0]["dense_score"] == pytest.approx(1.0)
    assert ranked[0]["lexical_score"] > ranked[1]["lexical_score"]
    assert lexical_score("\u0433\u043b\u044e\u043a\u043e\u0437\u0430", "\u0433\u043b\u044e\u043a\u043e\u0437\u0430 12.30") > 0


@pytest.mark.parametrize("bad", [[0.0] * 1024, [float("nan")] * 1024, [1.0, 2.0]])
def test_embedding_vectors_must_be_finite_normalized_1024(bad):
    with pytest.raises(ValueError):
        validate_vector(bad)


def test_chunk_source_binding_requires_matching_document_version_and_page():
    source = {"_id": "s1", "document_id": "doc-a", "document_version": 2, "page_number": 3}
    chunk = {"document_id": "doc-a", "document_version": 2, "page_number": 3, "source_ids": ["s1"]}
    assert bind_chunk_sources(chunk, [source]) == [source]
    for mismatch in [
        {**source, "document_id": "doc-b"},
        {**source, "document_version": 1},
        {**source, "page_number": 4},
    ]:
        assert bind_chunk_sources(chunk, [mismatch]) == []


def test_dense_only_cross_language_match_is_not_discarded_for_lacking_keyword_overlap():
    assert has_retrieval_signal({"lexical_score": 0, "keyword_score": 0, "dense_score": 0.42})
    assert not has_retrieval_signal({"lexical_score": 0, "keyword_score": 0, "dense_score": 0})


def test_chunking_preserves_source_text_and_lineage():
    text = "Synthetic glucose result 12.30 mmol/L\n" + ("synthetic line evidence. " * 90)
    page = {"document_id": "d", "document_version": 1, "page_number": 1, "normalized_text": text}
    sources = [{"_id": "s1", "exact_excerpt": "Synthetic glucose result 12.30 mmol/L"}]
    chunks = make_chunks(page, sources, max_chars=500, overlap=80)
    assert len(chunks) > 1
    assert all(item["text"] in text for item in chunks)
    assert "s1" in chunks[0]["source_ids"]
    assert chunks[0]["_id"] == make_chunks(page, sources, max_chars=500, overlap=80)[0]["_id"]


def test_citation_validator_rejects_unretrieved_and_unsupported_numeric_claims():
    source = {"_id": "s1", "page_number": 1, "exact_excerpt": "Glucose 12.30 mmol/L"}
    citation = Citation(source_id="s1", page=1)
    valid = Answer(answer="Glucose 12.30 mmol/L", citations=[citation],
                   claims=[{"text": "Glucose 12.30 mmol/L", "citations": [citation]}],
                   status="answered")
    assert validate_answer(valid, [source]).status == "answered"
    forged = valid.model_copy(update={"citations": [Citation(source_id="other", page=1)]})
    with pytest.raises(HTTPException):
        validate_answer(forged, [source])
    wrong_number = Answer(
        answer="The report states Glucose 1230 mmol/L.", citations=[citation],
        claims=[{"text": "The report states Glucose 1230 mmol/L.", "citations": [citation]}],
        status="answered",
    )
    with pytest.raises(HTTPException):
        validate_answer(wrong_number, [source])
    unsupported_claim = Answer(
        answer="Glucose 12.30 mmol/L means you have diabetes.", citations=[citation],
        claims=[{"text": "Glucose 12.30 mmol/L means you have diabetes.",
                 "citations": [citation]}], status="answered",
    )
    with pytest.raises(HTTPException):
        validate_answer(unsupported_claim, [source])


def test_citation_validator_allows_narrow_paraphrase_and_rejects_medication_instruction():
    source = {"_id": "s1", "page_number": 1,
              "exact_excerpt": "Fasting serum glucose: 12.30 mmol/L. Medication: ExampleDrug 50 mg."}
    citation = Citation(source_id="s1", page=1)
    paraphrase = Answer(answer="Fasting blood sugar is 12.30 mmol/L", citations=[citation],
                        claims=[{"text": "Fasting blood sugar is 12.30 mmol/L",
                                 "citations": [citation]}], status="answered")
    assert validate_answer(paraphrase, [source]).status == "answered"
    unsupported_medication = Answer(
        answer="Take ExampleDrug 50 mg daily", citations=[citation],
        claims=[{"text": "Take ExampleDrug 50 mg daily", "citations": [citation]}],
        status="answered",
    )
    with pytest.raises(HTTPException):
        validate_answer(unsupported_medication, [source])


def test_citation_validator_rejects_claim_without_its_own_citation():
    source = {"_id": "s1", "page_number": 1, "exact_excerpt": "Glucose 12.30 mmol/L"}
    answer = Answer(answer="Glucose 12.30 mmol/L", citations=[Citation(source_id="s1", page=1)],
                    claims=[{"text": "Glucose 12.30 mmol/L",
                             "citations": [{"source_id": "other", "page": 1}]}], status="answered")
    with pytest.raises(HTTPException):
        validate_answer(answer, [source])


@pytest.mark.parametrize('text', [
    'Your report lists hemoglobin at 13.4 g/dL.',
    'Your report lists hemoglobin at 134 g/dL.',
    'Your report lists hemoglobin at 13.4 mmol/L.',
    'Your report lists hemoglobin as normal at 13.4 g/dL.',
])
def test_plain_report_sentences_do_not_allow_changed_values_units_or_classification(text):
    source = {'_id': 's1', 'page_number': 1, 'exact_excerpt': 'Hemoglobin 13.4 g/dL'}
    citation = Citation(source_id='s1', page=1)
    answer = Answer(answer=text, status='answered', citations=[citation],
                    claims=[{'text': text, 'citations': [citation]}])
    if text == 'Your report lists hemoglobin at 13.4 g/dL.':
        assert validate_answer(answer, [source]) == answer
    else:
        with pytest.raises(HTTPException):
            validate_answer(answer, [source])


def test_citation_validator_preserves_report_negation():
    source = {"_id": "s1", "page_number": 1, "exact_excerpt": "No glucose detected."}
    citation = Citation(source_id="s1", page=1)
    answer = Answer(answer="Glucose detected", citations=[citation],
                    claims=[{"text": "Glucose detected", "citations": [citation]}],
                    status="answered")
    with pytest.raises(HTTPException):
        validate_answer(answer, [source])


def test_citation_validator_binds_values_to_units_analytes_dates_and_medication_names():
    excerpt = ("Glucose 5.2 mmol/L; sodium 139 mmol/L. Sample report date: 2026-12-16. "
               "Prescription medication name as printed: Examplemed 10 mg tablet.")
    source = {"_id": "s1", "page_number": 1, "exact_excerpt": excerpt}
    citation = Citation(source_id="s1", page=1)

    def answer(text):
        return Answer(answer=text, citations=[citation],
                      claims=[{"text": text, "citations": [citation]}], status="answered")

    assert validate_answer(answer("Glucose is 5.2 mmol/L"), [source]).status == "answered"
    for unsupported in [
        "Glucose is 139 mmol/L",  # number is present, but it belongs to sodium
        "Glucose is 139",  # bare number is also tied to its printed analyte
        "Glucose is 5.2 mg/dL",   # unsupported value-unit pair
        "The report date is 2026-16-12",  # altered date order
        "Sampledrug 10 mg is prescribed",  # similar-looking invented medicine name
    ]:
        with pytest.raises(HTTPException):
            validate_answer(answer(unsupported), [source])


@pytest.mark.parametrize("language", ["en-IN", "hi-IN", "kn-IN"])
def test_chat_without_response_model_abstains_in_selected_language(language):
    answer = abstention("What glucose result is printed?", language)
    assert answer.status == "review_required"
    assert answer.review_required is True
    assert answer.citations == []
    assert answer.language == language


def test_chat_refuses_unsupported_diagnosis_and_dosage_requests():
    diagnosis = abstention("Can you diagnose me from this?", "en-IN")
    dosage = abstention("What dose should I take?", "en-IN")
    assert diagnosis.status == dosage.status == "unsupported_request"
    assert "diagnosis" in diagnosis.answer
    assert "dosage" in dosage.answer


@pytest.mark.parametrize("language", ["en-IN", "hi-IN", "kn-IN"])
def test_missing_evidence_is_reported_instead_of_a_model_disabled_message(language):
    answer = abstention("What does the report say?", language, evidence_available=False)
    assert answer.status == "insufficient_evidence"
    assert answer.citations == [] and answer.review_required is True
