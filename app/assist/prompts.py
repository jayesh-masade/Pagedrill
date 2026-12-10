"""Prompt templates."""
from assist.retrieval import Chunk
from assist.text import estimate_tokens

ASK_SYSTEM_PROMPT = (
    "You are Halyard Assist, the support assistant for the Halyard data pipeline platform. "
    "Answer the question using only the numbered context passages. "
    "If the context does not contain the answer, say you don't know. "
    "Cite the passage you used, for example [1]."
)

EXTRACT_SYSTEM_PROMPT = (
    "You extract structured data from customer support tickets. "
    "Respond with a single JSON object and nothing else, using exactly these keys: "
    "ticket_id, customer_email, workspace, plan, summary, product_area, error_codes, "
    "requested_actions, severity. Use null when a value is not present in the ticket."
)


def fit_to_budget(chunks: list[Chunk], token_budget: int) -> list[Chunk]:
    """Keep the highest-ranked chunks that fit in the context token budget."""
    kept: list[Chunk] = []
    used = 0
    for chunk in chunks:
        cost = estimate_tokens(chunk.title) + estimate_tokens(chunk.content) + 8
        if kept and used + cost > token_budget:
            break
        kept.append(chunk)
        used += cost
    return kept


def build_ask_messages(question: str, chunks: list[Chunk], history: list[dict]) -> list[dict]:
    passages = "\n\n".join(
        f"[{n}] {chunk.title} ({chunk.doc_id})\n{chunk.content}" for n, chunk in enumerate(chunks, start=1)
    )
    user = f"Context:\n{passages}\n\nQuestion: {question}"
    return [{"role": "system", "content": ASK_SYSTEM_PROMPT}, *history, {"role": "user", "content": user}]


def build_extract_messages(ticket: str) -> list[dict]:
    user = f'Ticket:\n"""\n{ticket.strip()}\n"""'
    return [{"role": "system", "content": EXTRACT_SYSTEM_PROMPT}, {"role": "user", "content": user}]
