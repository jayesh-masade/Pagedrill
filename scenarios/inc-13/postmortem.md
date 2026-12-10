# Postmortem: context trimming threw away the best passage

**Impact.** Answer accuracy fell from 100% to about 30%. Most questions got "I don't know"
although the right document had been retrieved and ranked first.

**Timeline.**
- Release 1.5.0 rewrote context trimming to "drop whole passages" until the context fits. It
  drops with `pop(0)`. Passages are ordered best first, so the best one goes first.
- The same release cut the context budget from 1800 to 220 tokens. Five passages usually need
  more than that, so trimming now ran on most requests and removed the top one or two passages.
- The test that asserted "lowest-ranked passages are dropped first" was replaced by one that
  only counts how many passages remain.

**Root cause.** Trimming from the wrong end of a ranked list. With the old budget the code path
never ran, so the mistake would have stayed invisible; the budget cut switched it on.

**Fix.** Trimming keeps the highest-ranked passages that fit and always keeps the best one.
The budget is back at 1800 tokens.

**Guard.** The test that pins the order is back: with a budget for two passages, the two
best-ranked ones must be the ones that remain.

**Signals that pointed at it.**
- `rerank` span looked healthy, but the response's `sources` lacked the top document.
- Three or four sources instead of five on most answers.
- Retrieval hit rate fell together with accuracy although similarity scores were normal.

**Lessons.**
- When you cut a ranked list, say in the code which end is the good one, and test it.
- A config change can activate a latent defect. Review them together, not separately.
- Weakening a test in the same change that rewrites the code it covers is a red flag.
