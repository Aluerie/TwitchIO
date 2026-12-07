"""Tests for commands.FlagConverter parsing and conversion."""

import asyncio
from types import SimpleNamespace
from typing import Any, Literal

import pytest

from twitchio.ext import commands
from twitchio.ext.commands.view import StringView
from twitchio.utils import Colour


class NoPrefix(commands.FlagConverter):
    reason: str = "none"
    force: bool = False


class Colon(commands.FlagConverter, prefix="--", delimiter=":"):
    name: str = "x"
    force: bool = False


class Space(commands.FlagConverter, prefix=("--", "-"), delimiter=" "):
    name: str = commands.flag(aliases=["n"], default="x")
    recreate: bool = commands.flag(aliases=["r"], default=False)
    remove_only: bool = commands.flag(name="remove-only", default=False)
    tags: list[str] = []


class Positional(commands.FlagConverter, prefix="--", delimiter=" "):
    text: str = commands.flag(positional=True, default="")
    to: str = commands.flag(aliases=["t"], default="en")


class Empty(commands.FlagConverter, prefix=("--", "-"), delimiter=" ", case_insensitive=True):
    pass


class FromEmpty(Empty):
    limit: int = 5


@commands.command()
async def _cmd(ctx: Any, *, flags: Space) -> None: ...


class _Ctx:
    command = _cmd


def convert(cls: type[commands.FlagConverter], argument: str) -> Any:
    return asyncio.run(cls.convert(_Ctx(), argument))  # type: ignore


def test_bare_word_without_prefix_is_not_a_switch() -> None:
    assert NoPrefix.parse_flags("reason: I will force") == {"reason": ["I will force"]}


def test_switch_with_delimiter_without_prefix() -> None:
    flags = convert(NoPrefix, "force: reason: why")
    assert (flags.force, flags.reason) == (True, "why")


def test_bare_switch_in_the_middle_with_colon_delimiter() -> None:
    flags = convert(Colon, "--force --name: bob")
    assert (flags.force, flags.name) == (True, "bob")


@pytest.mark.parametrize(
    ("argument", "expected"),
    [("--force: yes", True), ("--force: no", False), ("--force", True), ("--name: a --force", True)],
)
def test_colon_switch_values(argument: str, expected: bool) -> None:
    assert convert(Colon, argument).force is expected


@pytest.mark.parametrize(
    ("argument", "recreate", "name"),
    [
        ("-r", True, "x"),
        ("--recreate --name Some title", True, "Some title"),
        ("--recreate no --name a", False, "a"),
        ("-n a -r", True, "a"),
    ],
)
def test_space_switches(argument: str, recreate: bool, name: str) -> None:
    flags = convert(Space, argument)
    assert (flags.recreate, flags.name) == (recreate, name)


def test_name_containing_prefix() -> None:
    flags = convert(Space, "--remove-only --name a")
    assert (flags.remove_only, flags.name) == (True, "a")
    assert convert(Space, "--remove-only no").remove_only is False


def test_values_are_stripped() -> None:
    assert Space.parse_flags("--name bob   --tags a") == {"name": ["bob"], "tags": ["a"]}


def test_list_flag() -> None:
    assert convert(Space, "--tags a --tags b c").tags == ["a", "b c"]


def test_missing_flag_argument_at_end() -> None:
    with pytest.raises(commands.MissingFlagArgument):
        Positional.parse_flags("hello --to")


def test_positional() -> None:
    flags = convert(Positional, "some text --t fr")
    assert (flags.text, flags.to) == ("some text", "fr")


def test_flags_only_after_whitespace() -> None:
    assert convert(Positional, "well--to do").text == "well--to do"


def test_ignore_extra() -> None:
    assert Colon.parse_flags("garbage --name: x") == {"name": ["x"]}
    with pytest.raises(commands.TooManyArguments):
        Colon.parse_flags("garbage --name: x", ignore_extra=False)
    with pytest.raises(commands.TooManyArguments):
        Colon.parse_flags("garbage", ignore_extra=False)
    assert Colon.parse_flags("--name: x", ignore_extra=False) == {"name": ["x"]}
    # A positional flag takes the leading text instead.
    assert Positional.parse_flags("hi --to fr", ignore_extra=False) == {"text": ["hi"], "to": ["fr"]}


def test_converter_without_flags() -> None:
    assert Empty.parse_flags("a :b --c") == {}
    assert convert(FromEmpty, "--LIMIT 15").limit == 15


def test_inherited_alias_conflict() -> None:
    class Base(commands.FlagConverter):
        reason: str = "none"

    with pytest.raises(TypeError):

        class Child(Base):
            other: str = commands.flag(aliases=["reason"], default="d")


def test_inherited_flag_override() -> None:
    class Base(commands.FlagConverter):
        reason: str = commands.flag(aliases=["r"], default="none")

    class SameName(Base):
        reason: int = 0

    class SameAttribute(Base):
        reason: str = commands.flag(name="why", aliases=["r"], default="none")

    assert SameName.get_flags()["reason"].annotation is int
    assert set(SameAttribute.get_flags()) == {"why"}
    assert SameAttribute.parse_flags("r: x") == {"why": ["x"]}


