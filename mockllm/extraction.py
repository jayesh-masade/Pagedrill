"""Canned structured extraction for support tickets (JSON mode)."""
import json
import re

_TICKET_BLOCK_RE = re.compile(r'"""\s*(.*?)\s*"""', re.DOTALL)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_ACTION_PREFIXES = ("please", "can you", "could you", "we need")

_PLANS = ("Enterprise", "Scale", "Team", "Starter")
_REQUESTED_KEYS_RE = re.compile(r"keys?:\s*([a-z_][a-z_,\s]*?)\.", re.IGNORECASE)
# Other names a prompt might use for the same field; a model fills these in just as well.
_ALIASES = {
    "id": "ticket_id", "email": "customer_email", "title": "summary", "subject": "summary",
    "area": "product_area", "category": "product_area", "errors": "error_codes",
    "actions": "requested_actions", "action_items": "requested_actions",
    "priority": "severity", "urgency": "severity",
}
_AREAS = (
    ("billing", ("invoice", "charge", "refund", "billing", "payment", "seat")),
    ("authentication", ("sso", "login", "saml", "password", "api key", "token")),
    ("api", ("api", "rate limit", "webhook", "sdk")),
    ("destinations", ("destination", "warehouse", "snowflake", "bigquery", "redshift")),
    ("connectors", ("connector", "replication slot", "cdc", "binlog")),
    ("pipelines", ("pipeline", "sync", "schedule", "backfill")),
)
_SEVERITIES = (
    ("critical", ("outage", "data loss", "production is down")),
    ("high", ("urgent", "blocked", "failing", "stuck", "cannot")),
    ("medium", ("slow", "intermittent", "delayed", "sometimes")),
)


def _header(text: str, name: str) -> str | None:
    match = re.search(rf"^{name}:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else None


def _first_keyword_match(text: str, table, default: str) -> str:
    lowered = text.lower()
    for label, keywords in table:
        if any(re.search(rf"\b{re.escape(keyword)}s?\b", lowered) for keyword in keywords):
            return label
    return default


def ticket_text(prompt: str) -> str:
    match = _TICKET_BLOCK_RE.search(prompt)
    return match.group(1) if match else prompt


def requested_keys(instructions: str) -> list[str] | None:
    """Key names the prompt asks for ("... keys: a, b, c."), or None if it does not say."""
    match = _REQUESTED_KEYS_RE.search(instructions)
    if not match:
        return None
    return [key.strip() for key in match.group(1).replace("\n", " ").split(",") if key.strip()]


def extract(prompt: str, keys: list[str] | None = None, omit: tuple[str, ...] = ()) -> str:
    """JSON extraction of a ticket. `keys` are the key names the prompt asked for (default: all
    canonical fields); unknown names come back as null. `omit` drops keys from the output."""
    text = ticket_text(prompt)
    body = text.split("\n\n", 1)[1] if "\n\n" in text else text
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(" ".join(body.split())) if s.strip()]
    ticket_id = re.search(r"\bTKT-\d{4,6}\b", text)
    email = _EMAIL_RE.search(text)
    plan = _header(text, "plan")
    result = {
        "ticket_id": ticket_id.group(0) if ticket_id else None,
        "customer_email": email.group(0) if email else None,
        "workspace": _header(text, "workspace"),
        "plan": plan if plan in _PLANS else None,
        "summary": _header(text, "subject") or (sentences[0] if sentences else ""),
        "product_area": _first_keyword_match(text, _AREAS, "other"),
        "error_codes": sorted(set(re.findall(r"\bHAL-\d{4}\b", text))),
        "requested_actions": [s for s in sentences if s.lower().startswith(_ACTION_PREFIXES)],
        "severity": _first_keyword_match(text, _SEVERITIES, "low"),
    }
    if keys is not None:
        result = {key: result.get(_ALIASES.get(key, key)) for key in keys}
    return json.dumps({key: value for key, value in result.items() if key not in omit})
