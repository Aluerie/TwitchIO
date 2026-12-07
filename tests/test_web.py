"""Tests for the web adapters, run on a local port."""

import asyncio
import logging
import socket
from typing import Any

import aiohttp
import pytest


pytest.importorskip("starlette")
pytest.importorskip("uvicorn")

from twitchio.web import StarletteAdapter  # noqa: E402


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("localhost", 0))
        return sock.getsockname()[1]


async def started(adapter: Any, port: int) -> None:
    await adapter.run()
    for _ in range(50):
        try:
            with socket.create_connection(("localhost", port), timeout=0.1):
                return
        except OSError:
            await asyncio.sleep(0.05)
    raise RuntimeError("adapter did not start")


def test_starlette_logs_route_errors(caplog: pytest.LogCaptureFixture) -> None:
    async def boom(request: Any) -> Any:
        raise RuntimeError("route exploded")

    async def main() -> int:
        port = free_port()
        adapter = StarletteAdapter(port=port)
        adapter.add_route("/boom", boom)
        await started(adapter, port)
        try:
            async with aiohttp.ClientSession() as session, session.get(f"http://localhost:{port}/boom") as resp:
                return resp.status
        finally:
            await adapter.close(with_client=False)

    with caplog.at_level(logging.ERROR, logger="twitchio.web.starlette_adapter"):
        status = asyncio.run(main())

    assert status == 500
    errors = [r for r in caplog.records if r.levelno == logging.ERROR and r.exc_info]
    assert errors and "route exploded" in str(errors[0].exc_info[1])  # type: ignore
