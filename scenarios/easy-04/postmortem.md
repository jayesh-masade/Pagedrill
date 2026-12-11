# Postmortem: answers were capped at 8 tokens

**Impact.** Almost every answer was cut off after eight words. Accuracy on the golden set
fell from 100% to under 30%. No errors were reported, because a cut-off answer is still a
valid HTTP 200.

**Root cause.** Release 1.5.0 lowered `ask_max_tokens` in `assist/config.py` from 256 to 8
to reduce token spend. A full answer needs 15 to 40 tokens.

**Fix.** Set `ask_max_tokens` back to 256.

**Signals that pointed at it.**
- The API response itself: `finish_reason: "length"` and `completion_tokens: 8` every time.
- Jaeger, `llm.chat` span tags: `llm.max_tokens = 8`, `llm.finish_reason = length`.
- Dashboard: completion tokens per chat completion stepped down; eval accuracy fell. The
  answer cache hit rate fell to zero as a side effect, because the service only caches
  answers the model finished.

**Lessons.**
- `finish_reason` tells you whether the model finished or was stopped. Always look at it.
- A number that is identical on every request is usually a limit, not a coincidence.
