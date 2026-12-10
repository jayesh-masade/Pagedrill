"""Tier 2: the stream opts out of proxy buffering the way nginx documents it."""
from lab import checks


def test_stream_response_tells_proxies_not_to_buffer():
    timing = checks.stream_answer(checks.APP_URL, "What is the API rate limit per workspace?")
    assert timing.status == 200
    assert timing.headers.get("x-accel-buffering") == "no", "X-Accel-Buffering: no is not set on /ask/stream"
    assert timing.headers.get("content-type", "").startswith("text/event-stream")
