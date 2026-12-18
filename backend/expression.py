"""Bounded, offline wording adapter. A reply never carries a decision."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from time import monotonic

import httpx

from .wire import PREFACES

_FALLBACK = (PREFACES[0], "fallback")
_PICKS = {b'{"pick":0}': 0, b'{"pick":1}': 1, b'{"pick":2}': 2}
_WIDTH = len(next(iter(_PICKS)))
_BUDGET = 0.4
# Isolate synchronous SDK stalls from safety requests. No waiting queue.
_WORKERS = ThreadPoolExecutor(max_workers=2, thread_name_prefix="wording")
_SLOTS = BoundedSemaphore(2)


async def _read(transport):
    async with httpx.AsyncClient(transport=transport, trust_env=False, follow_redirects=False) as client:
        async with client.stream("POST", "https://expression.invalid/choose",
                                 json={"template_ids":[0, 1, 2]}) as response:
            if (response.status_code != 200 or response.headers.get("content-encoding") or
                    response.headers.get("content-length", str(_WIDTH)) != str(_WIDTH)):
                return _FALLBACK
            body = bytearray()
            async for chunk in response.aiter_bytes():
                if len(body) + len(chunk) > _WIDTH:
                    return _FALLBACK
                body.extend(chunk)
            pick = _PICKS.get(bytes(body))
            return _FALLBACK if pick is None else (PREFACES[pick], "substitute")


def _run(transport):
    async def budgeted():
        return await asyncio.wait_for(_read(transport), _BUDGET)
    try:
        return asyncio.run(budgeted())
    except Exception:
        # The adapter is optional. Do not echo an SDK error or a provider body.
        return _FALLBACK


async def expression(transport: httpx.MockTransport | None = None):
    if transport is None:
        return PREFACES[0], "static"
    if not isinstance(transport, httpx.MockTransport):
        raise ValueError("only isolated transport supported")
    end = monotonic() + _BUDGET
    if not _SLOTS.acquire(blocking=False):
        return _FALLBACK
    try:
        future = _WORKERS.submit(_run, transport)
    except RuntimeError:
        _SLOTS.release()
        return _FALLBACK
    # A timed-out worker keeps its own slot until it actually stops.
    future.add_done_callback(lambda _: _SLOTS.release())
    try:
        result = await asyncio.wait_for(asyncio.wrap_future(future), max(0, end-monotonic()))
        return result if monotonic() < end else _FALLBACK
    except TimeoutError:
        return _FALLBACK
