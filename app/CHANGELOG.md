# Changelog

All notable changes to the Halyard Assist API. Newest first.

## 1.4.2 — 2026-12-03
- Health check now reports `degraded` instead of failing when Redis is unreachable. (#212)
- Access log includes `duration_ms` and the matched route template.
- Conversation history lookups have their own `history` span.

## 1.4.1 — 2026-11-24
- `/ask/stream` sends `X-Accel-Buffering: no` so proxies do not buffer the event stream. (#207)
- Retrieval log line now includes `top_similarity`.

## 1.4.0 — 2026-11-12
- Added `POST /extract` for structured ticket extraction (JSON mode). (#198)
- Extraction fails loudly when the model stops for any reason other than `stop`.

## 1.3.2 — 2026-10-29
- Answer cache keys include a per-tenant corpus version, bumped on every ingest. (#191)
- Redis timeouts lowered to 250 ms; cache errors are logged and treated as a miss.

## 1.3.1 — 2026-10-15
- Model gateway retries honour `Retry-After` and use jittered exponential backoff. (#184)
- Added `assist_llm_attempts_per_call` histogram.
- The gateway client is limited to 20 concurrent connections.

## 1.3.0 — 2026-10-02
- Conversation history: `/ask` accepts `session_id` and replays the last 4 turns. (#176)
- New `messages` table (migration 002).
- Interactive queries run under a 250 ms statement timeout.

## 1.2.0 — 2026-09-10
- Rerank stage blends vector similarity with keyword overlap. (#161)
- Context passages are trimmed to a token budget before prompting.

## 1.1.0 — 2026-08-21
- Multi-tenant knowledge bases: every document and query carries a `tenant_id`. (#149)
- OpenTelemetry tracing with a span per pipeline stage.

## 1.0.0 — 2026-08-04
- Initial release: `/ingest`, `/ask`, `/ask/stream`, `/health`.
