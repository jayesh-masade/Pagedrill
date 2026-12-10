"""Retry behaviour of the model gateway client, against a fake transport."""
import httpx
import pytest

from assist.config import Settings
from assist.llm import LLMClient, LLMError, LLMRateLimited, LLMRejected, LLMTimeout

pytestmark = pytest.mark.anyio

OK_BODY = {
    "choices": [{"message": {"content": "hello"}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 7, "completion_tokens": 1},
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def make_client(responses: list, **overrides) -> tuple[LLMClient, list[float], list[httpx.Request]]:
    """Client whose transport replays `responses` (httpx.Response or an exception to raise)."""
    queue, delays, requests = list(responses), [], []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    settings = Settings(**overrides)
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://gateway/v1")
    client = LLMClient(settings, http)

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)

    client._sleep = fake_sleep
    return client, delays, requests


def rate_limited(retry_after: str | None = None) -> httpx.Response:
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    return httpx.Response(429, json={"error": {"message": "slow down"}}, headers=headers)


async def test_success_needs_one_attempt():
    client, delays, requests = make_client([httpx.Response(200, json=OK_BODY)])
    result = await client.chat([{"role": "user", "content": "hi"}], max_tokens=16)
    assert (result.content, result.finish_reason, result.attempts) == ("hello", "stop", 1)
    assert (result.prompt_tokens, result.completion_tokens) == (7, 1)
    assert delays == [] and len(requests) == 1


async def test_retry_waits_at_least_as_long_as_retry_after():
    client, delays, _ = make_client([rate_limited("3"), httpx.Response(200, json=OK_BODY)])
    result = await client.chat([{"role": "user", "content": "hi"}], max_tokens=16)
    assert result.attempts == 2
    assert len(delays) == 1
    assert 3.0 <= delays[0] <= 3.0 + client._settings.llm_backoff_base_s


async def test_retry_after_is_capped():
    client, delays, _ = make_client([rate_limited("600"), httpx.Response(200, json=OK_BODY)])
    await client.chat([{"role": "user", "content": "hi"}], max_tokens=16)
    assert delays[0] <= client._settings.llm_retry_after_cap_s + client._settings.llm_backoff_base_s


async def test_backoff_grows_and_is_jittered_without_retry_after():
    responses = [httpx.Response(503) for _ in range(3)] + [httpx.Response(200, json=OK_BODY)]
    client, delays, _ = make_client(responses, llm_backoff_base_s=1.0, llm_backoff_cap_s=3.0)
    await client.chat([{"role": "user", "content": "hi"}], max_tokens=16)
    assert len(delays) == 3
    for delay, ceiling in zip(delays, (1.0, 2.0, 3.0)):
        assert ceiling / 2 <= delay <= ceiling
    assert len(set(delays)) == 3  # jitter: no two waits are identical


async def test_attempts_are_bounded_and_the_last_error_is_raised():
    client, delays, requests = make_client([rate_limited("0") for _ in range(10)], llm_max_attempts=4)
    with pytest.raises(LLMRateLimited):
        await client.chat([{"role": "user", "content": "hi"}], max_tokens=16)
    assert len(requests) == 4
    assert len(delays) == 3


async def test_client_errors_are_not_retried():
    bad_request = httpx.Response(400, json={"error": {"message": "context too long"}})
    client, delays, requests = make_client([bad_request, httpx.Response(200, json=OK_BODY)])
    with pytest.raises(LLMRejected, match="context too long"):
        await client.chat([{"role": "user", "content": "hi"}], max_tokens=16)
    assert len(requests) == 1 and delays == []


async def test_timeouts_are_retried_then_raised():
    client, _, requests = make_client([httpx.ReadTimeout("slow") for _ in range(2)], llm_max_attempts=2)
    with pytest.raises(LLMTimeout):
        await client.chat([{"role": "user", "content": "hi"}], max_tokens=16)
    assert len(requests) == 2


async def test_connection_errors_are_retried():
    client, _, requests = make_client([httpx.ConnectError("refused"), httpx.Response(200, json=OK_BODY)])
    result = await client.chat([{"role": "user", "content": "hi"}], max_tokens=16)
    assert result.attempts == 2 and len(requests) == 2


async def test_embeddings_are_returned_in_input_order():
    body = {"data": [{"index": 1, "embedding": [2.0]}, {"index": 0, "embedding": [1.0]}]}
    client, _, requests = make_client([httpx.Response(200, json=body)])
    assert await client.embed(["a", "b"]) == [[1.0], [2.0]]
    assert b'"model":"embed-english-small-v1"' in requests[0].content.replace(b" ", b"")


async def test_stream_yields_deltas_then_a_result():
    sse = (
        'data: {"choices":[{"delta":{"content":"Hel"},"finish_reason":null}]}\n\n'
        'data: {"choices":[{"delta":{"content":"lo"},"finish_reason":null}]}\n\n'
        'data: {"choices":[{"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":5,"completion_tokens":2}}\n\n'
        "data: [DONE]\n\n"
    )
    client, _, _ = make_client([rate_limited("0"), httpx.Response(200, text=sse)])
    items = [item async for item in client.chat_stream([{"role": "user", "content": "hi"}], max_tokens=16)]
    assert items[:2] == ["Hel", "lo"]
    result = items[-1]
    assert (result.content, result.finish_reason, result.attempts) == ("Hello", "stop", 2)
    assert (result.prompt_tokens, result.completion_tokens) == (5, 2)


async def test_stream_raises_after_exhausting_attempts():
    client, _, requests = make_client([httpx.Response(500) for _ in range(3)], llm_max_attempts=3)
    with pytest.raises(LLMError):
        async for _ in client.chat_stream([{"role": "user", "content": "hi"}], max_tokens=16):
            pass
    assert len(requests) == 3
