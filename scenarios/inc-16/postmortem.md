# Postmortem: unbounded conversation history overflowed the model's context window

**Impact.** Requests in long-running conversations failed with 502, about one in eight
requests overall. The longer a conversation had been going, the more certain the failure.

**Timeline.**
- Release 1.5.0 changed the history lookup to return the whole conversation instead of the
  last four turns, so follow-ups could refer to anything said earlier.
- Short conversations worked and cost a few more tokens.
- The support desk's conversations had about ninety turns each. Their prompts passed 4096
  tokens and the gateway rejected them with `context_length_exceeded`.

**Root cause.** An input to the prompt with no upper bound. Everything else in the prompt was
budgeted (passages are trimmed to a token budget); history was not.

**Fix.** History is limited to the last four turns again.

**Guard.** History is also trimmed to a token budget, keeping the most recent messages that
fit. A turn limit alone fails when single messages are very long; a token budget cannot.

**Signals that pointed at it.**
- `llm_failed` log lines quoting the gateway: "maximum context length is 4096 tokens".
- `history.messages` in the hundreds and `llm.usage.prompt_tokens` near the limit on the
  conversations that still worked.
- Failures only on old session ids.

**Lessons.**
- Everything that goes into a prompt needs a budget in tokens, not in items.
- A larger context window moves the limit and raises the cost of every request before it.
- Test with the longest conversation you have, not a fresh one.
