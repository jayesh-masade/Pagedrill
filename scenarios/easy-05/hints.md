## Hint 1
On the "Cache hit rate" panel the `embedding` line is unchanged and the `answer` line fell to
zero. So questions that used to be answered from the cache now go to the model every time,
which is the extra spend. The question is why nothing is found in the answer cache.

## Hint 2
The log has a `cache_error` warning for every answer: `"cache": "answer", "op": "set"`.
Reading from the cache works; writing to it fails, so the cache stays empty. The write
happens in `workspace/assist/rag.py` (`services.cache.set(...)`). Look at its last argument,
then find that setting in `workspace/assist/config.py`.

## Hint 3
`workspace/assist/config.py` has `answer_cache_ttl_s: int = 0`. Redis refuses to store a
value with a lifetime of zero seconds, so every write fails. Release 1.5.0 lowered it from
300. Set it back to `300`, then `lab ship`.
