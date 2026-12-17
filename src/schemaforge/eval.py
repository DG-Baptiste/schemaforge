"""ID-aligned extraction evaluation against independently labeled records."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any

from pydantic import BaseModel

from schemaforge.errors import SchemaForgeError
from schemaforge.models import OutputRecord


class GoldRecord(BaseModel):
    id: str | int
    gold: dict[str, Any]


@dataclass(frozen=True)
class FieldMetrics:
    correct: int
    predicted: int
    expected: int
    precision: float | None
    recall: float | None


@dataclass(frozen=True)
class EvaluationMetrics:
    records: int
    first_pass_valid_rate: float
    final_valid_rate: float
    mean_attempts: float
    fields: dict[str, FieldMetrics]


def read_gold(path: Path) -> list[GoldRecord]:
    try:
        return [
            GoldRecord.model_validate_json(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except (ValueError, OSError) as exc:
        raise SchemaForgeError(f"Cannot read gold records from {path}: {exc}") from exc


def check_ids(actual_ids: Iterable[str | int | None], gold: list[GoldRecord]) -> None:
    actual = list(actual_ids)
    expected = [record.id for record in gold]
    if not actual or None in actual or len(actual) != len(set(actual)):
        raise SchemaForgeError("Evaluation needs non-empty, unique input/prediction IDs")
    if len(expected) != len(set(expected)):
        raise SchemaForgeError("Duplicate gold IDs")
    if set(actual) != set(expected):
        raise SchemaForgeError("Evaluation input/prediction and gold ID sets must match")


def _canonical(value: Any, *, unordered: bool = False) -> Any:
    if isinstance(value, str):
        return " ".join(unicodedata.normalize("NFKC", value).casefold().split()) or None
    if isinstance(value, list):
        if unordered and all(isinstance(item, str) for item in value):
            return frozenset(filter(None, map(_canonical, value))) or None
        return value or None
    return value


def evaluate_predictions(
    predictions: list[OutputRecord], gold: list[GoldRecord], field_names: Iterable[str]
) -> EvaluationMetrics:
    check_ids((record.id for record in predictions), gold)
    by_id = {record.id: record for record in predictions}
    fields = {}
    for field in field_names:
        correct = predicted = expected = 0
        for reference in gold:
            row = by_id[reference.id]
            unordered = field == "skills"
            actual_value = (
                _canonical((row.data or {}).get(field), unordered=unordered) if row.ok else None
            )
            gold_value = _canonical(reference.gold.get(field), unordered=unordered)
            predicted += actual_value is not None
            expected += gold_value is not None
            correct += actual_value is not None and actual_value == gold_value
        fields[field] = FieldMetrics(
            correct,
            predicted,
            expected,
            correct / predicted if predicted else None,
            correct / expected if expected else None,
        )
    count = len(predictions)
    return EvaluationMetrics(
        records=count,
        first_pass_valid_rate=sum(row.ok and row.attempts == 1 for row in predictions) / count,
        final_valid_rate=sum(row.ok for row in predictions) / count,
        mean_attempts=mean(row.attempts for row in predictions),
        fields=fields,
    )
