---
managed-by: Skill(llm-subtask)
status: in-progress
---

# bkz libraries: make the design rules the shortest path

**Priority:** medium -- every new command pays for the gap
**Complexity:** a constellation of small dists, each born at its second instance
**Context:** session c2c75d77 (bukzor-tea measure2), 2026-12-15

## Problem Statement

The command and library rules in `~/.claude/design-rules.kb/` (root,
`cli.kb/`, `python.kb/`) are easiest to follow when compliant code is the
shortest code an agent could write. Where plain code complies, no library
is wanted; where a mechanism repeats across programs, one is.

> [!@bukzor] 2026-12-15, c2c75d77: "What's a constellation of libraries (or,
> perhaps we need just one) that would make following these policies the
> easiest way to implement things, for agents (or humans, alike)?"

## Current Situation

Copies of each mechanism, diverged: `~/lib/pythonpath/bukzor/xtrace.py` and
`bukzor/sh/` (run traced, query silent); tacos-gha `lib/sh`, `lib/user_error.py`
(`UserError(SystemExit)`); chatfs `lib/chatfs/user_error.py`
(`UserError(Exception)`, `@reports_user_errors`) and `entry_points_test.py`.
Evidence, cited by file and line: `2026-12-15-000-bkz-libraries--make-the-design-rules-the-shortest-path.kb/prior-art.md`.

## Proposed Solution

PEP 420 namespace packages under `bkz.` ("bkz." means nothing; it avoids
collisions), one concept per distribution, each in `packages/pypi/` here. Names
are chosen for the call site.

> [!DRAFT] agent-authored 2026-12-15, c2c75d77, vetoable: the cut below.

| layer | dist | call site | serves |
|---|---|---|---|
| 0 | `bkz.sh` | `sh.run(...)`, `sh.query(...)`, `sh.json(...)`, `sh.lines(...)` | trace-effects-not-queries, effects-are-commands |
| 0 | `bkz.errors` | `from bkz.errors import UserError`; `raise UserError("no such repo", status=3)` | cli.kb/a-foreseen-failure-is-a-user-error, python.kb/user-error-subclasses-exception |
| 1 | `bkz.plan` | a plan of argv lines; print by default, `--write` runs the same lines | preview-by-default, cli.kb/a-plan-* |
| 1 | `bkz.cli` | `main = bkz.cli.of(this_script_name)` | cli.kb/a-function-and-its-main, python.kb/usage-is-the-module-docstring |
| test | `bkz.entry_points` | `declared()`, `mains()` | cli.kb/tests-run-functions-and-commands |
| test | `bkz.fake_bin` | pytest fixture `fake_bin` | no-mocks-of-your-own-code |

Reserved until a second instance: `bkz.stage` (a JSON-lines pipeline stage),
`bkz.box` (launch limits), `bkz.aliases` (symlink identities), `bkz.super`
(find the real binary behind a same-named wrapper).

Not libraries: emitting JSON lines is a plain loop
(`cli.kb/emitting-json-lines-is-plain-code.md`). The easy path is also
installed: a ruff `banned-api` (TID251) entry steering `subprocess.run` to
`bkz.sh.run`, a must-read trigger, a project template wiring both.

## Implementation Steps

- [x] `bkz.errors`: `UserError(Exception)`, ruled 2026-12-15; chatfs's decorator ported into `bkz.cli` as `reports_user_errors`, with its tests
  > [!DRAFT] agent-authored 2026-12-16, bkz-libraries, vetoable: ERRORS_NAME
  > is `bkz.errors`. The stdlib has both forms (`email.errors`,
  > `urllib.error`); the plural fits a module that holds foreseen failures,
  > and `qualified-names-do-not-stutter.md` already writes `errors.UserError`.
  > Layout: a one-module concept is one module, `lib/bkz/errors.py`; `bkz/`
  > has no `__init__.py` in any dist (PEP 420), and the directory under
  > `packages/pypi/` is the dist name exactly (`packages/pypi/bkz.errors/`). A
  > single-module dist has nowhere to put `py.typed`, so a consumer outside
  > this workspace type-checks it by inference.
- [x] `bkz.sh`: tacos-gha `lib/sh` ported; `sh.run` traces at level 1, every read (`query`, `lines`, `json`, `jq`, `returncode`, `success`) at 2, any call takes `level=`. The dotfiles copy is a pre-2024-01-29 snapshot of tacos-gha's (before `cee295c` str-not-bytes and `3ea0712` debug levels), so it had nothing to merge.
  > [!DRAFT] agent-authored 2026-12-16, bkz-libraries, vetoable: an effect
  > whose output is needed is a read verb at `level=1`
  > (`sh.json(cmd, level=1)`), not a second effect verb. Verbosity is a
  > `ContextVar` (scoped, thread-safe) started from `$DEBUG`. Root pytest
  > config gained `consider_namespace_packages`: without it a test under
  > `bkz/sh/` puts that directory on `sys.path`, where `json.py` shadows
  > the stdlib.
