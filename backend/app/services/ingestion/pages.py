import asyncio
import re
from datetime import UTC, datetime
from io import BytesIO

import pymupdf
from PIL import Image

from app.core.errors import reject
from app.schemas.extraction import Finding, Medication, Observation, PageRecord, Source, Uncertainty

MIN_NATIVE_TEXT = 40
MAX_PAGE_TEXT = 100_000
MAX_RENDER_PIXELS = 20_000_000


def normalize_preserving_source(text: str) -> str:
    # No whitespace, decimal, sign, unit or punctuation normalization.
    return text


def validate_page_output(page_number: int, native_text: str, output):
    from app.schemas.providers import PageExtraction
    output = PageExtraction.model_validate(output.model_dump() if hasattr(output, "model_dump") else output)
    if output.page_number != page_number:
        reject("PROVIDER_PAGE_MISMATCH", 422)
    exact = native_text or output.text
    if len(exact) > MAX_PAGE_TEXT or len(output.text) > MAX_PAGE_TEXT:
        reject("EXTRACTION_TEXT_LIMIT", 422)
    source_map = {}
    for raw in output.sources:
        source = Source.model_validate(raw)
        if source.page_number != page_number or source.id in source_map:
            reject("INVALID_SOURCE", 422)
        if exact.count(source.exact_excerpt) != 1:
            reject("SOURCE_SPAN_MISMATCH", 422)
        source_map[source.id] = source
    validated = {"observations": [], "medications": [], "findings": []}
    for name, model in [("observations", Observation), ("medications", Medication), ("findings", Finding)]:
        for raw in getattr(output, name):
            value = model.model_validate(raw)
            source = source_map.get(value.source_id)
            if not source:
                reject("SOURCE_NOT_FOUND", 422)
            if isinstance(value, Observation):
                # Numeric claims must be present verbatim in the cited excerpt.
                if value.value_raw and not re.search(
                    rf"(?<![\d.,]){re.escape(value.value_raw)}(?![\d.,])", source.exact_excerpt
                ):
                    reject("VALUE_SPAN_MISMATCH", 422)
                if not re.search(rf"(?<!\w){re.escape(value.raw_test_name)}(?!\w)", source.exact_excerpt):
                    reject("TEST_NAME_SPAN_MISMATCH", 422)
                value = value.model_copy(update={"review_status": "review_required"})
            if isinstance(value, Finding) and value.text_as_written not in source.exact_excerpt:
                reject("FINDING_SPAN_MISMATCH", 422)
            if isinstance(value, Medication):
                verbatim = [v for v in [value.raw_name, value.raw_strength, value.raw_route,
                                        value.raw_frequency, value.raw_duration, value.raw_instructions] if v]
                if not verbatim or any(v not in source.exact_excerpt for v in verbatim):
                    reject("MEDICATION_SPAN_MISMATCH", 422)
                value = value.model_copy(update={"review_status": "review_required"})
            validated[name].append(value.model_dump())
    return source_map, validated


def extract_native(page_number: int, text: str):
    # Preserve extracted text verbatim; do not infer fields or alter punctuation.
    if len(text) > MAX_PAGE_TEXT:
        reject("EXTRACTION_TEXT_LIMIT", 422)
    return text


def render_page(document_bytes: bytes, media_type: str, page_number: int):
    if media_type == "application/pdf":
        with pymupdf.open(stream=document_bytes, filetype="pdf") as document:
            if page_number > len(document):
                reject("INVALID_PAGE", 404)
            page = document.load_page(page_number - 1)
            scale = min(300 / 72, (MAX_RENDER_PIXELS / max(page.rect.width * page.rect.height, 1)) ** 0.5)
            return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
    try:
        image = Image.open(BytesIO(document_bytes))
        image.thumbnail((int(MAX_RENDER_PIXELS ** 0.5),) * 2)
        result = BytesIO()
        image.convert("RGB").save(result, format="PNG")
        return result.getvalue()
    except (OSError, ValueError):
        reject("MALFORMED_DOCUMENT", 422)


def process_page(document: dict, page_number: int, raw_text: str, extraction_method: str,
                 output, provider_version: str):
    extraction = raw_text
    uncertainty_values = []
    review = extraction_method != "native_text"
    if output is not None:
        extraction = output.text if extraction_method == "vision" else raw_text
        review = output.review_required or review
        uncertainty_values = [Uncertainty(field="page", reason=value, source_id="page")
                              for value in output.uncertainties]
        source_map, structured = validate_page_output(page_number, raw_text, output)
    else:
        source_map, structured = {}, {"observations": [], "medications": [], "findings": []}
        if extraction_method == "failed":
            review = True
            uncertainty_values = [Uncertainty(field="page", reason="Page extraction failed.", source_id="page")]
        elif review:
            uncertainty_values = [Uncertainty(field="page", reason="Scanned page awaits vision extraction.", source_id="page")]
    for source in source_map.values():
        source_value = source.model_dump()
        source_value.update({"_id": source.id, **{k: document[k] for k in ["workspace_id", "patient_id", "_id", "document_version"]},
                             "document_id": document["_id"], "active": True, "created_at": datetime.now(UTC)})
        source_value.pop("id", None)
    return PageRecord(
        document_id=document["_id"], workspace_id=document["workspace_id"], patient_id=document["patient_id"],
        document_version=document["document_version"], page_number=page_number,
        extraction_method=extraction_method, raw_text=raw_text,
        normalized_text=normalize_preserving_source(extraction),
        review_status="review_required" if review else "not_reviewed",
        uncertainties=uncertainty_values, provider_version=provider_version or "native-text-v1",
        created_at=datetime.now(UTC),
    ), source_map, structured


async def extract_pdf_native(document_bytes: bytes, page_number: int):
    def run():
        with pymupdf.open(stream=document_bytes, filetype="pdf") as document:
            if page_number > len(document):
                reject("INVALID_PAGE", 404)
            return extract_native(page_number, document.load_page(page_number - 1).get_text("text", sort=True))
    return await asyncio.to_thread(run)
