## Hint 1
Every failing question belongs to tenant `sre` or `partner`. Ask one of them with
`"tenant_id": "sre"` and look at the `sources` in the reply: the `doc_id`s start with
`auth-`, `api-`, `billing-` and so on. Those are documents of the `docs` tenant. The SRE
runbooks are called `sre-...`.

## Hint 2
In Jaeger, the `retrieve` step of your request has the tag `retrieval.tenant_id = docs`,
although you asked for `sre`. So the search always runs against the `docs` knowledge base,
whatever the request says. The search is started from `_prepare` in
`workspace/assist/rag.py`. Look at what it passes as `tenant_id`.

## Hint 3
`_prepare` in `workspace/assist/rag.py` calls `retrieve(..., tenant_id=settings.default_tenant, ...)`.
Release 1.5.0 introduced the `default_tenant` setting and used it in place of the tenant
from the request. Change it to `tenant_id=request.tenant_id or settings.default_tenant`
(or just `request.tenant_id`), then `lab ship`.
