"""An optional, offline transport for testing a constrained model response."""
import asyncio
import httpx
from .wire import PREFACES


async def expression(transport: httpx.MockTransport | None = None):
    if transport is None:
        return PREFACES[0], "static"
    # No live host, key, user text, or decision information in this build.
    if not isinstance(transport, httpx.MockTransport):
        raise ValueError("only isolated transport supported")
    try:
        async with httpx.AsyncClient(transport=transport, trust_env=False) as client:
            response = await asyncio.wait_for(client.post(
                "https://expression.invalid/choose", json={"template_ids": [0, 1, 2]}), 0.4)
        if response.status_code == 200 and response.content in (b'{"pick":0}', b'{"pick":1}', b'{"pick":2}'):
            return PREFACES[response.json()["pick"]], "substitute"
    except (httpx.HTTPError, TimeoutError):
        pass
    return PREFACES[0], "fallback"
