"""Tests for request building in HTTPClient, without sending anything."""

import asyncio
from typing import Any

import pytest

from twitchio.http import HTTPClient, Route


@pytest.fixture
def captured(monkeypatch: pytest.MonkeyPatch) -> list[Route]:
    routes: list[Route] = []

    async def request_json(self: HTTPClient, route: Route) -> Any:
        routes.append(route)
        return {"data": [], "pagination": {}}

    monkeypatch.setattr(HTTPClient, "request_json", request_json)
    return routes


def test_patch_custom_reward_prompt_sends_only_known_fields(captured: list[Route]) -> None:
    http = HTTPClient(client_id="x")
    asyncio.run(http.patch_custom_reward(broadcaster_id="1", reward_id="2", token_for="1", prompt="Say hi"))

    assert captured[0].json == {"prompt": "Say hi"}


def test_get_custom_reward_redemptions_page_size(captured: list[Route]) -> None:
    http = HTTPClient(client_id="x")

    async def main() -> None:
        iterator = http.get_custom_reward_redemptions(
            broadcaster_id="1", token_for="1", reward_id="2", parent_reward=None, status="UNFULFILLED", first=50
        )
        await iterator

    asyncio.run(main())
    assert captured[0].params["first"] == 50
    assert "First" not in captured[0].params
