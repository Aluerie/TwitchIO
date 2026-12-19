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


# Commands extension review


def test_positional_only_parameters_are_parsed() -> None:
    @commands.command()
    async def cmd(ctx: Any, a: int, /, b: str) -> None: ...

    assert parse(cmd, "1 two") == ([1, "two"], {})
    assert cmd.signature == " <a> <b>"


class Shout(commands.Converter[str]):
    async def convert(self, ctx: Any, arg: str) -> str:
        raise ValueError("no")


@pytest.mark.parametrize(
    ("annotation", "raw", "name"),
    [(int, "x", "int"), (Shout, "x", "Shout"), (int | float, "x", "int, float")],
)
def test_conversion_errors_name_the_type(annotation: Any, raw: str, name: str) -> None:
    async def cmd(ctx: Any, value: Any) -> None: ...

    cmd.__annotations__["value"] = annotation
    command = commands.Command(cmd, name="cmd")
    with pytest.raises(commands.BadArgument, match=name) as info:
        parse(command, raw)
    assert "<class" not in str(info.value)
    assert info.value.name == "value"


def test_parsing_errors_keep_their_type() -> None:
    @commands.command()
    async def cmd(ctx: Any, value: str) -> None: ...

    with pytest.raises(commands.ExpectedClosingQuoteError):
        asyncio.run(cmd._invoke(FakeCtx(cmd, '"unclosed')))


def test_group_dispatches_non_command_errors() -> None:
    def broken_key(ctx: Any) -> Any:
        raise RuntimeError("bad key")

    @commands.cooldown(rate=1, per=10, key=broken_key)
    @commands.group()
    async def grp(ctx: Any) -> None: ...

    @grp.command()
    async def sub(ctx: Any) -> None: ...

    ctx = DispatchingCtx(grp, "sub")
    ctx._invoked_with = "grp"
    asyncio.run(grp.invoke(ctx))
    assert ctx._failed is True
    assert ctx.dispatched == ["command_error"]


class SignatureFlags(commands.FlagConverter, prefix="--", delimiter=" "):
    text: str = commands.flag(positional=True, default="")
    to: str = "en"
    name: str
    recreate: bool = False


def test_signature_shows_flags() -> None:
    @commands.command()
    async def cmd(ctx: Any, first: int, *, flags: SignatureFlags) -> None: ...

    assert cmd.signature == " <first> [text] [--to <to>] --name <name> [--recreate]"


def test_awaitable_cooldown_key() -> None:
    class AsyncKey:
        async def __call__(self, ctx: Any) -> str:
            return "same"

    bucket = commands.Bucket.from_cooldown(base=commands.Cooldown, key=AsyncKey(), rate=1, per=60)

    async def main() -> None:
        assert await bucket.update(None) is None
        assert await bucket.update(None) is not None  # The second call with the same key is limited

    asyncio.run(main())


def test_user_converter_fetches_a_mention_once() -> None:
    calls: list[dict[str, Any]] = []
    user = SimpleNamespace(id="1", name="alice")

    async def fetch_users(**kwargs: Any) -> list[Any]:
        calls.append(kwargs)
        return [user]

    ctx = SimpleNamespace(bot=SimpleNamespace(fetch_users=fetch_users))
    assert asyncio.run(commands.UserConverter().convert(ctx, "@Alice")) is user  # type: ignore
    assert calls == [{"logins": ["alice"]}]


# Components


class BaseComponent(commands.Component, extras={"a": 1}):
    @commands.Component.listener()
    async def event_message(self, payload: Any) -> None: ...

    @commands.Component.guard()
    def check(self, ctx: Any) -> bool:
        return True


class ChildComponent(BaseComponent):
    @commands.Component.listener()
    async def event_message(self, payload: Any) -> None: ...

    @commands.Component.guard()
    def check(self, ctx: Any) -> bool:
        return False


def test_overridden_listener_and_guard_replace_the_base_ones() -> None:
    child = ChildComponent()
    (listener,) = child.__all_listeners__["event_message"]
    assert listener.func is ChildComponent.event_message  # type: ignore
    assert child.__all_guards__ == [ChildComponent.check]
    assert len(BaseComponent().__all_listeners__["event_message"]) == 1


def test_component_extras_and_guards_are_properties() -> None:
    component = BaseComponent()
    assert component.extras == {"a": 1}
    assert component.guards == [BaseComponent.check]


def test_component_special_names_still_protected() -> None:
    class Bad(commands.Component):
        def extras(self) -> Any: ...

    with pytest.raises(TypeError):
        Bad()


