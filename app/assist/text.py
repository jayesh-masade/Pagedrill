"""Small text helpers shared by ingestion, reranking and prompt building."""
import re

_WORD_RE = re.compile(r"[a-z0-9]+")
_TOKEN_RE = re.compile(r"\w+|[^\w\s]")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

STOPWORDS = frozenset(
    """a an and are as at be by can do does for from how i in is it my of on or our that the
    this to was we what when where which who will with you your""".split()
)


def keywords(text: str) -> set[str]:
    return {word for word in _WORD_RE.findall(text.lower()) if word not in STOPWORDS}


def estimate_tokens(text: str) -> int:
    """Approximate the model's token count (one token per word or punctuation mark)."""
    return len(_TOKEN_RE.findall(text))


def normalize_question(question: str) -> str:
    return " ".join(question.lower().split())


def chunk_text(text: str, max_words: int) -> list[str]:
    """Split text into chunks of whole sentences, each at most max_words long where possible."""
    chunks: list[str] = []
    current: list[str] = []
    count = 0
    for sentence in _SENTENCE_SPLIT_RE.split(text.strip()):
        words = len(sentence.split())
        if current and count + words > max_words:
            chunks.append(" ".join(current))
            current, count = [], 0
        current.append(sentence)
        count += words
    if current:
        chunks.append(" ".join(current))
    return chunks
