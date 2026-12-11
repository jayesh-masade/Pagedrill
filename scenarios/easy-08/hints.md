## Hint 1
`make eval` shows two of the ten sample tickets failing with HTTP 502, and both are expected
to come out with `"severity": "critical"`. Tickets with any other severity work. So the
failure depends on that one field.

## Hint 2
The `extract_invalid` log line says: `severity: Input should be 'low', 'medium' or 'high'`.
The model answered `critical`, and the service's own schema refused it. The model is right:
`critical` is a real severity. Look at the schema: `grep -n "severity" workspace/assist/extract.py`.

## Hint 3
In `workspace/assist/extract.py`, `TicketFields.severity` is
`Literal["low", "medium", "high"]`. Release 1.5.0 removed `"critical"` from the list. Put it
back: `Literal["low", "medium", "high", "critical"]`, then `lab ship`.