def test_class_keeps_its_name() -> None:
    class Named(commands.FlagConverter, prefix="--", delimiter=" "):
        first: str = commands.flag(aliases=["f"], default="")
        last: int = 0

    class Child(Named):
        extra: bool = False

    assert Named.__name__ == "Named"
    assert Child.__name__ == "Child"
    with pytest.raises(commands.TooManyArguments, match="Named"):
        Named.parse_flags("junk --last 1", ignore_extra=False)
    assert Space.__name__ == "Space"


# Conversion and command integration


class Upper(commands.Converter[str]):
    async def convert(self, ctx: Any, arg: str) -> str:
        return arg.upper()


class Boom(Exception): ...


class Exploding(commands.Converter[str]):
    async def convert(self, ctx: Any, arg: str) -> str:
        raise Boom("nope")


class Typed(commands.FlagConverter):
    name: str
    count: int = 1
    enabled: bool = False
    note: str | None
    tags: list[str] = []
    pair: tuple[str, int] = ("x", 0)
    many: tuple[int, ...] = ()
    mapping: dict[str, int] = {}
    mode: Literal["a", "b"] = "a"
    shout: str = commands.flag(converter=Upper, default="")
    dyn: int = commands.flag(default=lambda ctx: 42)
    colour: Colour | None = None


class AllOptional(commands.FlagConverter):
    a: int = 5
    b: str | None


class WithPositional(commands.FlagConverter, prefix="--", delimiter=" "):
    text: str = commands.flag(positional=True, default="")


class InheritsPositional(WithPositional):
    extra: int = 0


class ExplodingFlags(commands.FlagConverter):
    x: str = commands.flag(converter=Exploding)


def parse_command(func: Any, raw: str) -> tuple[list[Any], dict[str, Any]]:
    command = commands.Command(func, name=func.__name__)
    ctx = SimpleNamespace(command=command, _view=StringView(raw))
    return asyncio.run(command._parse_arguments(ctx))  # type: ignore


def test_typed_conversion() -> None:
    async def cmd(ctx: Any, *, flags: Typed) -> None: ...

    _, kwargs = parse_command(
        cmd,
        'name: hello world count: 5 enabled: yes tags: a tags: b c pair: "peter parker" 20 '
        "many: 1 2 3 mapping: x 1 mapping: y 2 mode: b shout: hi colour: #ff0000",
    )
    flags = kwargs["flags"]
    assert (flags.name, flags.count, flags.enabled, flags.note) == ("hello world", 5, True, None)
    assert (flags.tags, flags.pair, flags.many) == (["a", "b c"], ("peter parker", 20), (1, 2, 3))
    assert (flags.mapping, flags.mode, flags.shout, flags.dyn) == ({"x": 1, "y": 2}, "b", "HI", 42)
    assert flags.colour == Colour.from_hex("#ff0000")
    assert dict(flags)["name"] == "hello world"
    assert repr(flags).startswith("<Typed name='hello world'")


@pytest.mark.parametrize(
    ("raw", "error"),
    [
        ("count: 5", commands.MissingRequiredFlag),
        ("name: x count: abc", commands.BadFlagArgument),
        ("name: x name: y", commands.TooManyFlags),
        ("name: x mode: c", commands.BadFlagArgument),
        ("name: x pair: onlyone", commands.MissingFlagArgument),
    ],
)
def test_conversion_errors(raw: str, error: type[commands.FlagError]) -> None:
    async def cmd(ctx: Any, *, flags: Typed) -> None: ...

    with pytest.raises(error):
        parse_command(cmd, raw)


def test_flag_errors_are_bad_arguments() -> None:
    assert issubclass(commands.FlagError, commands.BadArgument)


def test_converter_error_is_the_cause() -> None:
    async def cmd(ctx: Any, *, flags: ExplodingFlags) -> None: ...

    with pytest.raises(commands.BadFlagArgument) as info:
        parse_command(cmd, "x: 1")
    assert isinstance(info.value.original, Boom)
    assert isinstance(info.value.__cause__, Boom)


def test_empty_input_builds_defaults() -> None:
    async def cmd(ctx: Any, *, flags: AllOptional) -> None: ...

    _, kwargs = parse_command(cmd, "")
    assert (kwargs["flags"].a, kwargs["flags"].b) == (5, None)


def test_empty_input_with_required_flag() -> None:
    async def cmd(ctx: Any, *, flags: Typed) -> None: ...

    with pytest.raises(commands.MissingRequiredArgument):
        parse_command(cmd, "")


def test_positional_argument_before_flags() -> None:
    async def cmd(ctx: Any, first: int, *, flags: InheritsPositional) -> None: ...

    args, kwargs = parse_command(cmd, "7 some text --extra 3")
    assert args == [7]
    assert (kwargs["flags"].text, kwargs["flags"].extra) == ("some text", 3)


def test_two_positional_flags_across_classes() -> None:
    with pytest.raises(TypeError):

        class Two(WithPositional):
            other: str = commands.flag(positional=True, default="")


@pytest.mark.parametrize(
    "body",
    [
        "a: int = commands.flag(aliases=['b'])\n    b: int",
        "a: set[int]",
        "a: int = commands.flag(name='a b')",
        "a: int = commands.flag(name='a:b')",
    ],
)
def test_invalid_definitions(body: str) -> None:
    with pytest.raises((TypeError, ValueError)):
        exec(f"class X(commands.FlagConverter):\n    {body}", {"commands": commands})


def test_mutable_default_is_not_shared() -> None:
    first = convert(Space, "")
    first.tags.append("leak")
    assert convert(Space, "").tags == []
