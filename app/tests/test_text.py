from assist.text import chunk_text, estimate_tokens, keywords, normalize_question


def test_keywords_drop_stopwords_and_case():
    assert keywords("How long is the Free Trial?") == {"long", "free", "trial"}


def test_estimate_tokens_counts_words_and_punctuation():
    assert estimate_tokens("Hello, world!") == 4


def test_normalize_question_collapses_case_and_whitespace():
    assert normalize_question("  How   LONG is it? ") == "how long is it?"


def test_short_text_is_a_single_chunk():
    assert chunk_text("One sentence. Another sentence.", max_words=120) == ["One sentence. Another sentence."]


def test_long_text_is_split_on_sentence_boundaries():
    text = "Alpha beta gamma. Delta epsilon zeta. Eta theta iota."
    assert chunk_text(text, max_words=6) == ["Alpha beta gamma. Delta epsilon zeta.", "Eta theta iota."]


def test_chunks_cover_the_whole_text():
    text = " ".join(f"Sentence number {n} has six words." for n in range(40))
    chunks = chunk_text(text, max_words=25)
    assert " ".join(chunks) == text
    assert all(len(chunk.split()) <= 25 for chunk in chunks)
