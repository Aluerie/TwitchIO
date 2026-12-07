"""Tests for commands.Command invocation and argument conversion."""

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from twitchio.ext import commands
from twitchio.ext.commands.view import StringView


class FakeBot:
    async def global_guard(self, ctx: Any) -> bool:
        return True

    async def before_invoke(self, ctx: Any) -> None: ...


class FakeCtx:
    def __init__(self, command: Any, raw: str) -> None:
        self.command = command
        self._view = StringView(raw)
        self.bot = FakeBot()
        self._component = None
        self._passed_guards = False
        self.broadcaster = SimpleNamespace(id="1")
        self.chatter = SimpleNamespace(id="2")


def parse(command: Any, raw: str) -> tuple[list[Any], dict[str, Any]]:
    return asyncio.run(command._parse_arguments(FakeCtx(command, raw)))


@pytest.mark.parametrize("guards_after_parsing", [False, True])
def test_cooldown_takes_one_token_per_call(guards_after_parsing: bool) -> None:
    calls: list[int] = []

    @commands.cooldown(rate=2, per=60)
    @commands.command(guards_after_parsing=guards_after_parsing)
    async def cmd(ctx: Any) -> None:
        calls.append(1)

    async def main() -> None:
        await cmd._invoke(FakeCtx(cmd, ""))
        await cmd._invoke(FakeCtx(cmd, ""))
        with pytest.raises(commands.CommandOnCooldown):
            await cmd._invoke(FakeCtx(cmd, ""))

    asyncio.run(main())
    assert len(calls) == 2
