# Postmortem: a prompt template refactor removed the context and the grounding instruction

**Impact.** Every answer was wrong for the whole incident: accuracy went from 100% to 0%.
Answers were fluent and confident, which is worse than an error.

**Timeline.**
- Release 1.5.0 moved the prompt into named templates. The passage template kept the header
  (`[1] Title (doc-id)`) and lost the passage text.
- The same release shortened the system prompt. The sentences "answer using only the context"
  and "if the context does not contain the answer, say you don't know" were dropped.
- The model now received a list of titles and no instruction to stay within them, so it
  answered from general knowledge.

**Root cause.** Two prompt regressions in one change. Either alone would have been visible
sooner: without the passage text but with the instruction, the model says "I don't know";
with the text but without the instruction, answerable questions are fine and only
unanswerable ones get invented answers. The prompt test was weakened in the same change, so
nothing failed.

**Fix.** The passage text is back in the prompt and the grounding instruction is back in the
system prompt.

**Guard.** The prompt test asserts that the rendered prompt contains the passage text and that
the system prompt carries the grounding instruction. Prompts are code: they need tests that
pin what matters, and an eval run in CI.

**Signals that pointed at it.**
- Retrieval hit rate 100% with accuracy 0%: the fault is after retrieval.
- `llm.usage.prompt_tokens` fell from about 300 to about 100.
- The same answer for unrelated questions.

**Lessons.**
- A prompt change is a behaviour change. Review the rendered prompt, not the template diff.
- Keep the grounding instruction under test. Losing it turns "I don't know" into a guess.
- Watch prompt tokens per request; a sudden drop is as suspicious as a sudden rise.
