"""Field-level precision and recall evaluation for a JSONL gold file."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from schemaforge.models import InputRecord


@dataclass(frozen=True)
class EvaluationMetrics:
    records: int
    precision: float
    recall: float
    valid_response_rate: float


def evaluate_predictions(
    inputs: list[InputRecord], predictions: list[dict[str, Any] | None], gold: list[dict[str, Any]]
) -> EvaluationMetrics:
    """Compare normalized field values across records."""
    if not (len(inputs) == len(predictions) == len(gold)):
        raise ValueError("inputs, predictions and gold must have equal lengths")
    predicted_fields = 0
    correct_fields = 0
    gold_fields = 0
    valid = 0
    for prediction, expected in zip(predictions, gold, strict=True):
        if prediction is not None:
            valid += 1
        prediction = prediction or {}
        for key, value in prediction.items():
            if value is not None:
                predicted_fields += 1
                if value == expected.get(key):
                    correct_fields += 1
        gold_fields += sum(value is not None for value in expected.values())
    return EvaluationMetrics(
        records=len(inputs),
        precision=correct_fields / predicted_fields if predicted_fields else 0.0,
        recall=correct_fields / gold_fields if gold_fields else 0.0,
        valid_response_rate=valid / len(inputs) if inputs else 0.0,
    )


def compare_modes(
    results: dict[str, tuple[list[InputRecord], list[dict[str, Any] | None], list[dict[str, Any]]]],
) -> dict[str, EvaluationMetrics]:
    """Evaluate free JSON, JSON mode and guided-schema results side by side."""
    return {
        mode: evaluate_predictions(inputs, predictions, gold)
        for mode, (inputs, predictions, gold) in results.items()
    }
