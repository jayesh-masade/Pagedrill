## Hint 1
Run `make eval` and look at which fields are wrong on every ticket. Then see what the model
itself returns for a ticket, without the service in between: send the same messages the service
builds (`build_extract_messages` in `assist/prompts.py`) to
`localhost:8001/v1/chat/completions` with `"response_format": {"type": "json_object"}`.

## Hint 2
The model does return the category and the actions, and the service still reports "other" and
an empty list. Compare the key names in the model's JSON with the field names of `TicketFields`
in `assist/extract.py`. Then ask why a ticket with missing fields is a 200 and not an error.

## Hint 3
The shortened prompt asks for `area` and `actions`; the response model expects `product_area`
and `requested_actions`. The model answers what it was asked, the service ignores the keys it
does not know, and `_with_defaults` fills the "missing" fields with `"other"` and `[]`. Make
the prompt name exactly the model's fields, and remove the defaults so that a missing field
fails the request.
