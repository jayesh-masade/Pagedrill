## Hint 1
The failing questions in `make eval` all come back as `HTTP 422`, not 500. A 4xx status
means the service refused the request as invalid, on purpose. That is why the 5xx error
panel is flat. Compare a failing question with a passing one: look at how long they are.

## Hint 2
The 422 body says `String should have at most 50 characters`, for the field `question`.
Any question longer than 50 characters is refused before any work is done. Ordinary
questions are often longer than that. Find the rule: `grep -rn "max_length" workspace/assist/`.

## Hint 3
Release 1.5.0 lowered the limit from 2000 to 50 in two places: `AskRequest.question` in
`workspace/assist/rag.py` (`Field(min_length=1, max_length=50)`) and the `question`
parameter of the streaming route in `workspace/assist/routes/ask.py`
(`Query(min_length=1, max_length=50)`). Set both back to `max_length=2000`, then `lab ship`.
