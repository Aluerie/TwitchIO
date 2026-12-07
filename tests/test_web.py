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


def signed_headers(secret: str, msg_id: str, body: bytes, *, valid: bool = True) -> dict[str, str]:
    import datetime
    import hashlib
    import hmac

    timestamp = datetime.datetime.now(tz=datetime.UTC).isoformat()
    digest = hmac.new(secret.encode(), f"{msg_id}{timestamp}{body.decode()}".encode(), hashlib.sha256).hexdigest()
    return {
        "Twitch-Eventsub-Message-Type": "webhook_callback_verification",
        "Twitch-Eventsub-Message-Id": msg_id,
        "Twitch-Eventsub-Message-Timestamp": timestamp,
        "Twitch-Eventsub-Message-Signature": f"sha256={digest if valid else '0' * 64}",
        "Content-Type": "application/json",
    }


@pytest.mark.parametrize("adapter_name", ["StarletteAdapter", "AiohttpAdapter"])
def test_eventsub_duplicates_are_acknowledged(adapter_name: str) -> None:
    from twitchio import web

    secret = "0123456789abcdef"
    body = b'{"challenge": "pong", "subscription": {}}'

    async def main() -> list[tuple[int, str]]:
        port = free_port()
        adapter = getattr(web, adapter_name)(port=port, eventsub_secret=secret)
        await started(adapter, port)
        url = f"http://localhost:{port}/callback"
        results: list[tuple[int, str]] = []
        try:
            async with aiohttp.ClientSession() as session:
                for msg_id, valid in [("a", False), ("a", True), ("a", True), ("b", True)]:
                    headers = signed_headers(secret, msg_id, body, valid=valid)
                    async with session.post(url, data=body, headers=headers) as resp:
                        results.append((resp.status, await resp.text()))
        finally:
            await adapter.close(with_client=False)
        return results

    statuses = asyncio.run(main())
    # A bad signature is rejected; its retry is processed; a duplicate is acknowledged without a body.
    assert [status for status, _ in statuses] == [400, 200, 204, 200]
    assert statuses[1][1] == "pong" and statuses[3][1] == "pong"


@pytest.mark.parametrize("adapter_name", ["StarletteAdapter", "AiohttpAdapter"])
def test_oauth_callback_handles_failed_validation(adapter_name: str) -> None:
    from types import SimpleNamespace

    from twitchio import HTTPException, web

    dispatched: list[str] = []

    async def user_access_token(*args: Any, **kwargs: Any) -> Any:
        return SimpleNamespace(access_token="token")

    async def validate_token(token: str) -> Any:
        raise HTTPException("invalid", status=401, extra="invalid access token")

    adapter = getattr(web, adapter_name)()
    adapter.client = SimpleNamespace(  # type: ignore
        _http=SimpleNamespace(user_access_token=user_access_token, validate_token=validate_token),
        dispatch=lambda event, **_: dispatched.append(event),
    )
    adapter._pkces["state"] = None

    if adapter_name == "StarletteAdapter":
        from starlette.requests import Request

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/oauth/callback",
            "query_string": b"code=abc&state=state",
            "headers": [(b"host", b"localhost:4343")],
            "scheme": "http",
            "server": ("localhost", 4343),
        }
        request: Any = Request(scope)
    else:
        from aiohttp.test_utils import make_mocked_request

        request = make_mocked_request("GET", "/oauth/callback?code=abc&state=state", headers={"Host": "localhost:4343"})

    payload = asyncio.run(adapter.fetch_token(request))
    assert payload.status == 401
    assert isinstance(payload.exception, HTTPException)
    assert dispatched == []
