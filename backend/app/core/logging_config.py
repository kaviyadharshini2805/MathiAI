"""Structured JSON logging with basic sensitive-data redaction."""
import json
import logging
import re
from datetime import datetime, timezone

_SECRET_RE = re.compile(
    r"(Bearer\s+[A-Za-z0-9\-._~+/]+=*|AIza[0-9A-Za-z\-_]{20,}|sk-[0-9A-Za-z]{20,}|\"password\"\s*:\s*\"[^\"]*\")",
    re.IGNORECASE,
)


class RedactingJSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        msg = _SECRET_RE.sub("[REDACTED]", record.getMessage())
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": msg,
        }
        if record.exc_info:
            payload["exc"] = _SECRET_RE.sub("[REDACTED]", self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    lvl = getattr(logging, (level or "INFO").upper(), logging.INFO)
    root.setLevel(lvl)
    if not any(isinstance(getattr(h, "formatter", None), RedactingJSONFormatter) for h in root.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(RedactingJSONFormatter())
        root.handlers = [handler]
