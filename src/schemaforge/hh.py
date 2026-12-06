"""Small adapter for the public HeadHunter vacancies API."""

from __future__ import annotations

import httpx

from schemaforge.models import InputRecord


def search_vacancies(query: str, area: int = 1, pages: int = 1) -> list[InputRecord]:
    """Fetch public vacancy cards and convert them to extractor input records."""
    records: list[InputRecord] = []
    with httpx.Client(timeout=30, headers={"User-Agent": "schemaforge/0.1"}) as client:
        for page in range(pages):
            response = client.get(
                "https://api.hh.ru/vacancies",
                params={"text": query, "area": area, "page": page, "per_page": 100},
            )
            response.raise_for_status()
            for item in response.json().get("items", []):
                salary = item.get("salary") or {}
                salary_text = ""
                if salary:
                    salary_text = (
                        f" Зарплата: {salary.get('from') or ''}-{salary.get('to') or ''} "
                        f"{salary.get('currency') or ''}."
                    )
                snippets = item.get("snippet") or {}
                text = " ".join(
                    part
                    for part in [
                        item.get("name"),
                        item.get("employer", {}).get("name"),
                        snippets.get("requirement"),
                        snippets.get("responsibility"),
                        salary_text,
                    ]
                    if part
                )
                records.append(InputRecord(id=item.get("id"), text=text))
    return records
