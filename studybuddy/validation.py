"""Checks on everything a user sends. Each returns a clean value or raises BadInput."""
from datetime import date


class BadInput(ValueError):
    """The message is shown to the user."""


def text(value, label, max_length, required=True):
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise BadInput(f"{label} must be text.")
    value = " ".join(value.split())
    if required and not value:
        raise BadInput(f"{label} can't be empty.")
    if len(value) > max_length:
        raise BadInput(f"{label} can be at most {max_length} characters.")
    return value


def iso_date(value):
    try:
        parsed = date.fromisoformat(value or "")
    except (TypeError, ValueError):
        raise BadInput("Pick a valid date.")
    if not 2000 <= parsed.year <= 2100:
        raise BadInput("Pick a valid date.")
    return parsed.isoformat()


def hours_as_minutes(value, label, low, high):
    try:
        hours = float(value)
    except (TypeError, ValueError):
        raise BadInput(f"{label} must be a number.")
    if not low <= hours <= high:  # also refuses "nan"
        raise BadInput(f"{label} must be between {low} and {high} hours.")
    return round(hours * 60)
