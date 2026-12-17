import re
import unicodedata

from app.services.rag.embeddings import validate_vector

TOKEN = re.compile(r"[^\W_]+", flags=re.UNICODE)


def lexical_score(query, text):
    query = unicodedata.normalize("NFKC", query).casefold()
    text = unicodedata.normalize("NFKC", text).casefold()
    phrase = " ".join(query.split())
    if phrase and phrase in " ".join(text.split()):
        return 1.0
    terms = {word.casefold() for word in TOKEN.findall(query) if len(word) > 1}
    if not terms:
        return 0.0
    words = [word.casefold() for word in TOKEN.findall(text)]
    if not words:
        return 0.0
    counts = {word: words.count(word) for word in terms}
    return sum(min(count, 3) for count in counts.values()) / (len(terms) * 3)


def hybrid_retrieve(query, query_vector, candidates, limit=8, keyword_order=(), dense_eligible=None):
    import numpy as np
    if not 1 <= limit <= 20 or len(candidates) > 5000:
        raise ValueError("Retrieval bounds exceeded")
    if query_vector is not None:
        query_vector = validate_vector(query_vector)
        eligible = list(range(len(candidates))) if dense_eligible is None else [
            index for index, allowed in enumerate(dense_eligible) if allowed
        ]
        dense_scores = np.zeros(len(candidates), dtype=np.float32)
        if eligible:
            matrix = np.stack([validate_vector(candidates[i]["embedding"]) for i in eligible])
            dense_scores[eligible] = matrix @ query_vector
        dense_order = sorted(eligible, key=lambda i: (-float(dense_scores[i]), candidates[i]["_id"]))
    else:
        dense_scores = np.zeros(len(candidates), dtype=np.float32)
        dense_order = []
    lexical_scores = np.array([lexical_score(query, value["text"]) for value in candidates])
    lexical_order = sorted(range(len(candidates)), key=lambda i: (-float(lexical_scores[i]), candidates[i]["_id"]))
    indices = {candidate["_id"]: i for i, candidate in enumerate(candidates)}
    keyword_order = [indices[value] for value in keyword_order if value in indices]
    keyword_ranks = {index: rank for rank, index in enumerate(keyword_order, 1)}
    rrf = {index: 0.0 for index in range(len(candidates))}
    for order in (dense_order, lexical_order, keyword_order):
        for rank, index in enumerate(order, 1):
            rrf[index] += 1 / (60 + rank)
    ranked = sorted(range(len(candidates)), key=lambda i: (-rrf[i], candidates[i]["_id"]))
    return [{**candidates[i], "dense_score": float(dense_scores[i]),
             "lexical_score": float(lexical_scores[i]),
             "keyword_score": 1.0 / (60 + keyword_ranks[i]) if i in keyword_ranks else 0.0,
             "score": rrf[i]} for i in ranked[:limit]]
