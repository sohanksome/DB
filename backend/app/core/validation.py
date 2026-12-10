"""Parsing and validation of request parameters (all failures -> 422)."""

import json
import re
from datetime import date, datetime
from typing import Any

from flask import Request

from app.core.errors import InvalidJson, InvalidParameter

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def parse_date(value: Any, name: str = "date") -> date:
    if not isinstance(value, str) or not DATE_RE.match(value):
        raise InvalidParameter(f"{name} must be YYYY-MM-DD")
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise InvalidParameter(f"{name} is not a valid date") from None


def parse_time(value: Any, name: str) -> str:
    if not isinstance(value, str) or not TIME_RE.match(value):
        raise InvalidParameter(f"{name} must be HH:MM")
    return value


def require_str(source: dict, name: str) -> str:
    value = source.get(name)
    if not isinstance(value, str) or value.strip() == "":
        raise InvalidParameter(f"{name} is required")
    return value.strip()


def optional_str(source: dict, name: str) -> str | None:
    value = source.get(name)
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    if not isinstance(value, str):
        raise InvalidParameter(f"{name} must be a string")
    return value.strip()


def json_body(request: Request) -> dict:
    """Parse the request body as a JSON object (400 if it is not valid JSON)."""
    raw = request.get_data(as_text=True)
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        raise InvalidJson("request body is not valid JSON") from None
    if not isinstance(data, dict):
        raise InvalidParameter("request body must be a JSON object")
    return data
