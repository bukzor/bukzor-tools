"""The log: messages and command traces on stderr, filtered by verbosity."""

import contextlib
import os
import shlex
import sys
from collections.abc import Generator
from contextvars import ContextVar
from os import getenv

from .types import FD, Command

UTF8 = "utf-8"
PS4 = "+ \x1b[36;1m$\x1b[m "  # bash's xtrace prefix, with a teal $

# The verbosity: a message shows when it is at least the message's level, so
# the default log is the replayable script of effects. It starts at $DEBUG; an
# empty $DEBUG counts as unset.
VERBOSITY = ContextVar("VERBOSITY", default=int(getenv("DEBUG") or "1"))
EFFECT = 1  # the level an effect traces at
QUERY = 2  # the level a query traces at

STDIN: FD = 0
STDOUT: FD = 1
STDERR: FD = 2

# The messages already shown, inside a `uniq()` block; None outside one.
SEEN: ContextVar[set[tuple[object, ...]] | None] = ContextVar("SEEN", default=None)


def info(*msg: object) -> None:
    """Show the user a message."""
    seen = SEEN.get()
    if seen is not None:
        if msg in seen:
            return
        seen.add(msg)
    print(*msg, file=sys.stderr, flush=True)


def debug(*msg: object, level: int = EFFECT) -> None:
    """Show a message when the verbosity is at least `level`."""
    if VERBOSITY.get() >= level:
        info(*msg)


def stringify(arg: object, encoding: str = UTF8) -> str:
    """A command argument as the string the command receives."""
    if isinstance(arg, bytes):
        return arg.decode(encoding)
    else:
        return str(arg)


def quote(cmd: Command) -> str:
    """Escape a command to copy-pasteable shell form.

    >>> print(quote(("ls", "1 2", 3, "4")))
    ls '1 2' 3 4
    """
    return " ".join(shlex.quote(stringify(arg)) for arg in cmd)


def xtrace(cmd: Command, *, level: int = EFFECT) -> None:
    """Show a command as bash's xtrace would, when the verbosity is at least
    `level`."""
    debug(PS4 + quote(cmd), level=level)


@contextlib.contextmanager
def verbosity(level: int) -> Generator[None]:
    """Set the verbosity for the calls inside."""
    token = VERBOSITY.set(level)
    try:
        yield
    finally:
        VERBOSITY.reset(token)


def quiet() -> contextlib.AbstractContextManager[None]:
    """Trace nothing, effects included."""
    return verbosity(0)


def loud() -> contextlib.AbstractContextManager[None]:
    """Trace queries too."""
    return verbosity(QUERY)


@contextlib.contextmanager
def uniq() -> Generator[None]:
    """Show each distinct message once, for the calls inside."""
    token = SEEN.set(set())
    try:
        yield
    finally:
        SEEN.reset(token)


@contextlib.contextmanager
def redirect(from_: FD, to: FD) -> Generator[FD]:
    """Point `from_` at `to` for the block, as bash's `exec 1>&2`; yield the
    descriptor that holds the original. Traced at the query level: it changes
    nothing outside this process."""
    _flush()
    saved = os.dup(from_)
    debug(PS4 + f"exec {saved}>&{from_} {from_}>&{to}", level=QUERY)
    _ = os.dup2(to, from_)
    try:
        yield saved
    finally:
        _flush()
        _ = os.dup2(saved, from_)
        os.close(saved)
        debug(PS4 + f"exec {from_}>&{saved} {saved}>&-", level=QUERY)


def _flush() -> None:
    """Write out Python's buffers, so text lands where it was printed."""
    _ = sys.stdout.flush()
    _ = sys.stderr.flush()
