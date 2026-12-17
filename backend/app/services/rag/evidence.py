import re
import unicodedata

from app.core.errors import reject
from app.schemas.providers import Answer

NUMBER = re.compile(r"(?<![\w.,])[<>≤≥]?\s*[+-]?\d+(?:[.,]\d+)*(?![\w.,])")
DATE = re.compile(r"\b(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})\b")
NUMBER_UNIT = re.compile(
    r"(?<![\w.,])([<>≤≥]?\s*[+-]?\d+(?:[.,]\d+)*)\s*"
    r"(%|[a-zµμ][a-zµμ0-9^*/-]*)",
    re.IGNORECASE,
)
TOKEN = re.compile(r"[\w]+(?:[.,][\w]+)*", re.UNICODE)
SYNONYMS = {
    "sugar": "glucose", "glucose": "glucose", "hba1c": "hba1c",
    "a1c": "hba1c", "hemoglobin": "hemoglobin", "haemoglobin": "hemoglobin",
}
GRAMMAR = {
    "a", "an", "the", "is", "was", "were", "are", "be", "been", "being",
    "has", "have", "had", "of", "in", "on", "at", "for", "to", "from",
    "with", "and", "or", "it", "this", "that", "result", "reported", "shows",
    "showed", "measured", "value", "level", "as", "per", "patient", "your",
    "report", "reports", "lists", "listed", "states", "stated", "records", "recorded",
}
NEGATION = {"no", "not", "without", "negative", "absent", "none", "denies", "denied"}
MEDICATION_DIRECTION = re.compile(
    r"\b(?:take|takes|taken|use|uses|used|start|stop|increase|decrease|continue|"
    r"administer|inject|apply|twice|daily|weekly|nightly|every|before|after)\b",
    re.IGNORECASE,
)
ANALYTES = {
    "glucose", "potassium", "creatinine", "hemoglobin", "haemoglobin", "hba1c",
    "vitamin", "tsh", "sodium", "wbc", "white", "cell", "platelet", "cholesterol",
    "albumin", "bilirubin", "urea", "calcium", "magnesium", "chloride", "protein",
}


