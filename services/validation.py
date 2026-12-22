"""Validation of query-string input for the API. Raises ValueError with a readable message."""
from datetime import datetime, timezone

from database.database import SORT_OPTIONS, STATUS_HIGH, STATUS_NORMAL

_STATUS_LOOKUP = {
    "normal": STATUS_NORMAL,
    "high": STATUS_HIGH,
    "high traffic": STATUS_HIGH,
}
MAX_SEARCH_LENGTH = 50


def parse_iso_utc(value, field):
    """Parse an ISO date/time and return UTC text 'YYYY-MM-DDTHH:MM:SS' (or None if blank).

    Input without a time zone is treated as UTC.
    """
    if value is None or not str(value).strip():
        return None
    text = str(value).strip()
    if len(text) > 40:
        raise ValueError(f"'{field}' is not a valid date/time.")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(
            f"'{field}' must be an ISO date/time such as 2026-10-24T09:30:00Z."
        ) from None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc)
    return parsed.strftime("%Y-%m-%dT%H:%M:%S")


def parse_range(args):
    start = parse_iso_utc(args.get("start"), "start")
    end = parse_iso_utc(args.get("end"), "end")
    if start and end and start > end:
        raise ValueError("'start' must be earlier than 'end'.")
    return start, end


def _parse_int(args, name, default, minimum, maximum):
    raw = args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"'{name}' must be a whole number.") from None
    if value < minimum or value > maximum:
        raise ValueError(f"'{name}' must be between {minimum} and {maximum}.")
    return value


def parse_filters(args):
    """Validate status / search / start / end and return a filters dict."""
    start, end = parse_range(args)
    status = None
    raw_status = (args.get("status") or "").strip().lower()
    if raw_status and raw_status != "all":
        status = _STATUS_LOOKUP.get(raw_status)
        if status is None:
            raise ValueError("'status' must be 'Normal', 'High Traffic' or 'all'.")
    search = (args.get("search") or "").strip()
    if len(search) > MAX_SEARCH_LENGTH:
        raise ValueError(f"'search' must be at most {MAX_SEARCH_LENGTH} characters.")
    return {"status": status, "search": search or None, "start": start, "end": end}


def parse_history_args(args, max_per_page=100):
    sort = args.get("sort") or "time_desc"
    if sort not in SORT_OPTIONS:
        raise ValueError("'sort' must be one of: " + ", ".join(SORT_OPTIONS) + ".")
    return {
        "page": _parse_int(args, "page", 1, 1, 1_000_000),
        "per_page": _parse_int(args, "per_page", 25, 1, max_per_page),
        "filters": parse_filters(args),
        "sort": sort,
    }
