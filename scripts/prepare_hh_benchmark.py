"""Prepare 50 reproducibly selected real vacancy cards and metadata-derived labels."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

EMPLOYMENT = {
    "полная": "full_time",
    "частичная": "part_time",
    "проектная работа": "contract",
    "проект": "contract",
    "стажировка": "internship",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    with args.source.open(encoding="utf-8-sig", newline="") as stream:
        rows = {}
        for item in csv.DictReader(stream):
            if item["id"].isdigit() and item["name"].strip() and item["company"].strip():
                rows.setdefault(item["id"], item)
    ids = sorted(rows, key=lambda value: hashlib.sha256(f"schemaforge:{value}".encode()).digest())
    if len(ids) < 50:
        parser.error("Source must contain at least 50 unique vacancies with a title and employer")
    args.directory.mkdir(parents=True, exist_ok=True)
    with (
        (args.directory / "hh50.jsonl").open("w", encoding="utf-8") as inputs,
        (args.directory / "hh50.gold.jsonl").open("w", encoding="utf-8") as labels,
    ):
        for identifier in ids[:50]:
            row = rows[identifier]
            currency = row["salary_currency"].strip().replace("RUR", "RUB")
            published = row["published"].split()[0] if row["published"].strip() else None
            skills = [skill.strip() for skill in row["key_skills"].split(",") if skill.strip()]
            employment = row["employment"].strip()
            salary_min = float(row["salary_from"] or 0) or None
            salary_max = float(row["salary_to"] or 0) or None
            gold = {
                "title": row["name"].strip(),
                "company": row["company"].strip(),
                "salary_min": salary_min,
                "salary_max": salary_max,
                "currency": currency if currency in {"RUB", "EUR", "USD"} else None,
                "employment_type": EMPLOYMENT.get(employment.casefold().removesuffix(" занятость")),
                "published_at": published,
                "skills": skills,
            }
            text = "\n".join(
                [
                    f"Вакансия: {gold['title']}. Работодатель: {gold['company']}.",
                    f"Зарплата: {row['salary_display'] or 'не указана'}.",
                    f"Занятость: {employment or 'не указана'}.",
                    f"Дата публикации: {published or 'не указана'}.",
                    f"Ключевые навыки: {', '.join(skills) or 'не указаны'}.",
                    f"Описание (начало): {' '.join(row['description'].split())[:350]}",
                ]
            )
            input_row = {
                "id": identifier,
                "text": text,
                "source": f"https://hh.ru/vacancy/{identifier}",
            }
            inputs.write(json.dumps(input_row, ensure_ascii=False) + "\n")
            labels.write(json.dumps({"id": identifier, "gold": gold}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
