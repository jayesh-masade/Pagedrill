## Hint 1
Find a failing request in the service log (`llm_failed`) and read the error text the model
gateway returned. Then compare `llm.usage.prompt_tokens` and the `history.messages` attribute
between a trace from a new conversation and one from `agent-desk-01`.

## Hint 2
The gateway rejects the request because the prompt is larger than the model's context window
(4096 tokens for `chat-small-1`). The prompt is the system message, the conversation history,
the retrieved passages and the question. Only one of those grows with the age of a
conversation. See how much of it `_load_history` in `assist/rag.py` loads.

## Hint 3
`_load_history` now returns every message of the conversation, and nothing limits what goes
into the prompt. Bring back a limit on the number of turns. A count alone still breaks when
individual messages are long, so also cap the history by tokens: keep the most recent
messages that fit a budget. Switching to a model with a larger window only postpones it.
