# Postmortem: the service asked for a model that does not exist

**Impact.** Every `POST /ask` and `POST /extract` request failed with HTTP 502 from the
moment release 1.5.0 went out, and so did `GET /ask/stream`.

**Root cause.** Release 1.5.0 changed `chat_model` in `assist/config.py` from
`chat-small-1` to `chat-small-2`. The gateway does not serve a model by that name and
answered every chat call with 404 `model_not_found`.

**Fix.** Set `chat_model` back to `chat-small-1`.

**Signals that pointed at it.**
- Response body: `model gateway rejected request (404): The model chat-small-2 does not exist`.
- Jaeger: the `llm.chat` span carries the error, with `llm.model = chat-small-2`; the
  `llm.attempt` span under it has `http.status_code = 404`. `embed` and `retrieve` are fine.
- Log: `llm_failed` with the same message.
- `GET /v1/models` on the gateway lists the models that exist.

**Lessons.**
- Read the error body before anything else.
- 502 means "my dependency failed". The trace shows which dependency call, and with what input.
- A 404 from an API is not retried: asking again cannot help.
