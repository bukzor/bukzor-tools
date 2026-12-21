"""A command's output, parsed as JSON."""

import json as JSON
from collections.abc import Iterator
from typing import cast

from .core import lines, query
from .io import QUERY, UTF8
from .types import Command, JsonValue


def json(
    cmd: Command, *, timeout: float | None = None, level: int = QUERY
) -> JsonValue:
    """Parse the one JSON value on a command's stdout; None for no output."""
    text = query(cmd, timeout=timeout, level=level)
    if not text:
        return None
    return cast(JsonValue, JSON.loads(text))


def jq(
    cmd: Command, *, encoding: str = UTF8, level: int = QUERY
) -> Iterator[JsonValue]:
    """Each value of a command's JSON-lines stdout, as it arrives."""
    for line in lines(cmd, encoding=encoding, level=level):
        try:
            result = cast(JsonValue, JSON.loads(line))
        except ValueError as error:
            raise ValueError(f"bad JSON: {line!r}") from error
        else:
            yield result
