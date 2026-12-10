## 1.5.0 — 2026-12-09
- Conversation history is stored per tenant (`messages.tenant_id`, migration 003), in preparation for per-tenant retention. (#224)
- Archived conversations from the previous support tool are being imported into `messages`.
