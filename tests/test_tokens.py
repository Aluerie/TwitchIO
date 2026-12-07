"""Tests for the token validation loop of ManagedHTTPClient."""

import asyncio
from typing import Any

import aiohttp
import pytest

from twitchio.authentication.tokens import ManagedHTTPClient


@pytest.mark.parametrize(
    "error",
    [aiohttp.ServerDisconnectedError(), aiohttp.ClientOSError(), TimeoutError(), KeyError("user")],
)
def test_validate_loop_survives_errors(error: Exception, monkeypatch: pytest.MonkeyPatch) -> None:
    async def main() -> None:
        http = ManagedHTTPClient(client_id="x", client_secret="y")
        calls = 0
        done = asyncio.Event()

        async def revalidate_all() -> None:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise error
            done.set()

        real_sleep = asyncio.sleep

        async def fast_sleep(_: float, *args: Any) -> None:
            await real_sleep(0)

        monkeypatch.setattr(http, "_revalidate_all", revalidate_all)
        monkeypatch.setattr(asyncio, "sleep", fast_sleep)

        task = asyncio.create_task(http._ManagedHTTPClient__validate_loop())  # type: ignore
        try:
            await asyncio.wait_for(done.wait(), timeout=1)
        finally:
            task.cancel()

        assert calls >= 2  # the loop kept running after the error

    asyncio.run(main())
