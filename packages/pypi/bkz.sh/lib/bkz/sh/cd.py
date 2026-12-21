"""Change directory for a block, with that directory's direnv loaded."""

import os
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from pathlib import Path

from .core import run
from .io import xtrace
from .json import json

DIRENV_ALLOWED = 0  # `direnv status --json`: 0 allowed, 1 not yet, 2 denied


@contextmanager
def cd(dirname: Path | str) -> Generator[Path]:
    """Run the block in `dirname` (relative to $PWD) with its direnv loaded,
    then move back to the directory and environment it found, as a subshell
    would: what the block changed in os.environ is undone too.

    direnv is not optional: an .envrc found is allowed and loaded, and one
    that fails raises CalledProcessError -- after moving back.
    """
    oldpwd = Path(os.environ.get("PWD") or os.getcwd())
    newpwd = Path(os.path.normpath(oldpwd / dirname))
    saved = dict(os.environ)
    _chdir(newpwd, shown=dirname)
    try:
        _load_direnv()
        yield newpwd
    finally:
        _chdir(oldpwd, shown=oldpwd)
        os.environ.clear()
        os.environ.update(saved)


def _chdir(path: Path, shown: Path | str) -> None:
    xtrace(("cd", shown))
    os.chdir(path)
    os.environ["PWD"] = str(path)


def _load_direnv() -> None:
    """Make os.environ what direnv says it is here: unload the .envrc left
    behind, then allow and load the one found here, if any."""
    status = json(("direnv", "status", "--json"))
    assert isinstance(status, Mapping), status
    state = status["state"]
    assert isinstance(state, Mapping), state
    found = state["foundRC"]
    if found is not None:
        assert isinstance(found, Mapping), found
        if found["allowed"] != DIRENV_ALLOWED:
            run(("direnv", "allow"))

    changes = json(("direnv", "export", "json"))
    if changes is None:
        return
    assert isinstance(changes, Mapping), changes
    for name, value in changes.items():
        if value is None:
            _ = os.environ.pop(name, None)
        else:
            assert isinstance(value, str), (name, value)
            os.environ[name] = value
