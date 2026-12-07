"""Tests for the EventSub websocket keepalive check."""

import asyncio
from typing import Any

import pytest

from twitchio.authentication.tokens import ManagedHTTPClient
from twitchio.eventsub import websockets
from twitchio.eventsub.websockets import Websocket


def make_socket(monkeypatch: pytest.MonkeyPatch) -> tuple[Websocket, list[bool]]:
    socket = Websocket(http=ManagedHTTPClient(client_id="x", client_secret="y"))
    reconnects: list[bool] = []

    async def create_connection_task(self: Websocket) -> None:
        reconnects.append(True)

    real_sleep = asyncio.sleep

    async def fast_sleep(_: float, *args: Any) -> None:
        await real_sleep(0)

    # Websocket uses __slots__, so its methods can only be replaced on the class.
    monkeypatch.setattr(Websocket, "_create_connection_task", create_connection_task)
    monkeypatch.setattr(asyncio, "sleep", fast_sleep)
    return socket, reconnects


def test_keepalive_keeps_fresh_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    socket, reconnects = make_socket(monkeypatch)
    socket._last_keepalive = websockets.time.monotonic()

    async def main() -> None:
        task = asyncio.create_task(socket._process_keepalive())
        for _ in range(5):
            await asyncio.sleep(0)
        task.cancel()

    asyncio.run(main())
    assert reconnects == []


def test_keepalive_reconnects_when_stale(monkeypatch: pytest.MonkeyPatch) -> None:
    socket, reconnects = make_socket(monkeypatch)
    socket._last_keepalive = websockets.time.monotonic() - socket.keep_alive_timeout - 6

    asyncio.run(socket._process_keepalive())
    assert reconnects == [True]
