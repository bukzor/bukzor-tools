"""Run a command, traced first; `_popen` and `_wait` plus their callers."""

import subprocess
from collections.abc import Iterator
from os import environ
from typing import IO

from .io import EFFECT, QUERY, UTF8, stringify, xtrace
from .types import Command, Environ


def run(
    cmd: Command,
    *,
    env: Environ | None = None,
    input: str | None = None,
    timeout: float | None = None,
    level: int = EFFECT,
) -> None:
    """Run a command to completion. Raises on error.

    >>> run(('false', 'not ok'))
    Traceback (most recent call last):
        ...
    subprocess.CalledProcessError: Command '('false', 'not ok')' returned non-zero exit status 1.
    """
    _ = _wait(
        _popen(cmd, env=env, input=input, level=level), input=input, timeout=timeout
    )


def query(cmd: Command, *, timeout: float | None = None, level: int = QUERY) -> str:
    """A command's output, trailing newlines stripped. Raises on error."""
    process = _popen(cmd, capture_output=True, level=level)
    return _wait(process, timeout=timeout).stdout.rstrip("\n")


def lines(cmd: Command, *, encoding: str = UTF8, level: int = QUERY) -> Iterator[str]:
    """Each line of a command's output, stripped, as it arrives; empty lines
    and lines starting with `#` are skipped. Raises on error, after the last
    line."""
    process = _popen(cmd, encoding=encoding, capture_output=True, level=level)
    stdout: IO[str] | None = process.stdout  # typeshed says IO[Any]
    assert stdout, stdout
    for line in stdout:
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        yield line

    _ = _wait(process)


def line(cmd: Command, *, encoding: str = UTF8, level: int = QUERY) -> str:
    """The one line of a command's output, as `lines` counts them. Raises on
    error, and on zero lines or more than one."""
    found = tuple(lines(cmd, encoding=encoding, level=level))
    if len(found) == 1:
        return found[0]
    elif not found:
        raise LessThanOneError(f"Expected one line, got zero: {cmd}")
    else:
        raise MoreThanOneError(f"Expected one line, got {len(found)}: {found}")


class LessThanOneError(AssertionError):
    """A command expected to print one line printed none."""


class MoreThanOneError(AssertionError):
    """A command expected to print one line printed several."""


def returncode(
    cmd: Command, *, timeout: float | None = None, level: int = QUERY
) -> int:
    """Run a command and report its exit status.

    >>> returncode(('sh', '-c', 'exit 33'))
    33
    """
    process = _popen(cmd, level=level)
    return _wait(process, timeout=timeout, check=False).returncode


def success(
    cmd: Command,
    returncode: int = 0,
    *,
    timeout: float | None = None,
    level: int = QUERY,
) -> bool:
    """Whether a command exits with `returncode`."""
    process = _popen(cmd, level=level)
    return _wait(process, timeout=timeout, check=False).returncode == returncode


def _popen(
    cmd: Command,
    *,
    level: int,
    capture_output: bool = False,
    encoding: str = UTF8,
    env: Environ | None = None,
    input: str | None = None,
) -> subprocess.Popen[str]:
    xtrace(cmd, level=level)
    return subprocess.Popen(
        tuple(stringify(arg, encoding) for arg in cmd),
        text=True,
        encoding=encoding,
        stdin=None if input is None else subprocess.PIPE,
        stdout=subprocess.PIPE if capture_output else None,
        env={**environ, **env} if env else None,
        close_fds=False,
    )


def _wait(
    process: subprocess.Popen[str],
    input: str | None = None,
    timeout: float | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Finish a process: the last half of stdlib's `subprocess.run`."""
    with process:
        try:
            stdout, stderr = process.communicate(input, timeout=timeout)
        except:  # Including KeyboardInterrupt, communicate handled that.
            process.kill()
            # We don't call process.wait() as .__exit__ does that for us.
            raise
        retcode = process.poll()
        if check and retcode:
            raise subprocess.CalledProcessError(
                retcode, process.args, output=stdout, stderr=stderr
            )
    assert retcode is not None, retcode
    return subprocess.CompletedProcess(process.args, retcode, stdout, stderr)
