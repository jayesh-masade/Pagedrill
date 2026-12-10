## Hint 1
Run `make eval`: the ticket extraction score shows which tickets are wrong and which fields.
Send one of the failing tickets from `data/tickets.jsonl` to `POST /extract` yourself and compare
the response with its `expected` value. Which fields are wrong, and what do the failing tickets
have in common?

## Hint 2
Look at the `llm.chat` span, or the `llm_chat` log line, for a failing extraction: check
`finish_reason` and `completion_tokens`. Then ask how a response that the model never finished
can come back from the service as a valid 200.

## Hint 3
`extract_max_tokens` is 96, which is less than a long ticket's JSON needs, so the model stops
mid-document with `finish_reason: "length"`. `assist/extract.py` then "recovers" the JSON by
dropping the unfinished part, and the response model fills the missing fields with defaults
(`severity: "low"`, no actions). Give the model enough room, and treat any finish reason other
than `stop`, and any missing field, as an error instead of patching it up.
