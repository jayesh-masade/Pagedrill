"""Client for the OpenAI-compatible model gateway (chat completions and embeddings)."""
import asyncio
import json
import logging
import random
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx

from assist.config import Settings
from assist.metrics import LLM_ATTEMPTS, LLM_ATTEMPTS_PER_CALL, LLM_TOKENS
from assist.telemetry import tracer

log = logging.getLogger("assist.llm")


class LLMError(Exception):
    """The model gateway could not serve the request."""

    status_code = 502


class LLMRateLimited(LLMError):
    status_code = 503

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class LLMTimeout(LLMError):
    status_code = 504


class LLMRejected(LLMError):
    """The gateway rejected the request as invalid; retrying will not help."""


@dataclass
class ChatResult:
    content: str
    finish_reason: str
    prompt_tokens: int
    completion_tokens: int
    attempts: int


def _parse_retry_after(response: httpx.Response) -> float | None:
    try:
        return max(0.0, float(response.headers["retry-after"]))
    except (KeyError, ValueError):
        return None


class LLMClient:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None):
        self._settings = settings
        self._http = http or httpx.AsyncClient(
            base_url=settings.llm_base_url,
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            timeout=settings.llm_timeout_s,
            limits=httpx.Limits(max_connections=settings.llm_max_connections),
        )
        self._sleep = asyncio.sleep
        self._random = random.Random()

    async def close(self) -> None:
        await self._http.aclose()

    def _retry_delay(self, attempt: int, retry_after: float | None) -> float:
        """Seconds to wait before the next attempt (attempt is the 1-based one that just failed)."""
        settings = self._settings
        if retry_after is not None:
            # The server told us when capacity returns; add jitter so clients do not return in lockstep.
            return min(retry_after, settings.llm_retry_after_cap_s) + self._random.uniform(
                0, settings.llm_backoff_base_s
            )
        ceiling = min(settings.llm_backoff_cap_s, settings.llm_backoff_base_s * 2 ** (attempt - 1))
        return self._random.uniform(ceiling / 2, ceiling)

    def _classify(self, response: httpx.Response) -> tuple[str, LLMError | None]:
        """Map a response to (outcome label, error). A None error means success."""
        if response.status_code < 400:
            return "ok", None
        if response.status_code == 429:
            return "rate_limited", LLMRateLimited("model gateway rate limit", _parse_retry_after(response))
        if response.status_code >= 500:
            return "error", LLMError(f"model gateway returned {response.status_code}")
        try:
            message = response.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            message = response.text[:200]
        return "rejected", LLMRejected(f"model gateway rejected request ({response.status_code}): {message}")

    async def _post(self, kind: str, path: str, payload: dict) -> tuple[dict, int]:
        """POST with retries. Returns (response json, attempts used)."""
        max_attempts = self._settings.llm_max_attempts
        error: LLMError = LLMError("no attempt made")
        for attempt in range(1, max_attempts + 1):
            with tracer.start_as_current_span("llm.attempt") as span:
                span.set_attribute("llm.retry.attempt", attempt)
                try:
                    response = await self._http.post(path, json=payload)
                except httpx.TimeoutException:
                    outcome, error = "timeout", LLMTimeout("model gateway timed out")
                except httpx.TransportError as exc:
                    outcome, error = "error", LLMError(f"model gateway unreachable: {exc!r}")
                else:
                    span.set_attribute("http.status_code", response.status_code)
                    outcome, failure = self._classify(response)
                    if failure is None:
                        LLM_ATTEMPTS.labels(kind, outcome).inc()
                        LLM_ATTEMPTS_PER_CALL.labels(kind).observe(attempt)
                        return response.json(), attempt
                    error = failure
                LLM_ATTEMPTS.labels(kind, outcome).inc()
                span.set_attribute("llm.retry.outcome", outcome)

                if isinstance(error, LLMRejected) or attempt == max_attempts:
                    break
                delay = self._retry_delay(attempt, getattr(error, "retry_after", None))
                span.set_attribute("llm.retry.delay_s", round(delay, 3))
            log.warning(
                "llm_retry",
                extra={"kind": kind, "attempt": attempt, "outcome": outcome, "delay_s": round(delay, 3)},
            )
            await self._sleep(delay)

        LLM_ATTEMPTS_PER_CALL.labels(kind).observe(attempt)
        log.error("llm_failed", extra={"kind": kind, "attempts": attempt, "error": str(error)})
        raise error

    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        model = model or self._settings.embedding_model
        body, _ = await self._post("embeddings", "/embeddings", {"model": model, "input": texts})
        return [item["embedding"] for item in sorted(body["data"], key=lambda item: item["index"])]

    def _chat_payload(self, messages: list[dict], max_tokens: int, response_format: dict | None) -> dict:
        payload = {
            "model": self._settings.chat_model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0,
        }
        if response_format:
            payload["response_format"] = response_format
        return payload

    async def chat(
        self, messages: list[dict], *, max_tokens: int, response_format: dict | None = None
    ) -> ChatResult:
        with tracer.start_as_current_span("llm.chat") as span:
            span.set_attribute("llm.model", self._settings.chat_model)
            span.set_attribute("llm.max_tokens", max_tokens)
            payload = self._chat_payload(messages, max_tokens, response_format)
            body, attempts = await self._post("chat", "/chat/completions", payload)
            choice = body["choices"][0]
            result = ChatResult(
                content=choice["message"]["content"],
                finish_reason=choice["finish_reason"],
                prompt_tokens=body["usage"]["prompt_tokens"],
                completion_tokens=body["usage"]["completion_tokens"],
                attempts=attempts,
            )
            self._record_chat(span, result)
            return result

    async def chat_stream(self, messages: list[dict], *, max_tokens: int) -> AsyncIterator[str | ChatResult]:
        """Yield text deltas as they arrive, then a final ChatResult.

        Only failures before the first byte of the response are retried.
        """
        payload = {**self._chat_payload(messages, max_tokens, None), "stream": True}
        max_attempts = self._settings.llm_max_attempts
        with tracer.start_as_current_span("llm.chat") as span:
            span.set_attribute("llm.model", self._settings.chat_model)
            span.set_attribute("llm.max_tokens", max_tokens)
            span.set_attribute("llm.stream", True)
            for attempt in range(1, max_attempts + 1):
                try:
                    async with self._http.stream("POST", "/chat/completions", json=payload) as response:
                        outcome, error = self._classify(response)
                        LLM_ATTEMPTS.labels("chat", outcome).inc()
                        if error is None:
                            LLM_ATTEMPTS_PER_CALL.labels("chat").observe(attempt)
                            parts: list[str] = []
                            finish_reason, usage = "stop", {}
                            async for line in response.aiter_lines():
                                if not line.startswith("data: ") or line == "data: [DONE]":
                                    continue
                                chunk = json.loads(line[len("data: "):])
                                choice = chunk["choices"][0]
                                usage = chunk.get("usage") or usage
                                finish_reason = choice.get("finish_reason") or finish_reason
                                delta = choice["delta"].get("content")
                                if delta:
                                    parts.append(delta)
                                    yield delta
                            result = ChatResult(
                                content="".join(parts),
                                finish_reason=finish_reason,
                                prompt_tokens=usage.get("prompt_tokens", 0),
                                completion_tokens=usage.get("completion_tokens", 0),
                                attempts=attempt,
                            )
                            self._record_chat(span, result)
                            yield result
                            return
                        await response.aread()
                except httpx.TimeoutException:
                    LLM_ATTEMPTS.labels("chat", "timeout").inc()
                    error = LLMTimeout("model gateway timed out")
                except httpx.TransportError as exc:
                    LLM_ATTEMPTS.labels("chat", "error").inc()
                    error = LLMError(f"model gateway unreachable: {exc!r}")

                if isinstance(error, LLMRejected) or attempt == max_attempts:
                    break
                await self._sleep(self._retry_delay(attempt, getattr(error, "retry_after", None)))

            LLM_ATTEMPTS_PER_CALL.labels("chat").observe(attempt)
            raise error

    def _record_chat(self, span, result: ChatResult) -> None:
        span.set_attribute("llm.usage.prompt_tokens", result.prompt_tokens)
        span.set_attribute("llm.usage.completion_tokens", result.completion_tokens)
        span.set_attribute("llm.finish_reason", result.finish_reason)
        span.set_attribute("llm.attempts", result.attempts)
        LLM_TOKENS.labels("prompt").observe(result.prompt_tokens)
        LLM_TOKENS.labels("completion").observe(result.completion_tokens)
        log.info(
            "llm_chat",
            extra={
                "model": self._settings.chat_model,
                "attempts": result.attempts,
                "finish_reason": result.finish_reason,
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
            },
        )
