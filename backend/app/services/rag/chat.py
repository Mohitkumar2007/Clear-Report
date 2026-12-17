from fastapi import HTTPException

from app.core.errors import reject
from app.core.security import now, uid
from app.repositories.access import Access, PatientRepository
from app.schemas.providers import ChatRequest, ConversationResponse
from app.services.rag.consent import authorize_external_request, external_chat_configured
from app.services.rag.embeddings import BgeM3, EmbeddingUnavailable
from app.services.rag.evidence import validate_answer
from app.services.rag.groq_chat import GroqChatProvider, GroqChatUnavailable
from app.services.rag.local_answers import (
    INTERPRETATION,
    analytes_in,
    local_report_answer,
    resolve_followup,
    trend_notice,
)
from app.services.rag.retrieval import TOKEN, hybrid_retrieve, lexical_score
from app.services.rag.safety import abstention

MAX_QUESTION = 2000


def bind_chunk_sources(chunk, sources):
    """Return source IDs only when source lineage matches the exact chunk version/page."""
    by_id = {source["_id"]: source for source in sources}
    return [by_id[source_id] for source_id in chunk["source_ids"]
            if source_id in by_id
            and by_id[source_id]["document_id"] == chunk["document_id"]
            and by_id[source_id]["document_version"] == chunk["document_version"]
            and by_id[source_id]["page_number"] == chunk["page_number"]]


def has_retrieval_signal(item):
    """Keep cross-language dense matches even when keyword overlap is zero."""
    return any(item.get(name, 0) > 0 for name in ("lexical_score", "keyword_score", "dense_score"))