- [x] `bkz.sh`, second pass (2026-12-16): `sh.cd`, `sh.line`, `sh.redirect`,
      `sh.uniq`, and `timeout=` on `run`, `query`, `json`, `returncode`,
      `success`.
  > [!@bukzor] 2026-12-16: wants `cd`, `line`, `redirect`, `uniq` and
  > timeouts, "soon-ish"; `banner` perhaps not. `cd`'s direnv "should be
  > configurable, somehow"; for now unconditional, and any failure fast and
  > loud.
  > [!DRAFT] agent-authored 2026-12-16, bkz-libraries, vetoable: `cd` runs
  > `direnv allow` only when `direnv status` finds an .envrc not yet allowed
  > (a denied one included), so a directory with no .envrc above it is not
  > a failure; a failing .envrc raises after moving back. `redirect` flushes Python's buffers
  > around each switch and traces the close of its saved descriptor.
  - [ ] Make `cd`'s direnv configurable; no shape chosen yet. tacos-gha's
        uses, three needs:
        - none: `sh.cd(tmp_path, direnv=False)` in `conftest.py` (the `cwd`
          fixture) and `spec/lib/slice_test.py`, entering a scratch dir.
        - layer ("amnesia"): load an .envrc, then `unset DIRENV_DIFF
          DIRENV_WATCHES DIRENV_FILE DIRENV_DIR`, so the next direnv load
          builds on it instead of undoing it. `lib/ci/bin/with-user-env`
          layers tacos-gha's .envrc over the user's;
          `lib/ci/bin/default-shell-post-sudo` takes tacos-gha's as
          defaults; `spec/conftest.py::workdir` does it in Python
          (`del environ["DIRENV_*"]` between two nested `cd`s).
        - reload: `DIRENV_FILE='' direnv export bash` in `lib/make/pyenv`
          re-applies an .envrc direnv thinks is already loaded (after
          `unset MAKEFLAGS`).
        > [!@bukzor] 2026-12-16: "on the way out" is "a simple restore of
        > stacked state". Done: `cd` snapshots os.environ on entry and
        > restores it on exit, as a subshell would, so the block's own
        > changes are undone too and the exit never runs direnv.
        - [ ] Amnesia on the way in, by default? The owner is "not so sure".
          Against it: `cd` into a subdirectory with its own .envrc would
          stack rather than replace, unlike the owner's direnv shell (owner
          parity) and unlike a replay of the trace log; an inner .envrc
          using `source_up` applies the outer one twice (`PATH_add`
          duplicates); unrelated directories inherit by Python nesting; a
          child process that runs direnv sees nothing loaded and loads it
          again.
          > [!DRAFT] agent-authored 2026-12-16, bkz-libraries, vetoable:
          > plain direnv by default (what `cd` does now); layering by an
          > explicit call that unsets the four `DIRENV_*` variables, as the
          > shell scripts did, undone by the enclosing `cd`'s restore.
          > `direnv=False` for "none".
  - [ ] "Got JSON" result logging: tacos-gha printed each `json`/`jq`
        result one level above its command's trace. Restore at level 3?
        Explained to the owner 2026-12-16; no ruling.
  - Not ported, none asked for: `banner`, `comment`, `get_HERE`, the `:`
    rewrite.
  - [ ] The old copies import it: dotfiles `bukzor/sh/` (one user,
        `bukzor/dotfiles/hg/hooks.py`) and `bukzor/xtrace.py` (no users
        found) retire; chatfs `lib/chatfs/shell/sh.py` and `user_error.py`
        move over. tacos-gha is getsentry's and stays.
- [ ] Projects find the libraries once they exist
  - [ ] `~/.claude/reference.kb/python/style.md`: one line naming them; it is read before any Python is written
  - [ ] ruff `banned-api` (TID251) steering `subprocess.run` to `bkz.sh.run`, and a project template carrying it
  - [ ] bukzor-tea `measure2`: declare the dependency; move `ratchet`'s bare `subprocess.run` calls over (about twenty)
- [ ] `bkz.cli.of`: after MAIN_PARSE below
- [ ] `bkz.entry_points`, `bkz.fake_bin`: lift from chatfs and bukzor-sandbox tests
  > [!DRAFT] agent-authored 2026-12-16, bkz-libraries, vetoable: neither,
  > yet. A fake binary shares one line across its two instances
  > (`monkeypatch.setenv("PATH", f"{stubs}:...")`); the rest differs
  > (bukzor-sandbox's `conftest.py` writes its `gh` from a string and
  > replaces PATH; chatfs's `provider/cache_layout_test.py` ships a stub
  > directory and prepends it), so it is plain code
  > (`a-library-only-where-a-mechanism-is-needed.md`). The entry-point
  > check has one instance (chatfs's `entry_points_test.py`), and it checks
  > chatfs's naming (command = module path), which bukzor-tools does not
  > follow. Its likely second instance: this repo's root `pyproject.toml`,
  > which re-exports every member's `[project.scripts]` by hand.
- [ ] `bkz.plan`: after a second plan-printing command exists besides bukzor-sandbox's
- [ ] `~/.claude/design-rules.kb/`: move the rules only measure2 witnesses (`name-things-before-starting-them`, `limits-are-set-by-mechanism`, `identities-join-without-converters`, `cli.kb/every-stop-is-also-recorded`) to measure2's ledger, or find each a second instance

## Open Questions

- MAIN_PARSE: is the argv grammar the plain function's signature, or the docstring's usage block?
- MAIN_FACTORY_PRIOR: the owner recalls a "standard main" factory; where is it?
  Searched 2026-12-16 (`~/lib`, `~/bin`, `~/claude`, the owner's repos,
  tacos-gha, bukzor.sandbox): no factory by name, and no signature-driven
  argv parsing of the owner's. Nearest: tacos-gha `lib/ci/tacos_summary.py`
  `main_helper(tacos_apply_summary)`, a plain function named for its command
  adapted by a shared helper, but written by kneeyo1 (2024-03-13) and
  specific to the summary commands. Not on disk: the Yelp-era repos (pgctl,
  venv-update).
- BASH_GAP: what serves a bash command the way `bkz.cli` serves Python?

## Success Criteria

- [ ] A new Python command that follows the cli.kb rules is shorter than one that doesn't
- [ ] Each mechanism has one implementation; the copies above import it

## Notes

Design reasons: `~/.claude/docs/dev/claims.kb/design.md`.
