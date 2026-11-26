CHUNK_SIZE = 500
CHUNK_OVERLAP = 100


def chunk_text(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[tuple[int, int, str]]:
    """Return (start_char, end_char, chunk_text) tuples."""

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")

    if overlap < 0:
        raise ValueError("overlap cannot be negative.")

    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size.")

    if not text:
        return []

    if len(text) <= chunk_size:
        return [(0, len(text), text)]

    chunks = []
    step = chunk_size - overlap

    for start in range(0, len(text), step):
        end = min(start + chunk_size, len(text))
        chunk = text[start:end]

        if chunk:
            chunks.append((start, end, chunk))

    return chunks


def chunk_pages(pages: list[tuple[int, str]]) -> list[dict]:
    """
    Convert page text into chunk records.

    Each page starts its own zero-based chunk_index.
    """

    results = []

    for page_number, text in pages:
        page_chunks = chunk_text(text)

        for chunk_index, (start, end, chunk) in enumerate(page_chunks):
            results.append(
                {
                    "page_number": page_number,
                    "chunk_index": chunk_index,
                    "text": chunk,
                    "start_char": start,
                    "end_char": end,
                    "char_count": len(chunk),
                }
            )

    return results