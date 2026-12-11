## Hint 1
Look at the `usage` of any answer, or the `llm.chat` tags in Jaeger. Every answer has exactly
the same number of completion tokens, and that number equals `llm.max_tokens`. The finish
reason is `length`, not `stop`.

## Hint 2
The service asks the model for at most 8 tokens per answer, so the model is cut off after
about eight words. The limit is a setting. Search for it:
`grep -rn "max_tokens" workspace/assist/`.

## Hint 3
`workspace/assist/config.py` has `ask_max_tokens: int = 8`. Release 1.5.0 lowered it from
256 to save tokens. Set it back to `256`, then `lab ship`.
