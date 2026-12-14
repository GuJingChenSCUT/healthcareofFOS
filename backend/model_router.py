"""主模型和 DeepSeek 后备模型共用的服务端调用入口。"""

import asyncio
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import httpx


@dataclass(frozen=True)
class Endpoint:
    name: str
    base_url: str
    model: str
    api_key: str = field(repr=False)


@dataclass(frozen=True)
class Reply:
    text: str
    model: str
    provider: str
    fallback_reason: str | None


class ModelError(Exception):
    def __init__(self, provider: str, code: str, status: int | None = None):
        super().__init__(f"{provider}: {code}")
        self.provider = provider
        self.code = code
        self.status = status


def _http_error(provider: str, status: int) -> ModelError:
    codes = {
        401: "authentication",
        402: "insufficient_balance",
        403: "forbidden",
        408: "timeout",
        429: "rate_limit",
    }
    default = "server_error" if status >= 500 else "request_error"
    return ModelError(provider, codes.get(status, default), status)


async def _chat(
    client: httpx.AsyncClient, endpoint: Endpoint, messages: Sequence[Mapping[str, str]],
    max_tokens: int | None, temperature: float | None,
) -> tuple[str, str]:
    payload = {"model": endpoint.model, "messages": list(messages), "stream": False}
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    headers = {}
    if endpoint.api_key:
        headers["Authorization"] = f"Bearer {endpoint.api_key}"
    is_deepseek = httpx.URL(endpoint.base_url).host == "api.deepseek.com"
    if is_deepseek:
        if not endpoint.api_key:
            raise ModelError(endpoint.name, "missing_key")
        payload["thinking"] = {"type": "disabled"}
        if temperature is not None:
            payload["temperature"] = temperature

    deadline = 45 if is_deepseek else 12
    try:
        # 整轮设限，包含上游持续回送空白保活数据的时间。
        async with asyncio.timeout(deadline):
            response = await client.post(
                f"{endpoint.base_url.rstrip('/')}/chat/completions",
                headers=headers, json=payload, timeout=deadline, follow_redirects=False,
            )
    except (TimeoutError, httpx.TimeoutException) as exc:
        raise ModelError(endpoint.name, "timeout") from exc
    except httpx.TransportError as exc:
        raise ModelError(endpoint.name, "connection") from exc

    if not response.is_success:
        raise _http_error(endpoint.name, response.status_code)
    try:
        data = response.json()
        choice = data["choices"][0]
        message = choice["message"]
        if message.get("refusal") or choice.get("finish_reason") == "content_filter":
            raise ModelError(endpoint.name, "refused")
        if choice.get("finish_reason") != "stop":
            raise ModelError(endpoint.name, "incomplete")
        content = message["content"]
        model = data.get("model", endpoint.model)
        if not isinstance(content, str) or not content.strip() or not isinstance(model, str):
            raise ValueError("invalid chat response")
    except (ValueError, IndexError, AttributeError, KeyError, TypeError) as exc:
        raise ModelError(endpoint.name, "invalid_response") from exc
    return content.strip(), model


async def complete(
    client: httpx.AsyncClient, messages: Sequence[Mapping[str, str]], *, max_tokens: int | None = None,
    temperature: float | None = None,
) -> Reply:
    """接收本轮获准发送给两家模型的消息，返回完整的最终答复。"""
    primary_url = os.getenv("PRIMARY_BASE_URL", "").strip()
    primary_model = os.getenv("PRIMARY_MODEL", "").strip()
    primary_key = os.getenv("PRIMARY_API_KEY", "").strip()
    reason = "primary_unconfigured"
    if primary_url or primary_model or primary_key:
        if not primary_url or not primary_model:
            raise ModelError("primary", "configuration")
        try:
            url = httpx.URL(primary_url)
        except httpx.InvalidURL as exc:
            raise ModelError("primary", "configuration") from exc
        if url.scheme not in ("https", "http") or not url.host or url.query or url.fragment:
            raise ModelError("primary", "configuration")
        primary = Endpoint("primary", primary_url, primary_model, primary_key)
        try:
            text, model = await _chat(client, primary, messages, max_tokens, temperature)
        except ModelError as exc:
            if exc.code not in {"connection", "timeout", "rate_limit", "server_error"}:
                raise
            reason = exc.code
        else:
            return Reply(text, model, "primary", None)

    fallback = Endpoint(
        "deepseek", "https://api.deepseek.com",
        os.getenv("DEEPSEEK_MODEL", "").strip() or "deepseek-flash",
        os.getenv("DEEPSEEK_API_KEY", "").strip(),
    )
    text, model = await _chat(client, fallback, messages, max_tokens, temperature)
    return Reply(text, model, "deepseek", reason)