def _tokens(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = re.sub(r"\bblood\s+(?:sugar|glucose)\b", "glucose", normalized)
    normalized = re.sub(r"\b(?:hemoglobin|haemoglobin)\s+a1c\b", "hba1c", normalized)
    return TOKEN.findall(normalized)


def _canonical(token):
    # Intentionally narrow terminology map, not a medical ontology.
    return SYNONYMS.get(token, token)


def _measurement_contexts(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = re.sub(r"\bblood\s+(?:sugar|glucose)\b", "glucose", normalized)
    normalized = re.sub(r"\b(?:hemoglobin|haemoglobin)\s+a1c\b", "hba1c", normalized)
    contexts = []
    previous_end = 0
    for match in NUMBER_UNIT.finditer(normalized):
        preceding = TOKEN.findall(normalized[previous_end:match.start()])[-8:]
        analytes = {_canonical(token) for token in preceding if token in ANALYTES}
        measurement = (match.group(1).replace(" ", "").casefold(), match.group(2).casefold())
        contexts.append((measurement, analytes))
        previous_end = match.end()
    return contexts


def _numeric_contexts(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = re.sub(r"\bblood\s+(?:sugar|glucose)\b", "glucose", normalized)
    normalized = re.sub(r"\b(?:hemoglobin|haemoglobin)\s+a1c\b", "hba1c", normalized)
    date_spans = [match.span() for match in DATE.finditer(normalized)]
    contexts = []
    for match in NUMBER.finditer(normalized):
        if any(start <= match.start() < end for start, end in date_spans):
            continue
        # Reset attribution at clause/sentence boundaries so a neighboring
        # measurement cannot lend its analyte label to this number.
        prefix = normalized[:match.start()]
        boundaries = [prefix.rfind(";"), prefix.rfind("\n")]
        boundaries.extend(item.start() for item in re.finditer(r"\.(?=\s+[a-z])", prefix))
        start = max(boundaries, default=-1) + 1
        analytes = {_canonical(token) for token in TOKEN.findall(prefix[start:])
                    if token in ANALYTES}
        contexts.append((match.group().replace(" ", "").casefold(), analytes))
    return contexts


def validate_answer(answer, retrieved_sources):
    """Check each answer claim against its cited, request-scoped source text.

    This lexical verifier permits a small set of explicit paraphrases. It is a
    conservative software safeguard, not a semantic entailment or clinical
    correctness system.
    """
    answer = Answer.model_validate(answer.model_dump() if hasattr(answer, "model_dump") else answer)
    allowed = {source["_id"]: source for source in retrieved_sources}
    # Review-required responses still need current, request-scoped citations.
    for citation in answer.citations:
        source = allowed.get(citation.source_id)
        if not source or citation.page != source['page_number']:
            reject('CITATION_NOT_RETRIEVED', 422)
    if answer.claims and answer.status != 'answered':
        # Local system notices may accompany literal quoted claims. Revalidate
        # each quote independently; the notice must not introduce medical facts.
        validate_answer(answer.model_copy(update={
            'status': 'answered', 'answer': ' '.join(claim.text.strip() for claim in answer.claims),
        }), retrieved_sources)
    if answer.status == "answered":
        if not answer.answer.strip():
            reject("EMPTY_ANSWER", 422)
        if not answer.citations or not answer.claims:
            reject("EVIDENCE_REQUIRED", 422)
        allowed_citations = set()
        for citation in answer.citations:
            source = allowed.get(citation.source_id)
            if not source or citation.page != source["page_number"]:
                reject("CITATION_NOT_RETRIEVED", 422)
            allowed_citations.add((citation.source_id, citation.page))

        claim_citations = set()
        rendered_claims = []
        for claim in answer.claims:
            rendered_claims.append(claim.text.strip())
            cited_text = []
            for citation in claim.citations:
                source = allowed.get(citation.source_id)
                if not source or citation.page != source["page_number"]:
                    reject("CITATION_NOT_RETRIEVED", 422)
                claim_citations.add((citation.source_id, citation.page))
                cited_text.append(source["exact_excerpt"])

            claim_tokens = _tokens(claim.text)
            evidence_tokens = {_canonical(token) for text in cited_text for token in _tokens(text)}
            evidence_negation = {token for text in cited_text for token in _tokens(text)
                                 if token in NEGATION}
            claim_negation = {token for token in claim_tokens if token in NEGATION}
            if evidence_negation != claim_negation:
                reject("UNSUPPORTED_CLAIM", 422)
            factual_tokens = [token for token in claim_tokens if token not in GRAMMAR]
            if not factual_tokens or any(_canonical(token) not in evidence_tokens
                                         for token in factual_tokens):
                reject("UNSUPPORTED_CLAIM", 422)
            claim_numbers = NUMBER.findall(claim.text)
            evidence_numbers = {number.replace(" ", "") for text in cited_text
                                for number in NUMBER.findall(text)}
            if any(number.replace(" ", "") not in evidence_numbers for number in claim_numbers):
                reject("UNSUPPORTED_NUMERIC_CLAIM", 422)
            evidence_measurements = {
                (number.replace(" ", "").casefold(), unit.casefold())
                for text in cited_text for number, unit in NUMBER_UNIT.findall(text)
            }
            claim_measurements = {
                (number.replace(" ", "").casefold(), unit.casefold())
                for number, unit in NUMBER_UNIT.findall(claim.text)
            }
            if not claim_measurements.issubset(evidence_measurements):
                reject("UNSUPPORTED_VALUE_UNIT_PAIR", 422)
            claim_analytes = {_canonical(token) for token in claim_tokens if token in ANALYTES}
            if claim_analytes:
                source_contexts = [context for text in cited_text
                                   for context in _measurement_contexts(text)]
                if any(not any(measurement == pair and analytes & claim_analytes
                               for measurement, analytes in source_contexts)
                       for pair in claim_measurements):
                    reject("UNSUPPORTED_VALUE_ANALYTE_PAIR", 422)
                source_number_contexts = [context for text in cited_text
                                          for context in _numeric_contexts(text)]
                claim_number_contexts = _numeric_contexts(claim.text)
                for number, analytes in claim_number_contexts:
                    if not any(source_number == number and source_analytes & analytes
                               and source_analytes & claim_analytes
                               for source_number, source_analytes in source_number_contexts):
                        reject("UNSUPPORTED_VALUE_ANALYTE_PAIR", 422)
            evidence_dates = {date for text in cited_text for date in DATE.findall(text)}
            claim_dates = set(DATE.findall(claim.text))
            if not claim_dates.issubset(evidence_dates):
                reject("UNSUPPORTED_DATE", 422)
            if MEDICATION_DIRECTION.search(claim.text) and not any(
                unicodedata.normalize("NFKC", claim.text).casefold()
                in unicodedata.normalize("NFKC", text).casefold() for text in cited_text
            ):
                reject("UNSUPPORTED_MEDICATION_INSTRUCTION", 422)

        if " ".join(rendered_claims) != answer.answer.strip() or claim_citations != allowed_citations:
            reject("CLAIM_CITATION_MISMATCH", 422)
    return answer
