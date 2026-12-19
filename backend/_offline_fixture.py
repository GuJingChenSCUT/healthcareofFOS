"""Keep historical logic callable for explicit in-process regression only."""
from fastapi import FastAPI

from .containment import app as retired


class ReferenceApp(FastAPI):
    """All default ASGI scopes, including lifespan, go to the retired host."""

    async def __call__(self, scope, receive, send):
        await retired(scope, receive, send)


def in_process(fixture: ReferenceApp):
    """Tests pass this adapter directly to an in-memory ASGI client."""
    if not isinstance(fixture, ReferenceApp):
        raise TypeError("Historical fixture required")
    return super(ReferenceApp, fixture).__call__
