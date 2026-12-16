"""Adapt a plain function to a command's conventions."""

import functools
import sys
from collections.abc import Callable

from bkz.errors import UserError


def reports_user_errors(main: Callable[[], None]) -> Callable[[], None]:
    """Wrap a command's `main` so a UserError exits with its status,
    printing its message (if any) to stderr and no traceback. Every other
    exception still surfaces with its traceback."""

    @functools.wraps(main)
    def wrapper() -> None:
        try:
            main()
        except UserError as error:
            if str(error):
                print(error, file=sys.stderr)
            sys.exit(error.status)

    return wrapper
