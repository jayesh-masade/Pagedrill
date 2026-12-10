## 1.5.0 — 2026-12-09
- Gateway client: removed the 10 s request timeout, which cut off long generations. The load balancer already limits every request to 60 s. (#259)
- Gateway connection limit documented in the README.
