"""Foreseen failures, reported as a message rather than a traceback.

A traceback says the code is wrong, and points at where. A `UserError`
says the code did its job and found something only the user can fix,
so its message is the whole report and a traceback would only bury it.

It subclasses `Exception`, not `SystemExit`: only a command's `main`
knows it is a command, so only `main` turns the error into an exit
(`bkz.cli.reports_user_errors`). A `SystemExit` would also slip past
`except Exception` in callers, pools and test harnesses.
"""


class UserError(Exception):
    """A foreseen failure: `str()` is what the user reads (empty means
    nothing further to say), `status` the command's exit status."""

    def __init__(self, message: str = "", *, status: int = 1):
        super().__init__(message)
        self.status: int = status
