"""Structured JSON logs and Prometheus metrics for the service."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import TextIO

from prometheus_client import Counter, Gauge, Histogram

# Attributes every LogRecord has; anything else on the record is an extra field to emit.
_STANDARD = set(logging.LogRecord("x", 0, "x", 0, "", None, None).__dict__) | {
    "message", "asctime", "taskName"
}  # fmt: skip


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        fields: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        fields.update({k: v for k, v in record.__dict__.items() if k not in _STANDARD})
        if record.exc_info:
            fields["exception"] = self.formatException(record.exc_info)
        return json.dumps(fields, default=str)


class CurrentStderrHandler(logging.StreamHandler):  # type: ignore[type-arg]
    """A StreamHandler that writes to whatever `sys.stderr` is when a record is emitted.

    `logging.StreamHandler(sys.stderr)` keeps the object it was given, so a handler added once
    per process keeps writing to the first stderr it saw after `sys.stderr` has been replaced
    (issue #48: pytest's `capsys` replaces it per test, and `configure_logging` is idempotent).
    """

    def __init__(self) -> None:
        super().__init__()

    @property
    def stream(self) -> TextIO:
        return sys.stderr

    @stream.setter
    def stream(self, value: TextIO) -> None:
        pass  # always the current sys.stderr; what StreamHandler's __init__ sets is ignored


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """JSON lines on the current stderr for everything under the 'uasw' logger; idempotent."""
    logger = logging.getLogger("uasw")
    if not any(isinstance(h.formatter, JsonFormatter) for h in logger.handlers):
        handler = CurrentStderrHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger


HTTP_REQUESTS = Counter(
    "uasw_http_requests_total", "HTTP requests handled", ["method", "path", "status"]
)
HTTP_LATENCY = Histogram(
    "uasw_http_request_seconds", "HTTP request latency in seconds", ["method", "path"]
)
FLIGHTS_STORED = Gauge("uasw_flights_stored", "Flight records in the store")
FINDINGS = Gauge("uasw_findings", "Reconciliation findings across the fleet, by kind", ["kind"])
AIRCRAFT_BY_STATUS = Gauge(
    "uasw_aircraft_by_status", "Aircraft per computed board state (civil vocabulary)", ["status"]
)
DUE_ITEMS = Gauge(
    "uasw_due_items", "Life and inspection items across the fleet, by state", ["state"]
)
# A scraper sends no as_of and reads no header, so the date is a series of its own (issue
# #179): one sample, 1, whose labels are the date and the offset it is the date at.
CALENDAR_COUNTED_TO = Gauge(
    "uasw_calendar_counted_to",
    "The date the calendar items behind uasw_aircraft_by_status and uasw_due_items are "
    "counted to: the date at UTC+14:00, the latest local date anywhere, when they were last "
    "computed, so that no reader's own date is later. They are computed again on a scrape "
    "once that date has changed.",
    ["date", "utc_offset"],
)
