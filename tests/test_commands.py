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


class First(commands.Component):
    @commands.command(aliases=["p"])
    async def ping(self, ctx: Any) -> None: ...


class Second(commands.Component):
    @commands.command()
    async def pong(self, ctx: Any) -> None: ...

    @commands.command()
    async def ping(self, ctx: Any) -> None: ...


def make_bot() -> commands.Bot:
    return commands.Bot(client_id="x", client_secret="y", bot_id="1", prefix="!")


def test_failed_component_load_keeps_other_components_commands() -> None:
    async def main() -> None:
        bot = make_bot()
        first = First()
        await bot.add_component(first)

        with pytest.raises(commands.ComponentLoadError):
            await bot.add_component(Second())

        ping = bot.get_command("ping")
        assert ping is not None and ping.component is first
        assert bot.get_command("p") is ping
        assert bot.get_command("pong") is None
        assert bot.get_component("Second") is None

    asyncio.run(main())


def test_remove_component_removes_its_commands() -> None:
    async def main() -> None:
        bot = make_bot()
        await bot.add_component(First())
        await bot.remove_component("First")
        assert bot.get_command("ping") is None
        assert bot.get_command("p") is None

    asyncio.run(main())


class DispatchingCtx(FakeCtx):
    def __init__(self, command: Any, raw: str) -> None:
        super().__init__(command, raw)
        self._failed = False
        self.error_dispatched = False
        self.dispatched: list[str] = []
        self.bot.dispatch = lambda event, **_: self.dispatched.append(event)  # type: ignore


@pytest.mark.parametrize("raw", ["boom", "not-an-int"])
def test_failed_command_marks_context_failed(raw: str) -> None:
    @commands.command()
    async def cmd(ctx: Any, value: int | None = None) -> None:
        raise RuntimeError("boom")

    ctx = DispatchingCtx(cmd, "" if raw == "boom" else raw)
    asyncio.run(cmd.invoke(ctx))
    assert ctx._failed is True
    assert ctx.dispatched == ["command_error"]


def test_successful_command_does_not_mark_context_failed() -> None:
    @commands.command()
    async def cmd(ctx: Any) -> None: ...

    ctx = DispatchingCtx(cmd, "")
    asyncio.run(cmd.invoke(ctx))
    assert ctx._failed is False
    assert ctx.dispatched == []


def test_union_stops_at_first_successful_converter() -> None:
    calls: list[str] = []

    class Fails(commands.Converter[str]):
        async def convert(self, ctx: Any, arg: str) -> str:
            calls.append("Fails")
            raise ValueError

    class First(commands.Converter[str]):
        async def convert(self, ctx: Any, arg: str) -> str:
            calls.append("First")
            return "first"

    class Second(commands.Converter[str]):
        async def convert(self, ctx: Any, arg: str) -> str:
            calls.append("Second")
            return "second"

    @commands.command()
    async def cmd(ctx: Any, value: Fails | First | Second) -> None: ...

    args, _ = parse(cmd, "x")
    assert args == ["first"]
    assert calls == ["Fails", "First"]


@pytest.mark.parametrize(("raw", "expected"), [("5", 5), ("five", "five")])
def test_union_of_builtin_types(raw: str, expected: Any) -> None:
    @commands.command()
    async def cmd(ctx: Any, value: int | str) -> None: ...

    assert parse(cmd, raw)[0] == [expected]


@pytest.mark.parametrize(("raw", "expected"), [("a", "a"), ("1", 1), ("2", 2)])
def test_literal_with_mixed_types(raw: str, expected: Any) -> None:
    from typing import Literal

    @commands.command()
    async def cmd(ctx: Any, value: Literal["a", 1, 2]) -> None: ...

    value = parse(cmd, raw)[0][0]
    assert value == expected and type(value) is type(expected)


@pytest.mark.parametrize("raw", ["b", "3"])
def test_literal_rejects_other_values(raw: str) -> None:
    from typing import Literal

    @commands.command()
    async def cmd(ctx: Any, value: Literal["a", 1]) -> None: ...

    with pytest.raises(commands.BadArgument):
        parse(cmd, raw)


def test_literal_tries_every_choice() -> None:
    from typing import Literal

    @commands.command()
    async def cmd(ctx: Any, value: Literal[1, "a"]) -> None: ...

    assert parse(cmd, "1")[0] == [1]
    assert parse(cmd, "a")[0] == ["a"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("it’s fine", ["it’s", "fine"]),
        ("don't stop", ["don't", "stop"]),
        ('"quoted words" next', ["quoted words", "next"]),
        ("«guillemets ok» x", ["guillemets ok", "x"]),
    ],
)
def test_quotes_inside_words(raw: str, expected: list[str]) -> None:
    @commands.command()
    async def cmd(ctx: Any, first: str, second: str) -> None: ...

    assert parse(cmd, raw)[0] == expected


def test_unclosed_quote_still_raises() -> None:
    @commands.command()
    async def cmd(ctx: Any, first: str) -> None: ...

    with pytest.raises(commands.ExpectedClosingQuoteError):
        parse(cmd, '"unclosed')
