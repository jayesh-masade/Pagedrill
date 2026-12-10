# Postmortem: truncated extractions were repaired into wrong answers

**Impact.** About half of all tickets, and nearly all serious ones, were extracted with
`severity: "low"` and an empty or shortened list of requested actions. Outage tickets sat in the
low-priority queue. `/extract` reported no errors.

**Timeline.**
- Release 1.5.0 cut the extraction output budget from 512 to 96 tokens after a cost review.
- The same release made JSON parsing "tolerant": output that does not parse is cut back to the
  last complete member and closed, and every field of the response model got a default.
- Short tickets fit in 96 tokens and stayed correct. Long tickets, which are the ones with
  several requested actions and a high severity, did not.

**Root cause.** Two changes that hide each other. The token cap makes the model stop
mid-document (`finish_reason: "length"`). The repair step turns that into valid JSON by dropping
the tail, and the defaults fill in the dropped fields. `severity` is the last field in the
document, so it is always the first to go, and its default is `low`.

**Fix.** A budget that fits a full extraction, and no repair: any finish reason other than
`stop` is an error, and every field is required, so a short document fails validation.

**Guard.** The budget has a lower bound, so a too-small value fails at startup. A regression
test feeds the extractor a response cut off by the token limit and expects an error.

**Signals that pointed at it.**
- `llm.chat` span and `llm_chat` log: `finish_reason: "length"`, `completion_tokens: 96`.
- Dashboard: completion tokens per chat completion flat at the cap; extraction accuracy at 50%.
- The wrong tickets were the long ones.

**Lessons.**
- `finish_reason` is part of the response. Check it before parsing.
- Repairing model output converts a visible failure into an invisible one.
- Defaults on a response model mean "missing" and "really low" look the same.
