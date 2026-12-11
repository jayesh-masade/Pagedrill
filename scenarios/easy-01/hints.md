## Hint 1
Run `lab errors`. Ignore the long list of library files at the top of the traceback and
read the last three or four lines. One of them is a file under `assist/`, with a line number,
and the final line names something that does not exist.

## Hint 2
The error is `AttributeError: 'Settings' object has no attribute 'default_top_k'`, raised in
`assist/rag.py`. Now read the top entry of `workspace/CHANGELOG.md`: what happened to that
setting in release 1.5.0? Compare with `workspace/assist/config.py`.

## Hint 3
The release renamed the setting to `retrieval_top_k` in `assist/config.py`, but
`assist/rag.py` still reads `settings.default_top_k` in two places. Change both to
`settings.retrieval_top_k`, then `lab ship`.
