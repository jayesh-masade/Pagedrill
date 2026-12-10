"""Deterministic toy tokenizer: one token per word or punctuation mark."""
import re

_TOKEN_RE = re.compile(r"\w+|[^\w\s]")


def count(text: str) -> int:
    return len(_TOKEN_RE.findall(text))


def truncate(text: str, max_tokens: int) -> tuple[str, bool]:
    """Cut text after max_tokens tokens. Returns (text, was_truncated)."""
    for n, match in enumerate(_TOKEN_RE.finditer(text)):
        if n >= max_tokens:
            return text[: match.start()].rstrip(), True
    return text, False


def pieces(text: str) -> list[str]:
    """Split text into streamable pieces that concatenate back to the original."""
    return re.findall(r"\s*\S+\s*", text) or ([text] if text else [])
