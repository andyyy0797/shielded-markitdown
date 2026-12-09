"""Prompt-injection scanning via Meta Prompt Guard models.

The default backend (``TransformersPromptScanner``) requires the
``shielded-markitdown[guard]`` extra. An ONNX backend is available through the
``shielded-markitdown[onnx]`` extra when ONNX weights are published for the
configured model.

Model weights are downloaded once and cached by Hugging Face. Scanners are also
cached per process (see :func:`create_scanner`) so repeated conversions reuse the
same in-memory model instead of reloading it.
"""

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal, Protocol

from shielded_markitdown.exceptions import MissingOptionalDependencyError

# Ungated community mirrors of Meta's gated weights.
DEFAULT_MODEL_ID = "project-free-llama/Llama-Prompt-Guard-2-86M"
PG2_22M = "project-free-llama/Llama-Prompt-Guard-2-22M"
# Official (gated) ids, for users who accepted the Llama 4 license.
PG2_86M_OFFICIAL = "meta-llama/Llama-Prompt-Guard-2-86M"
PROMPT_GUARD_V1 = "meta-llama/Prompt-Guard-86M"

_BENIGN_LABELS = {"BENIGN", "LABEL_0", "0"}
_MALICIOUS_LABELS = {"MALICIOUS", "INJECTION", "JAILBREAK", "LABEL_1"}
_BATCH_SIZE = 16

_SCANNER_CACHE: dict[tuple[Any, ...], "PromptScanner"] = {}


class PromptScanner(Protocol):
    def score(self, text: str) -> float: ...


def _benign_index(id2label: dict[int, str] | None) -> int:
    # Some mirrors ship weights without `id2label`; binary Prompt Guard 2
    # classifiers use index 0 for BENIGN, which is the safe default here.
    if id2label:
        for index, label in id2label.items():
            if str(label).upper() in _BENIGN_LABELS:
                return int(index)
        for index, label in id2label.items():
            if str(label).upper() not in _MALICIOUS_LABELS:
                return int(index)
    return 0


class TransformersPromptScanner:
    def __init__(
        self,
        model_id: str = DEFAULT_MODEL_ID,
        *,
        device: str = "cpu",
        max_length: int = 512,
        local_files_only: bool = False,
    ) -> None:
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as error:
            raise MissingOptionalDependencyError(
                "Install the 'shielded-markitdown[guard]' extra to enable prompt scanning."
            ) from error

        self._torch = torch
        self._tokenizer = AutoTokenizer.from_pretrained(  # type: ignore[no-untyped-call]
            model_id, local_files_only=local_files_only
        )
        self._model = AutoModelForSequenceClassification.from_pretrained(
            model_id, local_files_only=local_files_only
        ).to(device)
        self._model.eval()
        self._device = device
        self._max_length = max_length
        self._benign_index = _benign_index(
            getattr(self._model.config, "id2label", None)
        )

    @property
    def benign_index(self) -> int:
        return self._benign_index

    def count_tokens(self, text: str) -> int:
        return len(self._tokenizer(text, add_special_tokens=False)["input_ids"])

    def score(self, text: str) -> float:
        return self.score_batch([text])[0]

    def score_batch(self, texts: Sequence[str]) -> list[float]:
        if not texts:
            return []
        scores: list[float] = []
        for start in range(0, len(texts), _BATCH_SIZE):
            batch = list(texts[start : start + _BATCH_SIZE])
            inputs = self._tokenizer(
                batch,
                return_tensors="pt",
                truncation=True,
                max_length=self._max_length,
                padding=True,
            ).to(self._device)
            with self._torch.no_grad():
                logits = self._model(**inputs).logits
            probabilities = self._torch.softmax(logits, dim=-1)
            scores.extend(
                float(1.0 - row[self._benign_index].item()) for row in probabilities
            )
        return scores


