## Hint 1
Run `make eval`. Retrieval finds the right documents (hit rate 100%, five sources per answer),
so the fault is after retrieval. Compare `llm.usage.prompt_tokens` on a current `llm.chat` span
(or the `llm_chat` log line) with a healthy one, which is around 300.

## Hint 2
The prompt is far shorter than five passages of text. Look at what is actually sent to the
model: read `build_ask_messages` in `assist/prompts.py` together with the templates above it,
and compare the output with what the model needs in order to answer from the documents.

## Hint 3
Two things were lost in the template refactor. `PASSAGE_TEMPLATE` renders only the passage
header, so the passage text never reaches the model. And the new system prompt no longer tells
the model to use only the context and to say it does not know otherwise, so it guesses.
Restore both. The prompt test in `tests/test_retrieval.py` was weakened in the same change.
