"""
MIT License

Copyright (c) 2017 - Present TwitchIO, PythonistaGuild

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

import inspect
from typing import TYPE_CHECKING, Any

from twitchio.exceptions import TwitchioException

from .cooldowns import BaseCooldown


if TYPE_CHECKING:
    from .flags import Flag


__all__ = (
    "ArgumentError",
    "BadArgument",
    "BadFlagArgument",
    "BadUnionArgument",
    "CommandError",
    "CommandExistsError",
    "CommandHookError",
    "CommandInvokeError",
    "CommandNotFound",
    "CommandOnCooldown",
    "ComponentLoadError",
    "ConversionError",
    "ExpectedClosingQuoteError",
    "FlagError",
    "GuardFailure",
    "InputError",
    "InvalidEndOfQuotedStringError",
    "MissingFlagArgument",
    "MissingRequiredArgument",
    "MissingRequiredFlag",
    "ModuleAlreadyLoadedError",
    "ModuleLoadFailure",
    "ModuleNotLoadedError",
    "NoEntryPointError",
    "PrefixError",
    "TooManyArguments",
    "TooManyFlags",
    "TranslatorError",
    "UnexpectedQuoteError",
)


class CommandError(TwitchioException):
    """Base exception for command related errors.

    All commands.ext related exceptions inherit from this class.
    """


class ComponentLoadError(CommandError):
    """Exception raised when a :class:`.commands.Component` fails to load."""


class CommandInvokeError(CommandError):
    """Exception raised when an error occurs during invocation of a command.

    Attributes
    ----------
    original: :class:`Exception` | None
        The original exception that caused this error. Could be ``None``.
    """

    def __init__(self, msg: str | None = None, original: Exception | None = None) -> None:
        self.original: Exception | None = original
        super().__init__(msg)


class CommandHookError(CommandInvokeError): ...


class CommandNotFound(CommandError):
    """Exception raised when a message is processed with a valid prefix and no :class:`~twitchio.ext.commands.Command`
    could be found.
    """


class CommandExistsError(CommandError):
    """Exception raised when you try to add a command or alias to a command that is already registered on the
    :class:`~twitchio.ext.commands.Bot`."""


class PrefixError(CommandError):
    """Exception raised when invalid prefix or prefix callable is passed."""


class InputError(CommandError):
    """Base exception for errors raised while parsing the input for command invocation. All :class:`ArgumentError` and
    child exception inherit from this class."""


class ArgumentError(InputError):
    """Base exception for errors raised while parsing arguments in commands."""


class UnexpectedQuoteError(ArgumentError):
    """Exception for a quote mark inside a non-quoted argument.

    The argument parser no longer raises it: a quote inside a word, e.g. a U+2019 apostrophe, is part of the word.
    The class is kept so that existing ``except`` clauses still work.
    """

    def __init__(self, quote: str) -> None:
        self.quote: str = quote
        super().__init__(f"Unexpected quote mark, {quote!r}, in non-quoted string")


class InvalidEndOfQuotedStringError(ArgumentError):
    def __init__(self, char: str) -> None:
        self.char: str = char
        super().__init__(f"Expected space after closing quotation but received {char!r}")


class ExpectedClosingQuoteError(ArgumentError):
    def __init__(self, close_quote: str) -> None:
        self.close_quote: str = close_quote
        super().__init__(f"Expected closing {close_quote}.")


class GuardFailure(CommandError):
    """Exception raised when a :func:`~.commands.guard` fails or blocks a command from executing.

    This exception should be subclassed when raising a custom exception for a :func:`~twitchio.ext.commands.guard`.
    """

    def __init__(self, msg: str | None = None, *, guard: Any | None = None) -> None:
        self.guard: Any | None = guard
        super().__init__(msg or "")


class ConversionError(ArgumentError):
    """Base exception for conversion errors which occur during argument parsing in commands."""


class BadArgument(ConversionError):
    """Exception raised when a parsing or conversion failure is encountered on an argument to pass into a command."""

    def __init__(self, msg: str, *, name: str | None = None, value: str | None) -> None:
        self.name: str | None = name
        self.value: str | None = value
        super().__init__(msg)


class BadUnionArgument(BadArgument):
    """Exception raised when no converter of a :class:`~typing.Union` parameter could convert the argument.

    A Union of a single converter and ``None``, e.g. ``User | None``, raises that converter's error instead.

    Attributes
    ----------
    converters: tuple[Any, ...]
        The converters that were tried, in order.
    errors: list[Exception]
        The error each converter raised, in the same order.
    """

    def __init__(
        self, msg: str, *, name: str | None = None, value: str | None, converters: tuple[Any, ...], errors: list[Exception]
    ) -> None:
        self.converters: tuple[Any, ...] = converters
        self.errors: list[Exception] = errors
        super().__init__(msg, name=name, value=value)


class MissingRequiredArgument(ArgumentError):
    """Exception raised when parsing a command and a parameter that is required is not encountered."""

    def __init__(self, param: inspect.Parameter) -> None:
        self.param: inspect.Parameter = param
        super().__init__(f'"{param.name}" is a required argument which is missing.')


class TooManyArguments(ArgumentError):
    """Exception raised when a command receives more arguments than it accepts."""


class FlagError(BadArgument):
    """Base exception for all :class:`~twitchio.ext.commands.FlagConverter` parsing errors.

    Attributes
    ----------
    flag: :class:`~twitchio.ext.commands.Flag`
        The flag that caused the error.
    """

    def __init__(self, msg: str, *, flag: "Flag", value: str | None = None) -> None:
        self.flag: Flag = flag
        super().__init__(msg, name=flag.name, value=value)


class TooManyFlags(FlagError):
    """Exception raised when a flag has received too many values.

    Attributes
    ----------
    flag: :class:`~twitchio.ext.commands.Flag`
        The flag that received too many values.
    values: list[str]
        The values that were passed.
    """

    def __init__(self, flag: "Flag", values: list[str]) -> None:
        self.values: list[str] = values
        super().__init__(
            f'Too many values for flag "{flag.name}", expected {flag.max_args} but received {len(values)}.',
            flag=flag,
        )


class BadFlagArgument(FlagError):
    """Exception raised when a flag failed to convert a value.

    Attributes
    ----------
    flag: :class:`~twitchio.ext.commands.Flag`
        The flag that failed to convert.
    argument: str
        The argument supplied by the caller that was not converted.
    original: Exception
        The exception that was raised during conversion.
    """

    def __init__(self, flag: "Flag", argument: str, original: Exception) -> None:
        self.argument: str = argument
        self.original: Exception = original

        try:
            name = flag.annotation.__name__
        except AttributeError:
            name = flag.annotation.__class__.__name__

        super().__init__(f'Could not convert "{argument}" to {name} for flag "{flag.name}".', flag=flag, value=argument)


class MissingRequiredFlag(FlagError):
    """Exception raised when a required flag was not given.

    Attributes
    ----------
    flag: :class:`~twitchio.ext.commands.Flag`
        The required flag that was not found.
    """

    def __init__(self, flag: "Flag") -> None:
        super().__init__(f'Flag "{flag.name}" is required and missing.', flag=flag)


class MissingFlagArgument(FlagError):
    """Exception raised when a flag did not get a value.

    Attributes
    ----------
    flag: :class:`~twitchio.ext.commands.Flag`
        The flag that did not get a value.
    """

    def __init__(self, flag: "Flag") -> None:
        super().__init__(f'Flag "{flag.name}" does not have an argument.', flag=flag)


class ModuleError(TwitchioException):
    """Base exception for module related errors."""


class ModuleLoadFailure(ModuleError):
    """Exception raised when a module failed to load during execution or `setup` entry point."""

    def __init__(self, name: str, exc: Exception) -> None:
        super().__init__(name, exc)


class NoEntryPointError(ModuleError):
    """Exception raised when the module does not have a `setup` entry point coroutine."""

    def __init__(self, msg: str) -> None:
        super().__init__(msg)


class ModuleAlreadyLoadedError(ModuleError):
    """Exception raised when a module has already been loaded."""

    def __init__(self, msg: str) -> None:
        super().__init__(msg)


class ModuleNotLoadedError(ModuleError):
    """Exception raised when a module was not loaded."""

    def __init__(self, msg: str) -> None:
        super().__init__(msg)


class CommandOnCooldown(GuardFailure):
    """Exception raised when a command is invoked while on cooldown/ratelimited.

    Attributes
    ----------
    cooldown: :class:`~.commands.BaseCooldown`
        The specific cooldown instance used that raised this error.
    remaining: :class:`float`
        The time remaining for the cooldown as a :class:`float` of seconds.
    """

    def __init__(self, msg: str | None = None, *, cooldown: BaseCooldown, remaining: float) -> None:
        self.cooldown: BaseCooldown = cooldown
        self.remaining: float = remaining
        super().__init__(msg or f"Cooldown is ratelimited. Try again in {remaining} seconds.")


class TranslatorError(CommandError):
    """Exception raised when a :class:`.commands.Translator` raises an error while attempting to get a language code
    or translate content provided to :meth:`~.commands.Context.send_translated`.

    Attributes
    ----------
    original: :class:`Exception` | None
        The original exception that caused this error. Could be ``None``.
    """

    def __init__(self, msg: str | None = None, original: Exception | None = None) -> None:
        self.original: Exception | None = original
        super().__init__(msg)
