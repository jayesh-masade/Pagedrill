## 1.5.0 — 2026-12-09
- Cache client: removed the aggressive socket timeout that produced spurious cache misses during last month's Redis failover test. (#237)
- Cache error log lines include the operation name.
