"""Deterministic post-processing for common textual fields."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

_WHITESPACE = re.compile(r"\s+")
_PHONE_CHARS = re.compile(r"[^\d+]")
_EMAIL_KEY = re.compile(r"(^|_)email($|_)", re.IGNORECASE)
_PHONE_KEY = re.compile(r"(^|_)(phone|telephone|mobile)($|_)", re.IGNORECASE)
_SALARY_KEY = re.compile(r"salary|pay|income|зарплат", re.IGNORECASE)
_DATE_KEY = re.compile(r"date|published|created|дата", re.IGNORECASE)
_SALARY_VALUE = re.compile(
    r"^\s*([0-9][0-9\s]*(?:[.,][0-9]+)?)\s*(тыс\.?|тысяч|k|к)?\s*$", re.IGNORECASE
)
_RUSSIAN_MONTHS = {
    "января": 1,
    "февраля": 2,
    "марта": 3,
    "апреля": 4,
    "мая": 5,
    "июня": 6,
    "июля": 7,
    "августа": 8,
    "сентября": 9,
    "октября": 10,
    "ноября": 11,
    "декабря": 12,
}


def normalize_data(value: Any, key: str = "") -> Any:
    """Recursively normalize strings while preserving unknown schema shapes."""
    if isinstance(value, dict):
        return {item_key: normalize_data(item, item_key) for item_key, item in value.items()}
    if isinstance(value, list):
        return [normalize_data(item, key) for item in value]
    if not isinstance(value, str):
        return value

    normalized = _WHITESPACE.sub(" ", value).strip()
    if _EMAIL_KEY.search(key):
        return normalized.lower()
    if _PHONE_KEY.search(key):
        return _PHONE_CHARS.sub("", normalized)
    if _SALARY_KEY.search(key):
        match = _SALARY_VALUE.match(normalized)
        if match:
            number = float(match.group(1).replace(" ", "").replace(",", "."))
            if match.group(2):
                number *= 1000
            return int(number) if number.is_integer() else number
    if _DATE_KEY.search(key):
        for pattern in ("%d.%m.%Y", "%d-%m-%Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(normalized, pattern).date().isoformat()
            except ValueError:
                pass
        russian = re.fullmatch(r"(\d{1,2})\s+([а-яё]+)\s+(\d{4})", normalized.lower())  # noqa: RUF001
        if russian and russian.group(2) in _RUSSIAN_MONTHS:
            return (
                datetime(
                    int(russian.group(3)), _RUSSIAN_MONTHS[russian.group(2)], int(russian.group(1))
                )
                .date()
                .isoformat()
            )
    return normalized
