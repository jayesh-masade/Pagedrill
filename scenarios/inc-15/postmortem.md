# Postmortem: the extraction prompt and the response model drifted apart

**Impact.** Every extracted ticket had product area "other" and no requested actions, so
routing sent everything to the general queue. No request failed.

**Timeline.**
- Release 1.5.0 shortened the extraction prompt to save tokens. Two key names changed in the
  process: `product_area` became `area` and `requested_actions` became `actions`.
- The response model still expected the old names. The model returned exactly what the prompt
  asked for; the service ignored the two keys it did not recognise.
- The same release added `_with_defaults`, which gives missing fields a neutral value so that
  "one missing key does not fail the whole ticket". It turned two missing fields on every
  ticket into `"other"` and `[]`.

**Root cause.** The same list of fields lived in two places, a prompt string and a Pydantic
model, with nothing tying them together. The defaults then removed the only signal: before,
a missing field was a validation error and a 502.

**Fix.** The prompt names exactly the fields of the response model, and every field is
required again, so a missing one fails the request.

**Guard.** A test compares the keys listed in the prompt with the fields of the model, and
another asserts that no field has a default.

**Signals that pointed at it.**
- The same two fields wrong on every ticket, the others right.
- Calling the model directly showed the data under different key names.
- Extraction accuracy on the dashboard at 0% with a 0% error rate.

**Lessons.**
- If a prompt and a schema describe the same thing, generate one from the other or test them
  against each other.
- A default on a required field converts "the contract is broken" into "the data is empty".
- Token savings in a prompt are a behaviour change. Run the eval before shipping them.
