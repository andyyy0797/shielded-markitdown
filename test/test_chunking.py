import itertools

import pytest

from shielded_markitdown.chunking import (
    chunk_by_tokens,
    iter_sentences,
    iter_spans,
    merge_ranges,
    split_text,
)


def _words(text: str) -> int:
    return len(text.split())


def test_iter_spans_returns_indices() -> None:
    assert list(iter_spans("abcdefgh", 5, 2)) == [
        (0, 5, "abcde"),
        (3, 8, "defgh"),
    ]


def test_split_text_matches_iter_spans() -> None:
    assert list(split_text("abcdefgh", 5, 2)) == ["abcde", "defgh"]


def test_merge_ranges_merges_overlapping_and_adjacent() -> None:
    assert merge_ranges([(0, 5), (4, 8), (10, 12)]) == [(0, 8), (10, 12)]
    assert merge_ranges([(0, 5), (5, 10)]) == [(0, 10)]


def test_merge_ranges_drops_empty_ranges() -> None:
    assert merge_ranges([(2, 2), (3, 4)]) == [(3, 4)]


def test_iter_spans_rejects_invalid_overlap() -> None:
    with pytest.raises(ValueError, match="chunk_overlap"):
        list(iter_spans("abc", 5, 5))


def test_chunk_by_tokens_packs_under_budget() -> None:
    text = "One two. Three four. Five six."
    chunks = list(chunk_by_tokens(text, _words, max_tokens=4))

    assert [chunk for _start, _end, chunk in chunks] == [
        "One two. Three four. ",
        "Five six.",
    ]
    assert chunks[0][0] == 0
    assert chunks[-1][1] == len(text)
    for (_s1, end1, _c1), (start2, _e2, _c2) in itertools.pairwise(chunks):
        assert end1 == start2


def test_chunk_by_tokens_emits_oversized_atom_alone() -> None:
    text = "aaaaaaaaaa b"
    chunks = list(chunk_by_tokens(text, _words, max_tokens=1))

    assert chunks[0][2] == "aaaaaaaaaa "
    assert chunks[-1][2] == "b"


def test_chunk_by_tokens_rejects_nonpositive_budget() -> None:
    with pytest.raises(ValueError, match="max_tokens"):
        list(chunk_by_tokens("abc", _words, max_tokens=0))


def test_iter_sentences_splits_on_boundaries() -> None:
    text = "One. Two. Three."
    segments = [text[start:end] for start, end in iter_sentences(text)]
    assert segments == ["One. ", "Two. ", "Three."]
