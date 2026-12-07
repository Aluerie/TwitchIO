"""FlagConverter with string annotations, as with ``from __future__ import annotations``."""

from __future__ import annotations

import asyncio
from typing import Any

from twitchio.ext import commands


class Flags(commands.FlagConverter, prefix="--", delimiter=" "):
    text: str = commands.flag(positional=True, default="")
    count: int = 1
    note: str | None
    tags: list[int] = []
    force: bool = False


@commands.command()
async def _cmd(ctx: Any, *, flags: Flags) -> None: ...


class _Ctx:
    command = _cmd


def test_string_annotations_are_resolved() -> None:
    flags = asyncio.run(Flags.convert(_Ctx(), "hi there --count 3 --tags 1 --tags 2 --force"))  # type: ignore
    assert (flags.text, flags.count, flags.note, flags.tags, flags.force) == ("hi there", 3, None, [1, 2], True)
    assert Flags.get_flags()["note"].default is None