class OnnxPromptScanner:
    def __init__(
        self,
        model_id: str = DEFAULT_MODEL_ID,
        *,
        max_length: int = 512,
        local_files_only: bool = False,
    ) -> None:
        try:
            import numpy  # noqa: F401
            from optimum.onnxruntime import ORTModelForSequenceClassification
            from transformers import AutoTokenizer
        except ImportError as error:
            raise MissingOptionalDependencyError(
                "Install the 'shielded-markitdown[onnx]' extra to use the ONNX prompt scanner."
            ) from error

        self._model = ORTModelForSequenceClassification.from_pretrained(
            model_id, local_files_only=local_files_only
        )
        self._tokenizer = AutoTokenizer.from_pretrained(  # type: ignore[no-untyped-call]
            model_id, local_files_only=local_files_only
        )
        self._max_length = max_length
        self._benign_index = _benign_index(
            getattr(self._model.config, "id2label", None)
        )

    @property
    def benign_index(self) -> int:
        return self._benign_index

    def count_tokens(self, text: str) -> int:
        return len(self._tokenizer(text, add_special_tokens=False)["input_ids"])

    def score(self, text: str) -> float:
        return self.score_batch([text])[0]

    def score_batch(self, texts: Sequence[str]) -> list[float]:
        import numpy as np

        if not texts:
            return []
        scores: list[float] = []
        for start in range(0, len(texts), _BATCH_SIZE):
            batch = list(texts[start : start + _BATCH_SIZE])
            inputs = self._tokenizer(
                batch,
                truncation=True,
                max_length=self._max_length,
                return_tensors="np",
                padding=True,
            )
            logits = self._model(**inputs).logits
            if hasattr(logits, "detach"):
                logits = logits.detach().cpu().numpy()
            array = np.asarray(logits, dtype=np.float64)
            shifted = array - array.max(axis=-1, keepdims=True)
            probabilities = np.exp(shifted) / np.exp(shifted).sum(axis=-1, keepdims=True)
            scores.extend(
                float(1.0 - row[self._benign_index]) for row in probabilities
            )
        return scores


def _scanner_cache_key(
    backend: str, model_id: str, kwargs: dict[str, Any]
) -> tuple[Any, ...]:
    extras = tuple(sorted((key, repr(value)) for key, value in kwargs.items()))
    return (backend, model_id, extras)


def clear_scanner_cache() -> None:
    """Drop cached scanners (mainly useful in tests)."""
    _SCANNER_CACHE.clear()


def create_scanner(
    backend: Literal["auto", "transformers", "onnx"] = "auto",
    *,
    model_id: str = DEFAULT_MODEL_ID,
    use_cache: bool = True,
    **kwargs: Any,
) -> PromptScanner:
    if not use_cache:
        return _create_scanner(backend, model_id, **kwargs)

    key = _scanner_cache_key(backend, model_id, kwargs)
    cached = _SCANNER_CACHE.get(key)
    if cached is not None:
        return cached

    scanner = _create_scanner(backend, model_id, **kwargs)
    _SCANNER_CACHE[key] = scanner
    return scanner


def _create_scanner(
    backend: Literal["auto", "transformers", "onnx"],
    model_id: str,
    **kwargs: Any,
) -> PromptScanner:
    if backend == "transformers":
        return TransformersPromptScanner(model_id, **kwargs)
    if backend == "onnx":
        return OnnxPromptScanner(model_id, **kwargs)

    errors: list[Exception] = []
    try:
        return TransformersPromptScanner(model_id, **kwargs)
    except MissingOptionalDependencyError as error:
        errors.append(error)
    try:
        return OnnxPromptScanner(model_id, **kwargs)
    except MissingOptionalDependencyError as error:
        errors.append(error)

    raise MissingOptionalDependencyError(
        "No prompt-scanning backend is available. Install the "
        "'shielded-markitdown[guard]' or 'shielded-markitdown[onnx]' extra."
    ) from (errors[-1] if errors else None)


def export_onnx(
    model_id: str = DEFAULT_MODEL_ID, output_dir: str | Path = "onnx-model"
) -> Path:
    """Export a sequence-classification model to ONNX for ``OnnxPromptScanner``."""
    try:
        from optimum.exporters.onnx import main_export
    except ImportError as error:
        raise MissingOptionalDependencyError(
            "Install the 'shielded-markitdown[onnx]' extra to export ONNX models."
        ) from error

    destination = Path(output_dir)
    main_export(model_id, output=str(destination), task="text-classification")
    return destination


def export_onnx_main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="shielded-markitdown-export-onnx",
        description="Export a Prompt Guard model to ONNX.",
    )
    parser.add_argument("--model-id", default=DEFAULT_MODEL_ID)
    parser.add_argument("--output", default="onnx-model")
    args = parser.parse_args(argv)

    destination = export_onnx(args.model_id, args.output)
    print(destination)