class GroundedChat:
    def __init__(self, db, settings, scope, provider=None):
        self.db, self.settings, self.scope = db, settings, scope
        self.repo = PatientRepository(db, scope)
        self.provider = provider

    async def create(self, owner_id: str, mode: str):
        await self.repo.check()
        conversation_id = uid()
        await self.db.conversations.insert_one({
            "_id": conversation_id, **self.scope.filter(), "owner_id": owner_id,
            "mode": mode, "active": True, "created_at": now(),
        })
        await Access(self.db).audit(self.scope, "CONVERSATION_CREATED", conversation_id)
        return {"id": conversation_id, "mode": mode}

    async def retrieve(self, question):
        if not question.strip() or len(question) > MAX_QUESTION:
            reject("INVALID_QUESTION", 422)
        await self.repo.check()
        # Database prefilter limits corpus to this patient and active document versions.
        active_documents = [doc async for doc in self.db.documents.find({
            **self.scope.filter(), "active": True,
        }, {"_id": 1, "document_version": 1}).limit(1000)]
        document_versions = {doc["_id"]: doc["document_version"] for doc in active_documents}
        if not document_versions:
            return [], []
        projection = {"_id": 1, "document_id": 1, "document_version": 1, "page_number": 1,
                      "text": 1, "source_ids": 1, "embedding": 1, "embedding_model": 1,
                      "review_status": 1}
        corpus_filter = {
            **self.scope.filter(), "active": True,
            "$or": [{"document_id": document_id, "document_version": version}
                    for document_id, version in document_versions.items()],
        }
        candidate_rows = [chunk async for chunk in self.db.chunks.find(
            corpus_filter, projection,
        ).sort("_id", 1).limit(5000)]
        candidates = [chunk for chunk in candidate_rows
                      if document_versions.get(chunk["document_id"]) == chunk["document_version"]]
        if not candidates:
            return await self.retrieve_page_text(question, document_versions)
        keyword_rows = [chunk async for chunk in self.db.chunks.find({
            **corpus_filter, "$text": {"$search": question, "$language": "none"},
        }, projection | {"text_score": {"$meta": "textScore"}}).sort(
            [("text_score", {"$meta": "textScore"})]
        ).limit(500)]
        keyword_candidates = [chunk for chunk in keyword_rows
                              if document_versions.get(chunk["document_id"]) == chunk["document_version"]]
        keyword_order = [chunk["_id"] for chunk in keyword_candidates]
        merged = {chunk["_id"]: chunk for chunk in keyword_candidates}
        merged.update({chunk["_id"]: chunk for chunk in candidates if chunk["_id"] not in merged})
        candidates = list(merged.values())[:5000]
        ranks = []
        query_vector = None
        if self.settings.allow_local_embeddings:
            model = BgeM3(self.settings.embedding_model, self.settings.embedding_dimension,
                          self.settings.embedding_device)
            try:
                query_vector = (await model.embed([question]))[0]
            except EmbeddingUnavailable:
                query_vector = None
        try:
            ranks = hybrid_retrieve(question, query_vector, candidates, limit=8,
                                    keyword_order=keyword_order,
                                    dense_eligible=[item["embedding_model"] == BgeM3.version_for(
                                        self.settings.embedding_model) for item in candidates])
        except ValueError:
            # Malformed stored vectors cannot make retrieval fail open or crash.
            ranks = hybrid_retrieve(question, None, candidates, limit=8,
                                    keyword_order=keyword_order)
        chunks = [item for item in ranks if has_retrieval_signal(item)][:8]
        source_ids = list(dict.fromkeys(source for item in chunks for source in item["source_ids"]))[:40]
        sources = [source async for source in self.db.sources.find({
            **self.scope.filter(), "_id": {"$in": source_ids}, "active": True,
        }, {"_id": 1, "document_id": 1, "document_version": 1, "page_number": 1,
            "exact_excerpt": 1, "active": 1}).limit(40)] if source_ids else []
        # Revalidate source lineage and active document versions before exposing evidence.
        valid_sources = []
        for source in sources:
            if source["_id"] not in source_ids:
                continue
            doc = await self.repo.document(source["document_id"])
            if doc["document_version"] == source["document_version"]:
                valid_sources.append(source)
        visible = []
        for item in chunks:
            item_sources = bind_chunk_sources(item, valid_sources)
            if item_sources:
                visible.append({"document_id": item["document_id"],
                                "page": item["page_number"], "text": item["text"],
                                "source_ids": [source["_id"] for source in item_sources],
                                "review_status": item["review_status"]})
        return visible[:8], valid_sources

    async def retrieve_page_text(self, question, document_versions):
        """Lexical page fallback, with current source lineage and no fabricated vectors.

        This returns original text for reading, never a generated medical claim.
        Dense/hybrid availability is independent of this fallback.
        """
        ignored = {"what", "does", "my", "report", "reports", "say", "about", "the",
                   "is", "are", "show", "find", "me", "please", "result", "results",
                   "measurement", "value", "of", "in", "a", "an", "and"}
        query = " ".join(term for term in TOKEN.findall(question.casefold()) if term not in ignored)
        if not query:
            return [], []
        scoped_versions = [{"document_id": key, "document_version": value}
                           for key, value in document_versions.items()]
        pages = [page async for page in self.db.document_pages.find({
            **self.scope.filter(), "$or": scoped_versions,
        }, {"document_id": 1, "document_version": 1, "page_number": 1,
            "normalized_text": 1, "review_status": 1}).limit(250)]
        ranked = sorted(((lexical_score(query, page["normalized_text"]), page) for page in pages),
                        key=lambda item: (-item[0], item[1]["_id"]))
        visible, sources = [], []
        for score, page in ranked:
            if score <= 0 or len(visible) >= 4:
                break
            document = await self.repo.document(page["document_id"])
            if document["document_version"] != page["document_version"]:
                continue
            page_sources = [source async for source in self.db.sources.find({
                **self.scope.filter(), "document_id": page["document_id"],
                "document_version": page["document_version"], "page_number": page["page_number"],
                "active": True,
            }).limit(100)]
            original = page["normalized_text"]
            # Keep the matching passage in view instead of returning a long
            # report header. Slice literal text; do not rewrite values or units.
            folded = original.casefold()
            positions = [folded.find(term) for term in query.split() if folded.find(term) >= 0]
            match = min(positions) if positions else 0
            start = max(0, original.rfind("\n", 0, max(0, match - 100)))
            end = original.find("\n", min(len(original), match + 500))
            excerpt = original[start:end if end >= 0 else len(original)]
            page_sources = [source for source in page_sources
                            if source["exact_excerpt"] and source["exact_excerpt"] in excerpt]
            if not page_sources:
                continue
            sources.extend(page_sources[:10])
            visible.append({"document_id": page["document_id"], "page": page["page_number"],
                            "text": excerpt, "source_ids": [source["_id"] for source in page_sources[:10]],
                            "review_status": page["review_status"]})
        return visible, sources

    async def message(self, conversation_id, owner_id, request: ChatRequest):
        conversation = await self.db.conversations.find_one({
            **self.scope.filter(), "_id": conversation_id, "owner_id": owner_id, "active": True,
        })
        if not conversation:
            reject("NOT_FOUND")
        if conversation["mode"] != request.mode:
            reject("CONVERSATION_SCOPE_MISMATCH", 409)
        previous = [item['payload']['question'] async for item in self.db.messages.find({
            **self.scope.filter(), 'conversation_id': conversation_id,
            'owner_id': owner_id, 'role': 'user',
        }, {'payload.question': 1}).sort('created_at', -1).limit(6)
                    if isinstance(item.get('payload', {}).get('question'), str)]
        resolved_question = resolve_followup(request.question, previous)
        lookup_terms = {'glucose': 'glucose', 'hba1c': 'hemoglobin A1c'}
        extra_terms = ' '.join(lookup_terms.get(name, name) for name in analytes_in(resolved_question))
        evidence, sources = await self.retrieve(f'{resolved_question} {extra_terms}'.strip())
        answer = abstention(request.question, request.language, evidence_available=bool(evidence))
        local = (local_report_answer(resolved_question, request.language, evidence, sources)
                 if evidence and answer.status == 'review_required' else None)
        if local:
            answer, evidence = local
        elif evidence and answer.status == "review_required":
            text = {
                "en-IN": "I found matching original report text. Read the excerpts below and open the cited page to check the details. This response presents source excerpts for review.",
                "kn-IN": "ಹೊಂದುವ ಮೂಲ ವರದಿ ಪಠ್ಯ ಸಿಕ್ಕಿದೆ. ಕೆಳಗಿನ ಪಠ್ಯವನ್ನು ಓದಿ ಮತ್ತು ಮೂಲ ಪುಟವನ್ನು ಪರಿಶೀಲಿಸಿ. ಈ ಉತ್ತರವು ಪರಿಶೀಲನೆಗಾಗಿ ಮೂಲ ಪಠ್ಯವನ್ನು ತೋರಿಸುತ್ತದೆ.",
                "hi-IN": "मिलता हुआ मूल रिपोर्ट पाठ मिला है। नीचे दिए अंश पढ़ें और मूल पृष्ठ जाँचें। यह उत्तर समीक्षा के लिए मूल अंश प्रस्तुत करता है।",
            }[request.language]
            answer = answer.model_copy(update={"answer": text})
        provider_enabled = (
            external_chat_configured(self.settings) and evidence
            and answer.status != "unsupported_request"
        )
        fallback_answer = answer
        processing = {'provider': 'local', 'status': 'local_lookup'}
        if provider_enabled:
            processing['status'] = 'consent_required'
            try:
                permitted = await authorize_external_request(
                    self.db, self.scope, owner_id, sources, self.settings, conversation_id,
                )
            except HTTPException:
                permitted = False
            if permitted:
                provider = self.provider or GroqChatProvider(
                    self.settings.groq_api_key.get_secret_value(), self.settings.groq_chat_model,
                )
                source_ids = {source_id for item in evidence for source_id in item["source_ids"]}
                excerpts = [{"page": source["page_number"], "text": source["exact_excerpt"],
                             "source_ids": [source["_id"]]} for source in sources
                            if source["_id"] in source_ids][:8]
                sent_ids = {source_id for excerpt in excerpts for source_id in excerpt['source_ids']}
                sent_sources = [source for source in sources if source['_id'] in sent_ids]
                try:
                    candidate = await provider.answer(resolved_question, request.language, excerpts,
                                                     permit=permitted)
                    if candidate.status == "answered" and candidate.review_required:
                        answer = validate_answer(candidate, sent_sources).model_copy(update={
                            # These fields are free text, not evidence-checked claims.
                            'uncertainties': ['Original report entries still need review. Source checks do not establish clinical accuracy.'],
                            'follow_up_questions': [],
                        })
                        processing = {'provider': 'groq', 'status': 'evidence_validated'}
                        notice = trend_notice(resolved_question, request.language)
                        if local and INTERPRETATION.search(resolved_question):
                            notice = local[0].answer
                        if notice:
                            # Only this fixed application limitation accompanies validated claims.
                            # Never display an unvalidated provider interpretation as a notice.
                            answer = answer.model_copy(update={
                                'answer': notice + ' ' + answer.answer, 'status': 'review_required',
                            })
                    else:
                        answer = fallback_answer
                        processing['status'] = 'provider_abstained'
                except GroqChatUnavailable as error:
                    answer = fallback_answer
                    processing.update(status='provider_unavailable', reason=error.code)
                except HTTPException:
                    answer = fallback_answer
                    processing.update(status='provider_rejected', reason='EVIDENCE_CHECK_FAILED')
        answer = validate_answer(answer, sources)
        await self.repo.check()
        for source in sources:
            current = await self.repo.document(source["document_id"])
            if current["document_version"] != source["document_version"]:
                reject("STALE_DOCUMENT_VERSION", 409)
        moment = now()
        user_message_id, assistant_message_id = uid(), uid()
        await Access(self.db).audit(self.scope, "CONVERSATION_MESSAGE", conversation_id)
        await self.db.messages.insert_one({
            "_id": user_message_id, **self.scope.filter(), "conversation_id": conversation_id,
            "owner_id": owner_id, "role": "user", "payload": {"question": request.question},
            "created_at": moment,
        })
        await self.db.messages.insert_one({
            "_id": assistant_message_id, **self.scope.filter(), "conversation_id": conversation_id,
            "owner_id": owner_id, "role": "assistant", "payload": {
                "answer": answer.model_dump(), "retrieved_evidence": evidence, 'processing': processing,
            }, "created_at": moment,
        })
        return ConversationResponse(answer=answer, retrieved_evidence=evidence,
                                    assistant_message_id=assistant_message_id, processing=processing)
