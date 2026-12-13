import math
import re
from collections import Counter


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 150) -> list[str]:
    """Split extracted report text into overlapping passages for retrieval."""
    words = text.split()
    chunks = []
    start = 0

    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start = end - overlap

    return chunks


def retrieve_chunks(chunks: list[str], question: str, limit: int = 4) -> str:
    """Rank report passages by a small TF-IDF-style keyword score."""
    terms = re.findall(r"[a-z0-9]+", question.lower())
    if not chunks or not terms:
        return ""

    documents = [Counter(re.findall(r"[a-z0-9]+", chunk.lower())) for chunk in chunks]
    document_frequency = Counter(
        term for term in set(terms)
        for document in documents
        if document[term]
    )

    scored = []
    for index, document in enumerate(documents):
        score = sum(
            (1 + math.log(document[term]))
            * (math.log(1 + len(chunks) / (1 + document_frequency[term])))
            for term in set(terms)
            if document[term]
        )
        if score:
            scored.append((score, index))

    scored.sort(reverse=True)
    if not scored:
        return ""
    return "\n\n".join(chunks[index] for _, index in scored[:limit])
