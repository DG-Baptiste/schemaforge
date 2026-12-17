from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from schemaforge.batch import AsyncBatchProcessor
from schemaforge.cli import _resolve_schema, _write_output
from schemaforge.domain import Vacancy
from schemaforge.errors import SchemaForgeError
from schemaforge.eval import GoldRecord, evaluate_predictions
from schemaforge.models import ExtractionResult, InputRecord, OutputRecord
from schemaforge.schema_loader import compile_model, load_schema


def test_vacancy_validators() -> None:
    vacancy = Vacancy(title="Engineer", company="Acme", salary_min=10, salary_max=20)
    assert vacancy.salary_min == 10
    with pytest.raises(ValueError, match="salary_max"):
        Vacancy(title="Engineer", company="Acme", salary_min=20, salary_max=10)


def test_dynamic_yaml_schema(tmp_path: Path) -> None:
    path = tmp_path / "schema.yaml"
    path.write_text(
        "type: object\nproperties:\n  score:\n    type: number\n"
        "    minimum: 0\nrequired: [score]\n",
        encoding="utf-8",
    )
    schema = load_schema(path)
    model = compile_model(schema)
    assert model(score=2).score == 2
    with pytest.raises(ValueError):
        model(score=-1)


def test_evaluation_metrics() -> None:
    metrics = evaluate_predictions(
        [
            OutputRecord(id="c", ok=False, attempts=3),
            OutputRecord(id="b", ok=True, attempts=1, data={"title": "wrong"}),
            OutputRecord(id="a", ok=True, attempts=2, data={"skills": ["SQL", "python"]}),
        ],
        [
            GoldRecord(id="a", gold={"skills": ["Python", "SQL"]}),
            GoldRecord(id="b", gold={"title": "Engineer"}),
            GoldRecord(id="c", gold={"title": "Analyst"}),
        ],
        ["skills", "title", "company"],
    )
    assert metrics.records == 3
    assert metrics.fields["skills"].precision == metrics.fields["skills"].recall == 1
    assert metrics.fields["title"].precision == metrics.fields["title"].recall == 0
    assert metrics.fields["title"].expected == 2
    assert metrics.fields["company"].precision is None
    assert metrics.first_pass_valid_rate == pytest.approx(1 / 3)
    assert metrics.final_valid_rate == pytest.approx(2 / 3)
    assert metrics.mean_attempts == 2


@pytest.mark.parametrize("ids", [["a", "a"], ["a", "c"], ["a", None]])
def test_evaluation_rejects_bad_ids(ids: list[str | None]) -> None:
    gold = [GoldRecord(id=identifier, gold={}) for identifier in ("a", "b")]
    predictions = [OutputRecord(id=identifier, ok=False, attempts=1) for identifier in ids]
    with pytest.raises(SchemaForgeError, match=r"IDs|ID sets"):
        evaluate_predictions(predictions, gold, ["skills"])


def test_nullable_date_validates_but_remains_required() -> None:
    schema = {
        "properties": {"date": {"type": ["string", "null"], "format": "date"}},
        "required": ["date"],
    }
    model = compile_model(schema)
    assert model(date=None).date is None
    with pytest.raises(ValueError):
        model()
    with pytest.raises(ValueError):
        model(date="2026-02-30")


class FakeExtractor:
    max_retries = 2

    def extract(self, text: str, schema: dict[str, object]) -> ExtractionResult:
        return ExtractionResult(data={"value": text}, attempts=1)


def test_async_batch_checkpoint(tmp_path: Path) -> None:
    checkpoint = tmp_path / "checkpoint.jsonl"
    records = [InputRecord(id="1", text="one"), InputRecord(id="2", text="two")]
    processor = AsyncBatchProcessor(
        FakeExtractor(),  # type: ignore[arg-type]
        {},
        max_concurrency=2,
        checkpoint_path=checkpoint,
    )
    results, stats = asyncio.run(processor.process(records))
    assert len(results) == 2
    assert stats.succeeded == 2
    assert stats.resumed == 0
    results_again, stats_again = asyncio.run(processor.process(records))
    assert len(results_again) == 2
    assert stats_again.resumed == 2


def test_cli_helpers(tmp_path: Path) -> None:
    schema_path = tmp_path / "schema.json"
    schema_path.write_text('{"type":"object"}', encoding="utf-8")
    assert _resolve_schema(schema_path) == schema_path
    output = tmp_path / "records.jsonl"
    _write_output([OutputRecord(id="1", ok=True, data={"x": 1}, attempts=1)], output, "jsonl")
    assert output.exists()
