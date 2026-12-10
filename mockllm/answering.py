"""Canned "reasoning" for the mock chat model.

The model is extractive: it reads the context blocks in the prompt and returns
the sentence that best matches the question. If nothing in the context matches
well enough it says it does not know. No answer key lives here, so answer
quality depends entirely on what the caller put in the prompt.
"""
import re

DONT_KNOW = "I don't know based on the provided context."
# What a model says when nothing in the context answers the question and nobody told it
# to admit that: a fluent, confident guess.
UNGROUNDED_GUESS = "It is typically 30 days, although the exact value can vary by plan."
MIN_SCORE = 0.5

_STOPWORDS = frozenset(
    """a an and are as at be by can could do does for from had has have how i if in into is it
    its long many may me much my of on or our should than that the their them there these they
    this to up us was we were what when where which who why will with would you your""".split()
)
_WORD_RE = re.compile(r"[a-z0-9]+")
_BLOCK_HEADER_RE = re.compile(r"^\[(\d+)\]\s*(.*)$")
_QUESTION_RE = re.compile(r"^question:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_CONTEXT_RE = re.compile(r"^context:\s*$", re.IGNORECASE | re.MULTILINE)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\[])")
_ADMIT_RE = re.compile(r"don.?t know|do not know|cannot answer|can.?t answer|not (?:in|contained in|found in) the context", re.I)


def _stem(word: str) -> str:
    if len(word) > 5 and word.endswith("ing"):
        return word[:-3]
    if len(word) > 4 and word.endswith("ed"):
        return word[:-2]
    if len(word) > 3 and word.endswith("es"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def content_words(text: str) -> set[str]:
    return {_stem(w) for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS}


def relevance(query: str, document: str) -> float:
    """Share of the query's content words that appear in the document (0 to 1)."""
    q_words = content_words(query)
    return len(q_words & content_words(document)) / len(q_words) if q_words else 0.0


def split_prompt(text: str) -> tuple[str, str]:
    """Return (context, question) from the last user message."""
    matches = list(_QUESTION_RE.finditer(text))
    if matches:
        question = matches[-1].group(1).strip()
        before = text[: matches[-1].start()]
    else:
        lines = [line for line in text.strip().splitlines() if line.strip()]
        question = lines[-1].strip() if lines else ""
        before = "\n".join(lines[:-1])
    marker = _CONTEXT_RE.search(before)
    context = before[marker.end():] if marker else before
    return context, question


def parse_blocks(context: str) -> list[tuple[str, str, str]]:
    """Return (label, title, body) for each '[n] title' block in the context."""
    blocks: list[tuple[str, str, list[str]]] = []
    for line in context.splitlines():
        header = _BLOCK_HEADER_RE.match(line.strip())
        if header:
            blocks.append((header.group(1), header.group(2), []))
        elif blocks and line.strip():
            blocks[-1][2].append(line.strip())
    return [(label, title, " ".join(body)) for label, title, body in blocks]


def told_to_admit_ignorance(instructions: str) -> bool:
    """Whether the instructions tell the model to say so when the context lacks the answer.

    A prompt with no instructions at all is treated as grounded; a prompt that gives
    instructions but leaves this one out is not.
    """
    return not instructions.strip() or bool(_ADMIT_RE.search(instructions))


def instructions_in(user_message: str) -> str:
    """The part of a user message before the context passages start."""
    marker = _CONTEXT_RE.search(user_message)
    return user_message[: marker.start()] if marker else ""


def answer(prompt: str, grounded: bool = True) -> str:
    fallback = DONT_KNOW if grounded else UNGROUNDED_GUESS
    context, question = split_prompt(prompt)
    q_words = content_words(question)
    if not q_words:
        return fallback

    best: tuple[float, float, str, str] | None = None
    for label, title, body in parse_blocks(context):
        title_overlap = len(q_words & content_words(title)) / len(q_words)
        for sentence in _SENTENCE_SPLIT_RE.split(body):
            overlap = len(q_words & content_words(sentence)) / len(q_words)
            candidate = (overlap, title_overlap, sentence.strip(), label)
            # Strictly greater keeps the earliest block on ties, so rank order matters.
            if best is None or candidate[:2] > best[:2]:
                best = candidate

    if best is None or best[0] < MIN_SCORE:
        return fallback
    return f"{best[2]} [{best[3]}]"
