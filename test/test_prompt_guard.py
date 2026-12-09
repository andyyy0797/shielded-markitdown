import sys
from collections.abc import Iterator

import pytest

from shielded_markitdown import prompt_guard
from shielded_markitdown.exceptions import MissingOptionalDependencyError
from shielded_markitdown.prompt_guard import (
    _benign_index,
    clear_scanner_cache,
    create_scanner,
)


@pytest.fixture(autouse=True)
def _reset_scanner_cache() -> Iterator[None]:
    clear_scanner_cache()
    yield
    clear_scanner_cache()


def test_create_scanner_caches_by_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel = object()
    calls: list[tuple[str, str]] = []

    def fake_create(backend: str, model_id: str, **kwargs: object) -> object:
        calls.append((backend, model_id))
        return sentinel

    monkeypatch.setattr(prompt_guard, "_create_scanner", fake_create)

    first = create_scanner()
    second = create_scanner()

    assert first is sentinel
    assert second is sentinel
    assert len(calls) == 1


def test_create_scanner_can_bypass_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []

    def fake_create(backend: str, model_id: str, **kwargs: object) -> object:
        calls.append(1)
        return object()

    monkeypatch.setattr(prompt_guard, "_create_scanner", fake_create)

    create_scanner(use_cache=False)
    create_scanner(use_cache=False)

    assert len(calls) == 2


def test_benign_index_uses_benign_label() -> None:
    assert _benign_index({0: "MALICIOUS", 1: "BENIGN"}) == 1


def test_benign_index_accepts_generic_label_zero() -> None:
    assert _benign_index({0: "LABEL_0", 1: "LABEL_1"}) == 0


def test_benign_index_falls_back_to_zero() -> None:
    assert _benign_index({0: "FOO", 1: "BAR"}) == 0


def test_benign_index_defaults_to_zero_without_metadata() -> None:
    assert _benign_index(None) == 0
    assert _benign_index({}) == 0


def test_create_scanner_raises_without_deps(monkeypatch: pytest.MonkeyPatch) -> None:
    for module in ("transformers", "optimum", "torch", "numpy"):
        monkeypatch.setitem(sys.modules, module, None)

    with pytest.raises(MissingOptionalDependencyError):
        create_scanner()
