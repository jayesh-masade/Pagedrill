from assist.prompts import build_ask_messages, fit_to_budget
from assist.retrieval import Chunk, rerank


def chunk(doc_id: str, content: str, similarity: float, title: str = "Title") -> Chunk:
    return Chunk(doc_id=doc_id, title=title, content=content, similarity=similarity)


def test_rerank_keeps_top_k_by_blended_score():
    chunks = [
        chunk("a", "Unrelated text about regions.", 0.80),
        chunk("b", "The free trial lasts 14 days.", 0.78),
        chunk("c", "Something else entirely.", 0.40),
    ]
    ranked = rerank("How long does the free trial last?", chunks, top_k=2, lexical_weight=0.3)
    assert [c.doc_id for c in ranked] == ["b", "a"]
    assert ranked[0].score > ranked[1].score


def test_rerank_with_zero_lexical_weight_preserves_vector_order():
    chunks = [chunk("a", "free trial", 0.5), chunk("b", "nothing", 0.9)]
    ranked = rerank("free trial", chunks, top_k=2, lexical_weight=0.0)
    assert [c.doc_id for c in ranked] == ["b", "a"]


def test_rerank_breaks_ties_by_document_id():
    chunks = [chunk("b", "same", 0.5), chunk("a", "same", 0.5)]
    assert [c.doc_id for c in rerank("question", chunks, top_k=2, lexical_weight=0.3)] == ["a", "b"]


def test_fit_to_budget_drops_lowest_ranked_chunks_first():
    chunks = [chunk(str(n), "word " * 100, 0.9 - n / 10) for n in range(5)]
    kept = fit_to_budget(chunks, token_budget=250)
    assert [c.doc_id for c in kept] == ["0", "1"]


def test_fit_to_budget_always_keeps_the_best_chunk():
    assert len(fit_to_budget([chunk("a", "word " * 500, 0.9)], token_budget=10)) == 1


def test_ask_prompt_numbers_passages_and_ends_with_the_question():
    chunks = [chunk("billing-06", "The trial lasts 14 days.", 0.9, title="Free trial")]
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]
    messages = build_ask_messages("How long is the trial?", chunks, history)
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert "only the numbered context passages" in messages[0]["content"]
    user = messages[-1]["content"]
    assert user.startswith("Context:\n[1] Free trial (billing-06)\nThe trial lasts 14 days.")
    assert user.endswith("Question: How long is the trial?")
