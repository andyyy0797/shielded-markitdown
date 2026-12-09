import re
from collections.abc import Callable, Iterable, Iterator

_BOUNDARY = re.compile(r"(?<=[.!?])\s+|\n\s*\n|\n")
_WORD = re.compile(r"\S+\s*")


def iter_spans(
    text: str, chunk_size: int, chunk_overlap: int
) -> Iterator[tuple[int, int, str]]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("chunk_overlap must be between zero and chunk_size")

    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        yield start, end, text[start:end]
        if end == len(text):
            break
        start = end - chunk_overlap


def split_text(text: str, chunk_size: int, chunk_overlap: int) -> Iterator[str]:
    for _start, _end, chunk in iter_spans(text, chunk_size, chunk_overlap):
        yield chunk


def merge_ranges(ranges: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(ranges):
        if start >= end:
            continue
        if merged and start <= merged[-1][1]:
            previous_start, previous_end = merged[-1]
            merged[-1] = (previous_start, max(previous_end, end))
        else:
            merged.append((start, end))
    return merged


def _segment_spans(text: str) -> Iterator[tuple[int, int]]:
    start = 0
    for match in _BOUNDARY.finditer(text):
        end = match.end()
        if end > start:
            yield start, end
        start = end
    if start < len(text):
        yield start, len(text)


def iter_sentences(text: str) -> Iterator[tuple[int, int]]:
    """Yield ``(start, end)`` spans split on paragraph and sentence boundaries."""
    yield from _segment_spans(text)


def _word_spans(text: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    for match in _WORD.finditer(text, start, end):
        yield match.start(), match.end()


def _atoms(
    text: str, count_tokens: Callable[[str], int], max_tokens: int
) -> Iterator[tuple[int, int]]:
    for start, end in _segment_spans(text):
        if start >= end:
            continue
        if count_tokens(text[start:end]) <= max_tokens:
            yield start, end
        else:
            yield from _word_spans(text, start, end)


def chunk_by_tokens(
    text: str,
    count_tokens: Callable[[str], int],
    max_tokens: int,
) -> Iterator[tuple[int, int, str]]:
    """Chunk ``text`` so each chunk fits within ``max_tokens`` tokens.

    Splits on paragraph, sentence, then word boundaries and greedily packs the
    resulting atoms. A single atom larger than ``max_tokens`` is emitted on its
    own (the scanner truncates it). Yields ``(start, end, chunk)`` with character
    offsets so callers can redact by span.
    """
    if max_tokens <= 0:
        raise ValueError("max_tokens must be greater than zero")

    atoms = [
        (start, end, count_tokens(text[start:end]))
        for start, end in _atoms(text, count_tokens, max_tokens)
    ]

    index = 0
    while index < len(atoms):
        start = atoms[index][0]
        total = 0
        cursor = index
        while cursor < len(atoms):
            if cursor != index and total + atoms[cursor][2] > max_tokens:
                break
            total += atoms[cursor][2]
            cursor += 1
        end = atoms[cursor - 1][1]
        yield start, end, text[start:end]
        index = cursor
