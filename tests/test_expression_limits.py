import asyncio
from threading import Event

import httpx
import pytest

from backend import expression as adapter
from backend.wire import PREFACES


def test_adapter_failure_cannot_become_an_application_error():
    def broken(request):
        raise ValueError("untrusted adapter error")
    assert asyncio.run(adapter.expression(httpx.MockTransport(broken))) == (PREFACES[0], "fallback")
    with pytest.raises(ValueError):
        asyncio.run(adapter.expression(object()))


@pytest.mark.parametrize("headers", [{"content-length":"66"}, {"content-encoding":"identity"}])
def test_unexpected_response_metadata_rejected(headers):
    def malformed(request):
        return httpx.Response(200, headers=headers, content=b'{"pick":2}')
    assert asyncio.run(adapter.expression(httpx.MockTransport(malformed))) == (PREFACES[0], "fallback")


def test_slow_sync_workers_leave_the_loop_free_and_bound_queue():
    release = Event()
    entered = [Event(), Event()]
    done = [Event(), Event()]
    def slow(i):
        def process(request):
            entered[i].set()
            release.wait(4)
            done[i].set()
            return httpx.Response(200, content=b'{"pick":2}')
        return httpx.MockTransport(process)

    async def check():
        tasks = [asyncio.create_task(adapter.expression(slow(i))) for i in (0, 1)]
        try:
            for flag in entered:
                assert await asyncio.to_thread(flag.wait, 2)
            assert not any(flag.is_set() for flag in done)
            unexpected = []
            def queued(request):
                unexpected.append(1)
                return httpx.Response(200, content=b'{"pick":1}')
            assert await adapter.expression(httpx.MockTransport(queued)) == (PREFACES[0], "fallback")
            assert await asyncio.gather(*tasks) == [(PREFACES[0], "fallback")] * 2
            assert not any(flag.is_set() for flag in done)
            assert not unexpected
        finally:
            release.set()
            for flag in done:
                await asyncio.to_thread(flag.wait, 2)
    asyncio.run(check())


def test_stream_limit_stops_before_reading_remaining_chunks():
    consumed = []
    class LargeStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            for part in [b'x'*11, b'never needed']:
                consumed.append(len(part))
                yield part
    transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=LargeStream()))
    assert asyncio.run(adapter.expression(transport)) == (PREFACES[0], "fallback")
    assert consumed == [11]
