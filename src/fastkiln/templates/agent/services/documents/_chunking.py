"""Splitting a text into passages small enough to embed and to quote."""


def split_text(text: str, size: int = 1000, overlap: int = 150) -> list[str]:
    """Split `text` into chunks of at most `size` characters, each starting with the end of the last.

    Chunks break between words. The overlap (at most `overlap` characters) keeps a sentence that
    straddles a break findable from either side. A single word longer than `size` becomes a chunk
    of its own, the one case where a chunk is longer than `size`.
    """
    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for word in text.split():
        if current and length + 1 + len(word) > size:
            chunks.append(" ".join(current))
            current = _tail(current, overlap)
            length = len(" ".join(current))
        length += len(word) + (1 if current else 0)
        current.append(word)
    if current:
        chunks.append(" ".join(current))
    return chunks


def _tail(words: list[str], limit: int) -> list[str]:
    """The last words of `words` that fit in `limit` characters."""
    tail: list[str] = []
    length = 0
    for word in reversed(words):
        if length + len(word) + (1 if tail else 0) > limit:
            break
        length += len(word) + (1 if tail else 0)
        tail.insert(0, word)
    return tail
