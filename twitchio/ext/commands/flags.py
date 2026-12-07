"""
MIT License

Copyright (c) 2017 - Present PythonistaGuild
Copyright (c) 2015 - present Rapptz

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

from __future__ import annotations

import copy
import inspect
import re
import sys
from dataclasses import dataclass, field
from re import Pattern
from types import UnionType
from typing import TYPE_CHECKING, Any, Literal, Self, TypeGuard, Union

from twitchio.utils import MISSING, resolve_annotation

from .exceptions import (
    BadArgument,
    BadFlagArgument,
    FlagError,
    MissingFlagArgument,
    MissingRequiredFlag,
    TooManyArguments,
    TooManyFlags,
)
from .view import StringView


if TYPE_CHECKING:
    from collections.abc import Iterator

    from .context import Context


__all__ = (
    "Flag",
    "FlagConverter",
    "flag",
)


try:
    from annotationlib import call_annotate_function, get_annotate_from_class_namespace  # type: ignore

    def _get_annotations_from_namespace(namespace: dict[str, Any]) -> dict[str, Any]:
        # Python 3.14+ classes store a lazy ``__annotate__`` function instead of ``__annotations__``.
        # Format 3 (FORWARDREF) returns real values, and ForwardRefs for names that are not defined yet.
        annotate = get_annotate_from_class_namespace(namespace)  # type: ignore
        if annotate is not None:
            return call_annotate_function(annotate, 3)  # type: ignore
        return namespace.get("__annotations__", {})

except ImportError:

    def _get_annotations_from_namespace(namespace: dict[str, Any]) -> dict[str, Any]:
        return namespace.get("__annotations__", {})


def _is_union(annotation: Any) -> bool:
    return isinstance(annotation, UnionType) or getattr(annotation, "__origin__", None) is Union


def _is_switch(flag: Flag) -> bool:
    annotation = flag.annotation
    if _is_union(annotation):
        return set(annotation.__args__) == {bool, type(None)}
    return annotation is bool


@dataclass
class Flag:
    """Represents a flag parameter for :class:`~twitchio.ext.commands.FlagConverter`.

    The :func:`~twitchio.ext.commands.flag` function helps create these flag objects, but it is not necessary to do so.
    These cannot be constructed manually.

    Attributes
    ----------
    name: str
        The name of the flag.
    aliases: list[str]
        The aliases of the flag name.
    attribute: str
        The attribute in the class that corresponds to this flag.
    default: Any
        The default value of the flag, if available.
    annotation: Any
        The underlying evaluated annotation of the flag.
    max_args: int
        The maximum number of arguments the flag can accept. A negative value indicates an unlimited amount of arguments.
    override: bool
        Whether multiple given values overrides the previous value.
    description: str
        The description of the flag. Not used by the library itself, it can be used to build help messages.
    positional: bool
        Whether the flag is positional or not. There can only be one positional flag.
    """

    name: str = MISSING
    aliases: list[str] = field(default_factory=list)  # type: ignore
    attribute: str = MISSING
    annotation: Any = MISSING
    default: Any = MISSING
    max_args: int = MISSING
    override: bool = MISSING
    description: str = MISSING
    positional: bool = MISSING
    cast_to_dict: bool = False

    @property
    def required(self) -> bool:
        """Property returning whether the flag is required.

        A required flag has no default value.
        """
        return self.default is MISSING

    @property
    def switch(self) -> bool:
        """Property returning whether the flag is a switch.

        A switch is a flag annotated as ``bool`` or ``bool | None``. It can be given without a value,
        e.g. ``--recreate``, which converts to ``True``. It still accepts a value, e.g. ``--recreate no``.
        Without a prefix it still needs its delimiter, e.g. ``recreate:``, since a bare name is an ordinary word.
        """
        return _is_switch(self)


def flag(
    *,
    name: str = MISSING,
    aliases: list[str] = MISSING,
    default: Any = MISSING,
    max_args: int = MISSING,
    override: bool = MISSING,
    converter: Any = MISSING,
    description: str = MISSING,
    positional: bool = MISSING,
) -> Any:
    """Override default functionality and parameters of the underlying :class:`~twitchio.ext.commands.FlagConverter`
    class attributes.

    Parameters
    ----------
    name: str
        The flag name. If not given, defaults to the attribute name.
    aliases: list[str]
        Aliases to the flag name. If not given no aliases are set.
    default: Any
        The default parameter. This could be either a value or a callable that takes
        :class:`~twitchio.ext.commands.Context` as its sole parameter. The callable may be a coroutine function.
        If not given then it defaults to the default value given to the attribute.
    max_args: int
        The maximum number of arguments the flag can accept. A negative value indicates an unlimited amount of arguments.
        The default value depends on the annotation given.
    override: bool
        Whether multiple given values overrides the previous value. The default value depends on the annotation given.
    converter: Any
        The converter to use for this flag. This replaces the annotation at runtime which is transparent to type checkers.
    description: str
        The description of the flag. Not used by the library itself, it can be used to build help messages.
    positional: bool
        Whether the flag is positional or not. There can only be one positional flag.
        The positional flag receives everything given before the first flag.

    Example
    -------

    .. code:: python3

        class BanFlags(commands.FlagConverter):
            reason: str = commands.flag(aliases=["r"], default="No reason given.")
            duration: int = commands.flag(name="time", aliases=["t"], default=0)
    """
    return Flag(
        name=name,
        aliases=aliases,
        default=default,
        max_args=max_args,
        override=override,
        annotation=converter,
        description=description,
        positional=positional,
    )


def is_flag(obj: Any) -> TypeGuard[type[FlagConverter]]:
    return hasattr(obj, "__commands_is_flag__")


def _validate_flag_name(name: str, *, prefixes: tuple[str, ...], delimiter: str) -> None:
    if not name:
        raise ValueError("flag names should not be empty")

    for ch in name:
        if ch.isspace():
            raise ValueError(f"flag name {name!r} cannot have spaces")
        if ch == "\\":
            raise ValueError(f"flag name {name!r} cannot have backslashes")

    if delimiter and delimiter in name:
        raise ValueError(f"flag name {name!r} cannot have the delimiter {delimiter!r} within it")

    # Flags only match at the start of the input or after whitespace, so a prefix inside a name is fine
    # ("--remove-only" with prefix "-"). A name starting with a prefix would be ambiguous: "--x" is "-" + "-x" or "--" + "x".
    for prefix in prefixes:
        if prefix and name.startswith(prefix):
            raise ValueError(f"flag name {name!r} cannot start with the prefix {prefix!r}")


def _get_flags(namespace: dict[str, Any], globals: dict[str, Any], locals: dict[str, Any]) -> dict[str, Flag]:
    annotations = _get_annotations_from_namespace(namespace)
    case_insensitive = namespace["__commands_flag_case_insensitive__"]
    flags: dict[str, Flag] = {}
    cache: dict[str, Any] = {}
    names: set[str] = set()
    positional: Flag | None = None

    for name, annotation in annotations.items():
        flag = namespace.pop(name, MISSING)
        if isinstance(flag, Flag):
            if flag.annotation is MISSING:
                flag.annotation = annotation
        else:
            flag = Flag(name=name, annotation=annotation, default=flag)

        flag.attribute = name
        if flag.name is MISSING:
            flag.name = name

        if flag.positional:
            if positional is not None:
                raise TypeError(f"{flag.name!r} positional flag conflicts with {positional.name!r} flag.")
            positional = flag

        annotation: Any = resolve_annotation(flag.annotation, globals, locals, cache)
        flag.annotation = annotation

        if flag.default is MISSING and is_flag(annotation) and annotation._can_be_constructible():  # type: ignore
            flag.default = annotation._construct_default

        if flag.aliases is MISSING:
            flag.aliases = []

        # Sensible defaults based off of the type annotation:
        # <type> -> (max_args=1)
        # list[str] -> (max_args=-1)
        # tuple[int, ...] -> (max_args=1)
        # dict[K, V] -> (max_args=-1, override=True)
        # str | int -> (max_args=1)
        # str | None -> (default=None, max_args=1)
        if _is_union(annotation):
            if flag.max_args is MISSING:
                flag.max_args = 1
            union_args: tuple[Any, ...] = annotation.__args__  # type: ignore
            if type(None) in union_args and flag.default is MISSING:
                flag.default = None
        else:
            origin = getattr(annotation, "__origin__", None)

            if origin is None:
                # A regular type hint
                if flag.max_args is MISSING:
                    flag.max_args = 1
            elif origin is tuple:
                # tuple parsing is e.g. `flag: peter 20`
                # for tuple[str, int] would give you flag: ('peter', 20)
                if flag.max_args is MISSING:
                    flag.max_args = 1
            elif origin is list:
                if flag.max_args is MISSING:
                    flag.max_args = -1
            elif origin is dict:
                # dict[K, V] is equivalent to list[tuple[K, V]]
                flag.cast_to_dict = True
                if flag.max_args is MISSING:
                    flag.max_args = -1
                if flag.override is MISSING:
                    flag.override = True
            elif origin is Literal:
                if flag.max_args is MISSING:
                    flag.max_args = 1
            else:
                raise TypeError(f"Unsupported typing annotation {annotation!r} for {flag.name!r} flag")

        if flag.override is MISSING:
            flag.override = False

        # Validate flag names are unique
        name = flag.name.casefold() if case_insensitive else flag.name
        if name in names:
            raise TypeError(f"{flag.name!r} flag conflicts with previous flag or alias.")
        names.add(name)

        for alias in flag.aliases:
            alias = alias.casefold() if case_insensitive else alias
            if alias in names:
                raise TypeError(f"{flag.name!r} flag alias {alias!r} conflicts with previous flag or alias.")
            names.add(alias)

        flags[flag.name] = flag

    return flags


class FlagsMeta(type):
    if TYPE_CHECKING:
        __commands_is_flag__: bool
        __commands_flags__: dict[str, Flag]
        __commands_flag_aliases__: dict[str, str]
        __commands_flag_regex__: Pattern[str]
        __commands_flag_case_insensitive__: bool
        __commands_flag_delimiter__: str
        __commands_flag_prefix__: str
        __commands_flag_prefixes__: tuple[str, ...]
        __commands_flag_positional__: Flag | None

    def __new__(
        cls,
        name: str,
        bases: tuple[type, ...],
        attrs: dict[str, Any],
        *,
        case_insensitive: bool = MISSING,
        delimiter: str = MISSING,
        prefix: str | tuple[str, ...] = MISSING,
    ) -> FlagsMeta:
        attrs["__commands_is_flag__"] = True

        try:
            global_ns = sys.modules[attrs["__module__"]].__dict__
        except KeyError:
            global_ns = {}

        frame = inspect.currentframe()
        try:
            if frame is None:
                local_ns = {}
            elif frame.f_back is None:
                local_ns = frame.f_locals
            else:
                local_ns = frame.f_back.f_locals
        finally:
            del frame

        flags: dict[str, Flag] = {}
        aliases: dict[str, str] = {}
        for base in reversed(bases):
            if base.__dict__.get("__commands_is_flag__", False):
                flags.update(base.__dict__["__commands_flags__"])
                aliases.update(base.__dict__["__commands_flag_aliases__"])
                if case_insensitive is MISSING:
                    attrs["__commands_flag_case_insensitive__"] = base.__dict__["__commands_flag_case_insensitive__"]
                if delimiter is MISSING:
                    attrs["__commands_flag_delimiter__"] = base.__dict__["__commands_flag_delimiter__"]
                if prefix is MISSING:
                    attrs["__commands_flag_prefixes__"] = base.__dict__["__commands_flag_prefixes__"]

        if case_insensitive is not MISSING:
            attrs["__commands_flag_case_insensitive__"] = case_insensitive
        if delimiter is not MISSING:
            attrs["__commands_flag_delimiter__"] = delimiter
        if prefix is not MISSING:
            prefixes_ = (prefix,) if isinstance(prefix, str) else tuple(prefix)
            if not prefixes_:
                raise ValueError("prefix cannot be an empty tuple")
            attrs["__commands_flag_prefixes__"] = prefixes_

        case_insensitive = attrs.setdefault("__commands_flag_case_insensitive__", False)
        delimiter = attrs.setdefault("__commands_flag_delimiter__", ":")
        prefixes: tuple[str, ...] = attrs.setdefault("__commands_flag_prefixes__", ("",))
        # The first prefix is the primary one, e.g. for help messages.
        attrs["__commands_flag_prefix__"] = prefixes[0]

        own_flags = _get_flags(attrs, global_ns, local_ns)

        # A flag with the same name or attribute as an inherited one overrides it.
        for key, inherited in list(flags.items()):
            if any(own.name == inherited.name or own.attribute == inherited.attribute for own in own_flags.values()):
                del flags[key]
                aliases = {alias: target for alias, target in aliases.items() if target != key}

        def fold(name: str) -> str:
            return name.casefold() if case_insensitive else name

        taken = {fold(name) for name in flags} | {fold(alias) for alias in aliases}
        for flag_name, flag in own_flags.items():
            # Not ``name``: that is the class name, passed to type.__new__ below.
            for flag_or_alias in (flag_name, *flag.aliases):
                if fold(flag_or_alias) in taken:
                    raise TypeError(f"{flag_name!r} flag name or alias {flag_or_alias!r} conflicts with an inherited flag.")

            flags[flag_name] = flag
            aliases.update(dict.fromkeys(flag.aliases, flag_name))

        # Inherited flags count too: a subclass keeps its base class's positional flag.
        positionals = [flag for flag in flags.values() if flag.positional]
        if len(positionals) > 1:
            names = ", ".join(repr(flag.name) for flag in positionals)
            raise TypeError(f"Only one positional flag is allowed, got {names}.")
        attrs["__commands_flag_positional__"] = positionals[0] if positionals else None

        for flag_name in flags:
            _validate_flag_name(flag_name, prefixes=prefixes, delimiter=delimiter)
        for alias_name in aliases:
            _validate_flag_name(alias_name, prefixes=prefixes, delimiter=delimiter)

        regex_flags = 0
        if case_insensitive:
            flags = {key.casefold(): value for key, value in flags.items()}
            aliases = {key.casefold(): value.casefold() for key, value in aliases.items()}
            regex_flags = re.IGNORECASE

        keys = [re.escape(k) for k in flags]
        keys.extend(re.escape(a) for a in aliases)
        keys = sorted(keys, key=len, reverse=True)

        if keys:
            joined = "|".join(keys)
            # Longest prefix first, so "--to" is read as "--" + "to", not "-" + "-to".
            prefix_group = "|".join(re.escape(p) for p in sorted(prefixes, key=len, reverse=True))
            # A flag must start the input or follow whitespace: "well-to do" has no "-to" flag in it.
            start = rf"(?<!\S)(?:{prefix_group})"
            pattern_str = f"{start}(?P<flag>{joined}){re.escape(delimiter)}"

            # Without a prefix a bare flag name is an ordinary word, so only "name<delimiter>" counts as a flag.
            # With a prefix the flag is unambiguous: a switch can be given bare anywhere, e.g. "--force --name: x",
            # and any flag at the very end without its delimiter is recognised (then raising MissingFlagArgument).
            if all(prefixes):
                switch_keys = [re.escape(k) for k, f in flags.items() if f.switch]
                switch_keys.extend(re.escape(a) for a, target in aliases.items() if flags[target].switch)
                if switch_keys:
                    switch_keys.sort(key=len, reverse=True)
                    pattern_str += rf"|{start}(?P<switch>{'|'.join(switch_keys)})(?=\s|$)"
                pattern_str += rf"|{start}(?P<end>{joined})(?=\s*$)"

            pattern = re.compile(pattern_str, regex_flags)
        else:
            # A converter without flags, e.g. a base class that only sets the prefix and delimiter.
            pattern = re.compile(r"(?!)")
        attrs["__commands_flag_regex__"] = pattern
        attrs["__commands_flags__"] = flags
        attrs["__commands_flag_aliases__"] = aliases

        return type.__new__(cls, name, bases, attrs)


async def _maybe_call_default(ctx: Context[Any], default: Any) -> Any:
    if not callable(default):
        # A fresh copy each time, so a command that mutates e.g. a ``list`` default doesn't change it for the next call.
        if isinstance(default, (list, dict, set)):
            return copy.copy(default)  # type: ignore[reportUnknownArgumentType]
        return default

    result = default(ctx)
    if inspect.isawaitable(result):
        result = await result
    return result


async def _run_converter(ctx: Context[Any], flag: Flag, annotation: Any, argument: str) -> Any:
    command = ctx.command
    if command is None:
        raise RuntimeError("FlagConverter can only convert arguments while a command is being invoked.")

    param = inspect.Parameter(flag.attribute, inspect.Parameter.KEYWORD_ONLY, annotation=annotation)
    try:
        return await command._do_conversion(ctx, param, annotation=annotation, raw=argument)
    except FlagError:
        raise
    except Exception as e:
        # Command._do_conversion wraps errors from converters in a generic BadArgument: unwrap it,
        # so the flag error carries the converter's own exception.
        original = e.__cause__ if isinstance(e, BadArgument) and isinstance(e.__cause__, Exception) else e
        raise BadFlagArgument(flag, argument, original) from original


async def _tuple_convert_all(ctx: Context[Any], argument: str, flag: Flag, converter: Any) -> tuple[Any, ...]:
    view = StringView(argument)
    results: list[Any] = []
    while not view.eof:
        view.skip_ws()
        if view.eof:
            break

        word = view.get_quoted_word()
        if word is None:
            break

        results.append(await _run_converter(ctx, flag, converter, word))

    return tuple(results)


async def _tuple_convert_flag(ctx: Context[Any], argument: str, flag: Flag, converters: Any) -> tuple[Any, ...]:
    view = StringView(argument)
    results: list[Any] = []
    for converter in converters:
        view.skip_ws()
        if view.eof:
            break

        word = view.get_quoted_word()
        if word is None:
            break

        results.append(await _run_converter(ctx, flag, converter, word))

    if len(results) != len(converters):
        raise MissingFlagArgument(flag)

    return tuple(results)


async def _convert_flag(ctx: Context[Any], argument: str, flag: Flag, annotation: Any = None) -> Any:
    annotation = annotation or flag.annotation
    origin = getattr(annotation, "__origin__", None)

    if origin is tuple:
        if annotation.__args__[-1] is Ellipsis:
            return await _tuple_convert_all(ctx, argument, flag, annotation.__args__[0])
        return await _tuple_convert_flag(ctx, argument, flag, annotation.__args__)
    elif origin is list:
        return await _convert_flag(ctx, argument, flag, annotation.__args__[0])
    elif origin is dict:
        # dict[K, V] -> tuple[K, V]
        return await _tuple_convert_flag(ctx, argument, flag, annotation.__args__)

    return await _run_converter(ctx, flag, annotation, argument)


class FlagConverter(metaclass=FlagsMeta):
    """A converter that allows for a user-friendly flag syntax.

    The flags are defined using :pep:`526` type annotations similar to the :mod:`dataclasses` Python module.
    Use :func:`~twitchio.ext.commands.flag` to customise a flag further, e.g. to give it aliases.

    The flag converter consumes the rest of the message, so it should be annotated on a keyword-only parameter
    (one after ``*``). The syntax is ``flag: value`` by default. Values do not need quotes; a value runs until
    the next flag or the end of the message.

    Flag annotations control how values are parsed:

    - ``T``: one value converted to ``T``. Any converter that works on command parameters works here, e.g. ``int``,
      ``bool``, :class:`twitchio.User` or a custom :class:`~twitchio.ext.commands.Converter`.
    - ``T | None``: same as ``T``, with ``None`` as the default.
    - ``bool`` or ``bool | None``: a switch. It can be given without a value, e.g. ``--recreate``, which means ``True``.
      Without a prefix it still needs its delimiter, e.g. ``recreate:``.
    - ``list[T]``: the flag may be given several times, each value is converted to ``T``.
    - ``tuple[A, B]``: one value split into quoted words, converted to ``A`` and ``B``.
    - ``tuple[T, ...]``: one value split into quoted words, each converted to ``T``.
    - ``dict[K, V]``: the flag may be given several times as ``K V`` pairs.
    - ``Literal[...]``: one value, restricted to the given choices.
    - A :class:`~twitchio.ext.commands.FlagConverter` subclass: nested flags.

    Flags without a default are required. When the command is invoked without any input for the converter and
    every flag has a default, an instance with all the defaults is passed instead of raising
    :exc:`~twitchio.ext.commands.MissingRequiredArgument`.

    .. container:: operations

        .. describe:: iter(x)

            Returns an iterator of ``(flag_name, flag_value)`` pairs. This allows it to be, for example,
            constructed as a dict or a list of pairs. Note that aliases are not shown.

    Parameters
    ----------
    case_insensitive: bool
        A class parameter to toggle case insensitivity of the flag parsing.
        If ``True`` then flags are parsed in a case insensitive manner. Defaults to ``False``.
    prefix: str | tuple[str, ...]
        The prefix that all flags must be prefixed with. By default there is no prefix.
        A tuple allows several prefixes, each usable with every flag name and alias, e.g. ``("--", "-")``
        for ``--to`` and ``-t`` style flags. The first one is the primary prefix, used for help messages.
    delimiter: str
        The delimiter that separates a flag's argument from the flag's name. By default this is ``:``.

    Example
    -------

    .. code:: python3

        class EmoteFlags(commands.FlagConverter, prefix="--", delimiter=" "):
            name: str = commands.flag(positional=True)
            alias: str | None = commands.flag(aliases=["a"])
            tags: list[str] = []
            zero_width: bool = False


        @commands.command()
        async def emote(ctx: commands.Context, *, flags: EmoteFlags) -> None:
            await ctx.send(f"name={flags.name} alias={flags.alias} tags={flags.tags} zw={flags.zero_width}")

        # !emote Kappa --a KappaPride --tags funny --tags old --zero_width yes
        # name=Kappa alias=KappaPride tags=['funny', 'old'] zw=True
    """

    @classmethod
    def get_flags(cls) -> dict[str, Flag]:
        """Returns a mapping of flag name to :class:`~twitchio.ext.commands.Flag` object this converter has."""
        return cls.__commands_flags__.copy()

    @classmethod
    def _can_be_constructible(cls) -> bool:
        return all(not flag.required for flag in cls.__commands_flags__.values())

    def __iter__(self) -> Iterator[tuple[str, Any]]:
        for flag in self.__class__.__commands_flags__.values():
            yield (flag.name, getattr(self, flag.attribute))

    @classmethod
    async def _construct_default(cls, ctx: Context[Any]) -> Self:
        self = cls.__new__(cls)
        for flag in cls.__commands_flags__.values():
            setattr(self, flag.attribute, await _maybe_call_default(ctx, flag.default))
        return self

    def __repr__(self) -> str:
        pairs = " ".join([f"{flag.attribute}={getattr(self, flag.attribute)!r}" for flag in self.get_flags().values()])
        return f"<{self.__class__.__name__} {pairs}>"

    @classmethod
    def parse_flags(cls, argument: str, *, ignore_extra: bool = True) -> dict[str, list[str]]:
        """Splits the argument into raw string values per flag, without converting them.

        Parameters
        ----------
        argument: str
            The string to parse.
        ignore_extra: bool
            Whether text before the first flag is ignored when there is no positional flag.
            If ``False``, such text raises :exc:`~twitchio.ext.commands.TooManyArguments`. Defaults to ``True``.

        Returns
        -------
        dict[str, list[str]]
            A mapping of flag name to the raw values given for it, in order.

        Raises
        ------
        MissingFlagArgument
            A flag was given without a value.
        TooManyArguments
            Extra text was given and ``ignore_extra`` is ``False``.
        """
        result: dict[str, list[str]] = {}
        flags = cls.__commands_flags__
        aliases = cls.__commands_flag_aliases__
        positional_flag = cls.__commands_flag_positional__
        case_insensitive = cls.__commands_flag_case_insensitive__
        last_position = 0
        last_flag: Flag | None = None

        first_match = cls.__commands_flag_regex__.search(argument)
        if first_match is not None:
            leading = argument[: first_match.start()].strip()
        else:
            leading = argument.strip()
            last_position = len(argument)

        if positional_flag is not None:
            if leading:
                name = positional_flag.name.casefold() if case_insensitive else positional_flag.name
                result[name] = [leading]
        elif leading and not ignore_extra:
            # Text before the first flag that no positional flag takes
            raise TooManyArguments(f"Too many arguments passed to {cls.__name__}")

        for match in cls.__commands_flag_regex__.finditer(argument):
            begin, end = match.span(0)
            key: str = match.group(match.lastgroup or 0)
            if case_insensitive:
                key = key.casefold()

            if key in aliases:
                key = aliases[key]

            flag = flags.get(key)
            if last_position and last_flag is not None:
                value = argument[last_position:begin].strip()
                if not value:
                    if not last_flag.switch:
                        raise MissingFlagArgument(last_flag)
                    value = "true"

                name = last_flag.name.casefold() if case_insensitive else last_flag.name
                result.setdefault(name, []).append(value)

            last_position = end
            last_flag = flag

        # Add the remaining string to the last available flag
        value = argument[last_position:].strip()

        if last_flag is not None:
            if not value:
                if not last_flag.switch:
                    raise MissingFlagArgument(last_flag)
                value = "true"

            name = last_flag.name.casefold() if case_insensitive else last_flag.name
            result.setdefault(name, []).append(value)

        return result

    @classmethod
    async def convert(cls, ctx: Context[Any], arg: str) -> Self:
        """|coro|

        The method that actually converts an argument to the flag mapping.

        Parameters
        ----------
        ctx: :class:`~twitchio.ext.commands.Context`
            The invocation context.
        arg: str
            The argument to convert from.

        Raises
        ------
        FlagError
            A flag related parsing error.

        Returns
        -------
        :class:`~twitchio.ext.commands.FlagConverter`
            The flag converter instance with all flags parsed.
        """
        arguments = cls.parse_flags(arg)
        flags = cls.__commands_flags__

        self = cls.__new__(cls)
        for name, flag in flags.items():
            try:
                values = arguments[name]
            except KeyError:
                if flag.required:
                    raise MissingRequiredFlag(flag)

                setattr(self, flag.attribute, await _maybe_call_default(ctx, flag.default))
                continue

            if flag.max_args > 0 and len(values) > flag.max_args:
                if flag.override:
                    values = values[-flag.max_args :]
                else:
                    raise TooManyFlags(flag, values)

            # Special case:
            if flag.max_args == 1:
                setattr(self, flag.attribute, await _convert_flag(ctx, values[0], flag))
                continue

            # Another special case, tuple parsing.
            # Tuple parsing is basically converting arguments within the flag
            # So, given flag: hello 20 as the input and tuple[str, int] as the type hint
            # We would receive ('hello', 20) as the resulting value
            # This uses the same whitespace and quoting rules as regular parameters.
            converted: Any = [await _convert_flag(ctx, value, flag) for value in values]

            if flag.cast_to_dict:
                converted = dict(converted)

            setattr(self, flag.attribute, converted)

        return self
