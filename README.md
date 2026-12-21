# bukzor-tools

Assorted small tools: too small for their own repos, too heavy for
dotfiles. One package per tool, at `packages/<registry>/<dist>/`: the
registry is the ecosystem the package is shaped for (`pypi`,
`psgallery`), published or not, and the directory is its distribution
name. Each ecosystem's shared tooling (workspace config, pinned dev
tools, lint settings) lives at the repo root.

Dotfiles hold glue -- wrappers and shims that only make sense beside my
config. These are programs: they carry knowledge worth testing, grow
subcommands, and shouldn't ride along to every machine that clones my
dotfiles.

## Tools

| package | ecosystem | command | what it does |
| --- | --- | --- | --- |
| [bukzor-tmpwatch](packages/pypi/bukzor-tmpwatch) | pypi | `bukzor-tmpwatch`, `-install` | GC scratch dirs in two phases: quarantine, then purge |
| [claude-code-archeology](packages/pypi/claude-code-archeology) | pypi | `claude-search`, `claude-inventory`, `claude-branch-list`, `-branch-extract`, `claude-jsonl-display` | find, resume and recover past Claude Code sessions |
| [claude-code-slug](packages/pypi/claude-code-slug) | pypi | `claude-slug`, `claude-path` | Claude Code's `projects/<slug>/` path encoding |
| [git-localhost-store](packages/pypi/git-localhost-store) | pypi | `git-localhost-store`, `-install` | keep every `.git` in a central store, so `rm -rf` can't lose commits |
| [google-issuetracker](packages/pypi/google-issuetracker) | pypi | `google-issuetracker` | search Google's public issue trackers (Buganizer) anonymously |
| [upstream-replies](packages/pypi/upstream-replies) | pypi | `upstream-replies` | nag when bug reports I filed get replies |
| [bukzor-tools](packages/pypi/bukzor-tools) | pypi | all of the above | meta-package: depends on every tool and re-exports its commands |
| [PSGalleryWorkspace](packages/psgallery/PSGalleryWorkspace) | psgallery | `Test-PSGalleryWorkspace` | lint and test a repo's `packages\psgallery\` with pinned PSScriptAnalyzer and Pester |

Libraries, no command: [bkz.cli](packages/pypi/bkz.cli),
[bkz.errors](packages/pypi/bkz.errors), [bkz.sh](packages/pypi/bkz.sh).

## Install

### pypi

```bash
uv tool install --editable packages/pypi/bukzor-tools      # everything, shims into ~/.local/bin
uv tool install --editable packages/pypi/upstream-replies  # or just one
```

`--editable` is load-bearing. Without it uv copies the source into the
tool venv, and every command keeps running that copy -- silently, for as
long as it takes you to notice. Editable, `git pull` is the upgrade.
Reinstall only when a dependency changes, since those are still pinned
at install time.

`git-localhost-store` wants one step more, every time it moves: git
looks for its hooks outside any venv, so `git-localhost-store-install`
writes them there and aims the public path at the venv you just
installed into.

### psgallery

PowerShell has no install step to run: `packages/psgallery/` is shaped
like a module-path directory, so a script imports a module by its
checkout path, and `git pull` is the upgrade:

```powershell
Import-Module <checkout>\packages\psgallery\PSGalleryWorkspace
```

For every module by name, in every session, add `<checkout>\packages\psgallery`
to the user `PSModulePath` instead. Every module lookup then reads that
directory, which on a `\\wsl.localhost` checkout means waking WSL.

## Current Work

Check `.claude/todo.md` for active efforts. Load `Skill("llm-subtask")` for
maintenance.

## Develop

### pypi

`.envrc` puts `.venv/bin` on `PATH` and selects basedpyright:

```bash
direnv allow
uv sync --all-packages
pytest
pre-commit run --all-files
```

### psgallery

No uv and no Python. Tests run on the PowerShell a repo's code targets,
which its stub declares to `Test-PSGalleryWorkspace -PowerShell`: `7`
(the default) or `5.1` (Windows PowerShell). PowerShell 7
(`winget install --id Microsoft.PowerShell`) also fetches the dev tools
pinned in `requirements.psd1`, once, into
`%LOCALAPPDATA%\PSGalleryWorkspace\tools`. `PSGalleryWorkspace` itself
runs on both, so ci tests it on both:

```bash
./lint-and-test-powershell.ps1                   # from WSL: on 7
./lint-and-test-powershell.ps1 -PowerShell 5.1   # on 5.1
```

## Adding a tool

### pypi

Copy the shape of the smallest existing package: a `pyproject.toml`
(hatchling, `packages = ["lib/NAME"]`, a `[project.scripts]` entry), the
module under `lib/`, and `*_test.py` beside the code it tests. Add it to
`packages/pypi/bukzor-tools`' `dependencies`, `[tool.uv.sources]`, and
`[project.scripts]` (that last one is what puts the command on PATH for
people who installed the meta-package).

### psgallery

`packages/psgallery/<Module>/` holds `<Module>.psd1` (explicit
`FunctionsToExport`; `PowerShellVersion` and `CompatiblePSEditions` for
the PowerShell it runs on), `<Module>.psm1`, and
`<Module>.Tests.ps1` (Pester 6) beside them. Nothing to register: the
runner checks every directory there, and fails on one without its
manifest.

## Graduation

A tool leaves when it stops being small: its own release cadence, users
who aren't me, or dependencies the other tools shouldn't carry. Extract
it to its own repo then -- the packages are already independently
buildable, so extraction is a directory move plus a dependency swap.
Any ecosystem is welcome under the same rule: it lands as
`packages/<registry>/` plus its tooling at the root.
