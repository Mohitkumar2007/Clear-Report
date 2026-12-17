from uuid import NAMESPACE_URL, uuid5


def make_chunks(page, sources, max_chars=2800, overlap=320):
    """Character-bounded chunks with source lineage; no content is invented or normalized."""
    text = page["normalized_text"]
    if not text:
        return []
    if not 256 <= max_chars <= 4000 or not 0 <= overlap < max_chars // 2:
        raise ValueError("Invalid chunk bounds")
    entries = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            boundary = max(text.rfind("\n", start, end), text.rfind(" ", start, end))
            if boundary > start + max_chars // 2:
                end = boundary
        chunk_text = text[start:end]
        if chunk_text.strip():
            source_ids = [source["_id"] for source in sources
                          if source["exact_excerpt"] and source["exact_excerpt"] in chunk_text]
            if not source_ids:
                source_ids = [source["_id"] for source in sources
                              if source["exact_excerpt"] and source["exact_excerpt"] in text
                              and start < text.find(source["exact_excerpt"]) + len(source["exact_excerpt"])
                              and end > text.find(source["exact_excerpt"])]
            chunk_id = str(uuid5(NAMESPACE_URL,
                f"clearreport:{page['document_id']}:{page['document_version']}:{page['page_number']}:{start}:{end}"))
            entries.append({"_id": chunk_id, "page_number": page["page_number"], "text": chunk_text,
                            "source_ids": sorted(set(source_ids)), "char_start": start, "char_end": end})
        if end == len(text):
            break
        start = max(start + 1, end - overlap)
    return entries


async def index_document(db, settings, scope, document):
    """Create scoped normalized BGE-M3 chunks when local weights are explicitly enabled."""
    if not settings.allow_local_embeddings:
        return 0
    from app.services.rag.embeddings import BgeM3
    pages = [page async for page in db.document_pages.find({
        **scope.filter(), "document_id": document["_id"], "document_version": document["document_version"],
    }).sort("page_number", 1).limit(50)]
    model = BgeM3(settings.embedding_model, settings.embedding_dimension,
                  settings.embedding_device)
    count = 0
    for page in pages:
        sources = [source async for source in db.sources.find({
            **scope.filter(), "document_id": document["_id"], "document_version": document["document_version"],
            "page_number": page["page_number"], "active": True,
        }).limit(100)]
        parts = make_chunks(page, sources)
        for offset in range(0, len(parts), 64):
            batch = parts[offset:offset + 64]
            vectors = await model.embed([item["text"] for item in batch])
            for item, vector in zip(batch, vectors, strict=True):
                value = {
                    "_id": item["_id"], **scope.filter(), "document_id": document["_id"],
                    "document_version": document["document_version"], "page_number": item["page_number"],
                    "source_ids": item["source_ids"], "text": item["text"],
                    "embedding_model": model.model_version, "embedding": vector,
                    "review_status": page["review_status"], "active": True,
                    "created_at": page["created_at"],
                }
                await db.chunks.update_one({"_id": value["_id"], **scope.filter()},
                                           {"$set": value}, upsert=True)
                count += 1
    return count