# Context


def make_message(text: str) -> Any:
    from twitchio.models.eventsub_ import ChatMessage

    message = ChatMessage.__new__(ChatMessage)
    message.text = text
    message.reply = None
    return message


def make_context(text: str, prefix: Any, command: Any = None) -> commands.Context[Any]:
    bot = SimpleNamespace(_get_prefix=prefix, _commands={} if command is None else {command.name: command})
    return commands.Context(make_message(text), bot=bot)  # type: ignore


@pytest.mark.parametrize("prefixes", [("!", "!!"), ("!!", "!")])
def test_longest_prefix_wins(prefixes: tuple[str, ...]) -> None:
    ctx = make_context("!!cmd", prefixes)
    asyncio.run(ctx.prepare())
    assert ctx.prefix == "!!"


def test_fetch_command_keeps_the_view() -> None:
    @commands.command()
    async def cmd(ctx: Any, value: str) -> None: ...

    ctx = make_context("!cmd hello", "!", cmd)

    async def main() -> None:
        await ctx.prepare()
        assert await ctx.fetch_command() is cmd
        assert (await cmd._parse_arguments(ctx))[0] == ["hello"]

    asyncio.run(main())


def test_fetch_command_before_prepare_keeps_the_view() -> None:
    @commands.command()
    async def cmd(ctx: Any, value: str) -> None: ...

    ctx = make_context("!cmd hello", "!", cmd)

    async def main() -> None:
        view = ctx._view
        assert await ctx.fetch_command() is cmd
        assert ctx._view is view

    asyncio.run(main())


def test_optional_argument_falls_back_to_none() -> None:
    @commands.command()
    async def cmd(ctx: Any, count: int | None, *, text: str) -> None: ...

    assert parse(cmd, "3 hello there") == ([3], {"text": "hello there"})
    assert parse(cmd, "hello there") == ([None], {"text": "hello there"})
    assert cmd.signature == " [count] <...text>"


def test_optional_argument_falls_back_to_its_default() -> None:
    @commands.command()
    async def cmd(ctx: Any, count: int | None = 5, word: str = "x") -> None: ...

    assert parse(cmd, "hi") == ([5, "hi"], {})
    assert parse(cmd, "") == ([5, "x"], {})


def test_missing_optional_argument_is_none() -> None:
    @commands.command()
    async def cmd(ctx: Any, count: int | None) -> None: ...

    assert parse(cmd, "") == ([None], {})


def test_optional_last_argument_does_not_drop_text() -> None:
    @commands.command()
    async def cmd(ctx: Any, *, count: int | None = None) -> None: ...

    @commands.command()
    async def cmd2(ctx: Any, count: int | None = None) -> None: ...

    assert parse(cmd, "12") == ([], {"count": 12})
    assert parse(cmd, "") == ([], {"count": None})
    with pytest.raises(commands.BadArgument):
        parse(cmd, "a b")
    with pytest.raises(commands.BadArgument):
        parse(cmd2, "a")


def test_non_optional_union_still_raises() -> None:
    @commands.command()
    async def cmd(ctx: Any, count: int | float) -> None: ...

    with pytest.raises(commands.BadArgument):
        parse(cmd, "abc")


def test_optional_converter_keeps_its_error() -> None:
    class NotFound(Exception): ...

    class Player(commands.Converter[str]):
        async def convert(self, ctx: Any, arg: str) -> str:
            raise NotFound("Pudge is not in this match.")

    @commands.command()
    async def cmd(ctx: Any, *, player: Player | None = None) -> None: ...

    with pytest.raises(commands.BadArgument) as info:
        parse(cmd, "puge")
    assert not isinstance(info.value, commands.BadUnionArgument)
    assert isinstance(info.value.__cause__, NotFound)
    assert parse(cmd, "") == ([], {"player": None})


def test_union_error_keeps_every_converter_error() -> None:
    class Fails(commands.Converter[str]):
        async def convert(self, ctx: Any, arg: str) -> str:
            raise ValueError

    @commands.command()
    async def cmd(ctx: Any, value: Fails | int) -> None: ...

    with pytest.raises(commands.BadUnionArgument) as info:
        parse(cmd, "abc")
    assert info.value.converters == (Fails, int)
    assert [type(error) for error in info.value.errors] == [commands.BadArgument, commands.BadArgument]
    assert isinstance(info.value.errors[0].__cause__, ValueError)
