"""Run commands, each traced to stderr as a copy-pasteable line.

An effect (`run`) is traced at the default verbosity, so the log is the
replayable script of what changed. A query (`query`, `lines`, `json`, `jq`,
`returncode`, `success`) is traced only when $DEBUG is 2 or more (`loud()`).
Any call can name its own `level=`: an effect whose output you need, such as
a `gh api -X POST`, is `json(cmd, level=1)`.

    from bkz.sh import sh

    sh.run(("git", "push", "origin", branch))
    head = sh.query(("git", "rev-parse", "HEAD"))
"""

from subprocess import CalledProcessError as CalledProcessError
from subprocess import TimeoutExpired as TimeoutExpired

from .cd import cd as cd
from .core import LessThanOneError as LessThanOneError
from .core import MoreThanOneError as MoreThanOneError
from .core import line as line
from .core import lines as lines
from .core import query as query
from .core import returncode as returncode
from .core import run as run
from .core import success as success
from .io import STDERR as STDERR
from .io import STDIN as STDIN
from .io import STDOUT as STDOUT
from .io import debug as debug
from .io import info as info
from .io import loud as loud
from .io import quiet as quiet
from .io import quote as quote
from .io import redirect as redirect
from .io import uniq as uniq
from .io import verbosity as verbosity
from .io import xtrace as xtrace
from .json import jq as jq
from .json import json as json
from .types import FD as FD
from .types import Command as Command
from .types import JsonValue as JsonValue
