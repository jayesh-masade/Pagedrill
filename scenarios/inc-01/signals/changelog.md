## 1.5.0 — 2026-12-09
- Ingestion settings moved to their own `ASSIST_INGEST_*` block so the nightly refresh can be tuned without touching query serving. (#219)
- Knowledge-base refresh now runs nightly instead of weekly (scheduler change, no API change).
