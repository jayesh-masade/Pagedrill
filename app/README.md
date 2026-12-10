# Halyard Assist API

Support assistant backend for the Halyard data pipeline platform. It answers questions
from tenant knowledge bases (RAG) and extracts structured fields from support tickets.

## Request flow for `/ask`

1. `assist/rag.py` — answer cache lookup (Redis), then the pipeline below
2. `assist/retrieval.py` — embed the question, vector search in pgvector filtered by
   tenant, rerank by blended vector and keyword score
3. `assist/prompts.py` — fit passages to the token budget and build the prompt
4. `assist/llm.py` — chat completion through the model gateway, with retries

## Modules

| Module | Responsibility |
|---|---|
| `config.py` | Settings; override any field with `ASSIST_<NAME>` |
| `db.py` | Postgres pool, pgvector codec, SQL migrations from `migrations/` |
| `cache.py` | Redis caches (best effort) and per-tenant corpus versions |
| `llm.py` | Model gateway client: chat, streaming, embeddings, retry policy |
| `ingest.py` | Chunk, embed and store documents |
| `extract.py` | Ticket extraction in JSON mode, validated with Pydantic |
| `metrics.py`, `telemetry.py`, `logs.py` | Prometheus metrics, OpenTelemetry traces, JSON logs |
| `routes/` | HTTP handlers |

## Operations

- Logs are JSON on stdout, one object per line, with `request_id` and `trace_id`.
- Metrics are served at `/metrics`.
- Schema changes go in a new numbered file in `migrations/`; they run at startup.
- Unit tests: `pytest app/tests` from the repository root.

See `CHANGELOG.md` for release history.
