# Prior art for the CLI policies: the owner's own systems

[!DRAFT] agent-authored 2026-12-15, a search report, vetoable. Policy
labels refer to `policy-labels.md` beside this file, a 2026-12-15
snapshot; the rules now live in `~/.claude/design-rules.kb/`.

Method: I listed the git repos under the owner's likely roots and kept
those with commits by "Buck Evan" (54 repos). I ran `git grep` inside each
for fingerprints (xtrace, PS4, `shlex.join`, dry-run, `| bash`), surveyed
`~/claude/` top-down, searched `~/bin`, and ran `gh repo list` and
`gh search code --owner bukzor`. I shallow-cloned `gcloud-data`,
`provisioning` and `python-bukzor-sh` into `clones/`. `python-bukzor-sh`
turned out to be empty. I did not search the owner's older Yelp work
(pgctl, venv-update, pre-commit).

**Authorship of the evidence.** Code and docs from 2023-2024 (tacos-gha,
gcloud-data) predate heavy agent use and are the owner's own. Material
from 2025-2026 is mostly co-written with Claude, so only text marked
`[!@bukzor]` or quoted from the owner is the owner's design choice. I flag the
rest as "agent prose".

---

## Ranking

1. **tacos-gha**: the most complete form of "expose, run, print".
2. **bukzor.sandbox**: preview is the default, and running is `| bash`.
3. **gcloud-data + `~/bin/gcloud-dump-*`**: redo targets, plus symlinks
   that join identities.
4. **prototype.chatfs**: stages hand off only through argv and stdio,
   enforced on purpose.
5. Smaller supporting evidence: the dotfiles `bukzor.xtrace` and `sh`
   library, the Claude Code `bash-preamble` hook, `bukzor-tmpwatch`,
   git-commit-staged, the dotfiles redo test harness, the
   research.graphics phase scripts, and the ADAPTER claim in
   `~/claude/bukzor-packaging`.

---

## 1. tacos-gha (`~/repo/github.com/getsentry/tacos-gha`)

Authorship: 542 of about 780 commits by Buck Evan, 2023-11-17 to
2024-12-04. The `lib/sh` package is the owner's (40 commits, created 2023-12-07,
`1757f64`).

This is a Terraform-in-GitHub-Actions system built as a large set of
small commands. `bin/` holds symlinks into `lib/<area>/` (for example
`bin/tf-lock-acquire -> ../lib/tf_lock/...`), so every internal step is
a command on PATH.

### Policies demonstrated

- **"Expose, run, print" / OWNER_PARITY.**
  - `lib/sh/io.py:56-71`: every subprocess goes through `_popen`, which
    calls `xtrace(cmd)` first (`lib/sh/core.py`, `_popen`). The trace is
    "copy-pasteable", using `shlex.quote` and a bash-style teal `PS4`.
    The log of a Python program is therefore a shell script.
  - `lib/ci/bin/terragrunt:3`: "We use the `terragrunt` name so that CI
    shows copy-pasteable commands. *All* settings here should represent
    behaviors that people 'should expect' to change between CI and local
    commands." The wrapper takes the vendor's name, sets CI defaults
    through env vars, and finds the real binary with `super`
    (`lib/unix/super`, "Find the next command in your $PATH with the same
    name").
- **ONE_SURFACE.**
  - `lib/tf_lock/tf_lock_acquire.py:26`: the Python acquirer gets lock
    state by running its own exposed command, `sh.json(("tf-lock-info",
    root_module))`. It does not import the logic behind it.
  - `Makefile:1,42`: "all recipes live in scripts at ./lib/make/". The
    single pattern rule is `@set -x; "$<"`. Make only orders steps; every
    step is a script the owner can run by hand, and make shows each one
    traced.
- **DATA_IO.**
  - `lib/tf_lock/tf-lock-info:30,37`: Terraform's prose error is turned
    into JSON (`error2json`, `echo '{"lock": false}'`). This is the prose
    parsing done once, at the vendor boundary, so later stages read JSON.
  - `lib/sh/json.py:31` `sh.jq(cmd)` reads JSON lines from a subprocess;
    `lib/ci/list-slices` is a `jq` pipeline between commands.
  - `lib/tacos/plan:5`: `exec 3>&1 1>&2`, commented "stdout is reserved
    for tf plan results". Data goes to stdout and everything else to
    stderr.
  - Exit codes: `TF_LOCK_EHELD=3` is a distinct "a stop, not an error"
    code (`lib/tf_lock/lib/env.sh:9`). This is richer than the 0/1/2 that
    DATA_IO allows.
- **STOPS_KEPT.** `lib/github_actions/set-output:9,15` (`gha-set-output`)
  is a tee filter. It streams stdin to stdout and also appends it to
  `$GITHUB_OUTPUT`, so a pipeline stays linear while the record keeps
  the value: `... | gha-set-env TF_ROOT_MODULES | gha-set-output slices
  | jq .` (`lib/ci/list-slices`).
- **TEST_AT_SEAMS.** `spec/behaviors/*.py` drive real PRs and check
  behavior (`pr.check("Terraform Plan").wait().success`), and every
  `lib/sh` function carries doctests that run real commands.

### Better than the policies

- **The trace has levels.** `DEBUG` (`lib/sh/io.py`) defaults to 1;
  `xtrace(cmd, level=2)` hides plumbing, and `sh.quiet()`/`sh.loud()`
  scope the verbosity. `lib/unix/quietly` runs a command under
  `set -x`, prints its output in full only on failure, and trims it on
  success. The policies treat printing as on or off. The owner treats it
  as a level, with the command line shown first.
- **Wrap under the vendor's own name.** VENDOR_INTERFACE says to call the
  vendor directly and wrap only for owned policy. tacos-gha wraps
  *under the vendor's name* (`terragrunt`, plus `super` to find the next
  binary of that name). The trace then shows `terragrunt plan ...`, the
  command a human types, while CI-only defaults live in env vars the
  wrapper sets. That is better than either extreme: one argv, two
  environments, and the difference confined to one documented file.
- **Convert prose once, at the boundary.** DATA_IO says "no consumer
  parses prose". tacos-gha shows where the unavoidable prose parsing
  goes: one adapter command (`tf-lock-info`) per vendor surface, emitting
  JSON.

### Contradictions (counter-evidence for ONE_RULE_ONE_SOURCE)

- `TF_LOCK_EHELD = 3` is defined three times: `lib/tf_lock/lib/env.py:23`,
  `lib/tf_lock/lib/env.sh:9` and `lib/tf_lock/release.py:20`.
- `lib/ci/bin/terragrunt` and `lib/tf_lock/bin/terragrunt` are near
  duplicates.
- The policy is aspirational. Even the owner's best system breaks it
  where bash and Python must share a constant.

---

## 2. bukzor.sandbox (`~/repo/github.com/bukzor.sandbox`)

Authorship: 20 of 20 commits by Buck Evan, 2026-10-23 to 2026-10-26.
The prose is agent-written, but the design rulings are quoted from the
owner and marked `[!@bukzor]`.

### Policies demonstrated

- **EFFECT_PREVIEW, strengthened into "the command is the preview".**
  `docs/dev/claims.kb/design.kb/components.kb/create.md` says:
  `bukzor-sandbox create (--public|--private|--internal) PATH... | bash`.
  It records the ruling, `[!@bukzor]` 2026-10-26: "*print* the commands
  to stdout, and leave `| bash` as the 'commit' step". `create` performs
  no effects at all. Its output is a bash script that opens with
  `set -euxo pipefail` and a green `PS4`
  (`packages/bukzor-sandbox-tools/lib/bukzor_sandbox_tools/create.py:14-18`).
  Running the preview is the act, and the trace of that run is the log.
- **CUT_AT_SEAMS.** The same ruling: "the record is not the script's to
  write: make that bit into a (smaller) bukzor-sandbox sub-command ...
  gh repo clone ... bukzor-sandbox import". The printed script calls
  `bukzor-sandbox import PATH`, so the tool's own seam appears in its
  plan as a command.
- **VENDOR_INTERFACE, owner-ruled.**
  `docs/dev/claims.kb/technical-policy.kb/single-command-unwrapped.md`
  (SINGLE_COMMAND_UNWRAPPED, force: must): "Let's not wrap single
  commands without adding any value." `own-scripts.md` (OWN_SCRIPTS): the
  tooling is scripts over `gh` and `git`, with no third-party tool.
- **TEST_AT_SEAMS.**
  `packages/bukzor-sandbox-tools/lib/bukzor_sandbox_tools/conftest.py:9-21`
  puts a fake `gh` first on PATH. It logs `"$*"` and simulates
  `repo create`, `view` and `clone` on directories.
  `create_test.py::it_makes_nothing_itself` asserts that the only `gh`
  call is a read (`repo view`) and that nothing was written. A second
  test pipes the printed script to `bash` and checks the resulting state.

### Better than the policies

- **The dry run is the default, not a flag.** EFFECT_PREVIEW asks for "a
  form that prints". Here the printing form is the only form, and the
  shell is the executor. The preview cannot drift from the act, because
  the act is a literal execution of the preview's text.
- **Validate everything, then print nothing on failure.**
  `create_test.py::it_reports_every_failed_path_and_prints_nothing`: all
  paths are checked first, and each failure is reported in `mkdir`'s
  words (`File exists`). If any path fails, the exit status is 1 and
  stdout is empty, so `| bash` runs nothing. A partial plan can never be
  executed.
- **REUSE_SEMANTICS and EXACT_STRING**
  (`technical-policy.kb/reuse-preexisting-semantics.md`,
  `exact-string-equality.md`). Underdetermined CLI behavior copies a
  preexisting analogue, spellings included (mkdir's errors, gh's
  visibility flags). "One thing, one string": the repository name equals
  the record stem equals the clone stem. EXACT_STRING is a stronger
  answer to IDENTITIES_JOINED: where the system mints the names, make
  them equal, so no conversion command is needed.

---

## 3. gcloud-data (`clones/gcloud-data`, GitHub `bukzor/gcloud-data`) and `~/bin/gcloud-dump-*`

Authorship: every commit is by Buck Evan, 2023-08-15 to 2025-08-21; the
work was done for Sentry. The same scripts live in `~/bin` and
`~/repo/dotfiles/work/bin`.

### Policies demonstrated

- **STRUCTURED_DATA and EXPOSURE.** The whole GCP organization is
  mirrored to disk as JSON (`README.md`: "a json dump of our security
  data. This makes many operations much simpler"). Queries are then
  ordinary commands: `git grep -l 'custom.browser' '**/iam-policy.json'`,
  or `find -name role.json | xargs grep -l ... | xargs ls -lhS`.
- **CUT_AT_SEAMS with redo.** `all.do` and `organizations.list.do`: every
  derived file is built by its own `.do` script, `redo-ifchange` composes
  them, and `.hourly.txt.do` invalidates them by time. `redo X` is the
  command for each step.
- **Mark the effect, not every command.** `sbin/show` is the whole
  script: `set -x; "$@"`. It is used as
  `show gcloud organizations list ...` in `organizations.list.do`: only
  the remote call is traced, not the local `sed`.
- **Small single-purpose filters.** The repo also ships `sbin/exists`,
  `json-to-ndjson`, `symlink`, `redo-from` and `redo-stem`.

### Better than the policies

- **The filesystem joins identities.** `~/bin/gcloud-dump-project`
  stores each object once, under its numeric ID (`projects/<number>/`),
  and symlinks every other name to it: `projects/<name>`, and
  `folders/<parent>/projects/<name>`. The README's "find all aliases of
  an object" is `find -follow -samefile roles/myRole/role.json`, which
  lists nine paths to one file. IDENTITIES_JOINED asks for "a command
  per conversion". Here no command is needed: any alias opens the
  object, and one standard command lists every alias. N² converters
  become N symlinks.
- **Fan out with traced `xargs -P`.** `~/bin/gcloud-dump-org-iam`:
  `gcloud organizations list | xargs -P20 -rn1 sh -ec '... set -x;
  gcloud ... > "$org/iam-policy.json"'`. The parallel effects are traced
  per item, and each item's output is a file named by its ID.

---

## 4. prototype.chatfs (`~/repo/github.com/bukzor/prototype.chatfs`)

Authorship: 446 commits by Buck Evan, 2025-11-01 to 2026-10-12. The
design docs under `packages/chatfs-cli/design.kb/` are mostly
Claude-co-authored (18 of 21 commits carry a Claude trailer), so their
reasoning is agent prose. The "settled 2026-07-20, discussed with user"
decision records an owner ruling.

### Policies demonstrated

- **ONE_SURFACE, with the reason stated.**
  `design.kb/040-design.kb/driver-model.md:81-95`: stages call each other
  as subprocesses (`python -m chatfs.provider.….X`), never in-process,
  "deliberately (settled 2026-07-20, discussed with user, after a
  same-session attempt at the in-process conversion was reverted)". The
  reason: "forcing every leaf-to-leaf handoff through argv/stdio ...
  means the CLI-shaped calling convention stays *exercised* by the
  pipeline's own normal operation, not just theoretically available and
  silently rotting". This is the strongest statement of ONE_SURFACE's
  *motive* in the corpus. Exposure is kept honest by depending on it.
- **"The driver *is* the pipe"** (`driver-model.md:53`). The bare-noun
  driver `chatfs-provider-claude-index` runs `index browse | index
  splat` through `chatfs.shell.sh.pipe`, which traces the whole line
  `a | b` (`lib/chatfs/shell/sh.py`, `pipe`) and applies pipefail.
  Composing commands saves typing, not a process boundary.
- **Expose, run, print.** `lib/chatfs/shell/sh.py` was "adapted from
  ~/lib/pythonpath/bukzor/sh/io.py". It is the same xtrace-before-run
  pattern as tacos-gha, gated on `DEBUG`.
- **Naming.** `cli-command-shape.md:23`: the command's "kebab name equal
  to its module path" (`chatfs-provider-chatgpt-conversation-url-browse`
  is `chatfs.provider.chatgpt.conversation.url_browse`). Routing-only
  dispatchers forward argv untouched (`driver-model.md:70`: "Owning only
  the routing decision is what keeps it from being" a second copy of a
  leaf's contract). That is ONE_RULE_ONE_SOURCE applied to CLI contracts.
- **Kept debug intermediates.** `stdio-pipeline-shape.md:67`:
  orchestrators write the captured stream to a file that "is not
  consumed by any later stage. It exists so a half-broken run is
  inspectable", and so that a downstream stage can be rerun without
  recapturing.

### Contradiction with DATA_IO

`stdio-pipeline-shape.md:22,48`: "A script with one logical input and
one logical output uses stdin/stdout ... no file arguments", and "never
file paths to individual inputs". Paths are taken only for *targets*
(a directory holding several files), or as a required `--cache` root.
DATA_IO's "take paths as arguments" is therefore too coarse. chatfs's
rule is: one stream in and one out means stdio; several files means a
target directory argument; never a path to one input file.

---

## 5. Smaller supporting evidence

- **The owner keeps rebuilding the same `sh` library, and its refinements
  matter.**
  - tacos-gha `lib/sh` (2023), copied to dotfiles
    `lib/pythonpath/bukzor/sh/` (2026-07), and adapted again in chatfs.
  - `work-stuff/.../thread-leak-analysis-2025/lib/python/bukzor/sh.py:16,29`
    has `e()` (run, exit on failure) and `ex()` (the same, traced), named
    after `set -e` and `set -ex`.
  - dotfiles `lib/pythonpath/bukzor/xtrace.py:20,27` (2026) has
    `run(*argv)`, "xtrace + fork/exec. One operation per call", and
    `query(*argv)`, a "Read-only subprocess query (no xtrace; doesn't
    mutate state)".
  - The latest form traces **effects only**. Reads are silent, so the
    log is exactly the replayable effect script. (This hook fired live
    during this search: cloning into `clones/` printed
    `$ mv .git ...` and `$ ln -s ...` from git-localhost-store.)
- **`dotfiles/.claude/hooks/bash-preamble.py`** (2026-03-10, `a66e11c`).
  A PreToolUse hook rewrites every agent Bash call into
  `bash <<'MARKER'` with `PS4='+ $ '`, `set -euo pipefail`, `failglob`
  and `set -x`. "Expose and print" is imposed on an agent by mechanism,
  not by instruction: LIMITS_BY_MECHANISM applied to logging. The rules
  that go with it (`.claude/reference.kb/bash-conventions.md`): "the
  trace is the label", `: "note"` for comments that appear only in the
  trace, and `xargs -t` instead of loops so that the trace stays one
  line per item.
- **`bukzor-tools/packages/bukzor-tmpwatch`** (14 commits by Buck Evan,
  2026). The owner ruled "dry-run default, `-w/--write` to act"
  (`~/claude/homedir-archeology/claude-code-holistics/digests.kb/home--93a9af1f.md`).
  The `lib/bukzor_tmpwatch/cli.py:3-5` docstring (agent prose) gives the
  cost asymmetry: "previewing when you meant to act costs one re-run,
  acting when you meant to preview costs data". On a dry run it prints
  "nothing changed; --write to apply these N".
- **`~/claude/crostini-health/.../psi-oom-watch`** (agent-written). A
  daemon ships in `--dry-run` as its installed default, and its log of
  would-be kills is the evidence used to decide when to arm it.
  `todo.kb/apply-psi-guard.sh:65`: "two mechanisms for one switch is
  how" drift happens, which is ONE_RULE_ONE_SOURCE applied to a mode
  flag.
- **git-commit-staged** (`~/claude/git-commit--p` =
  `git-partial.prototyping`, 50 commits by Buck Evan).
  `git-commit-staged/src/files/main.rs:30`: "Stage working tree to temp
  index (same code path for dry-run and real)". The dry run performs the
  real work up to the irreversible step, then discards it
  (`exec.rs:235`).
- **`~/claude/bukzor-packaging` ADAPTER claim**
  (`claims.kb/bukzor-packaging.claims.kb/composition.kb/an-adapter-is-where-the-environment-leaks-in.md`).
  The owner, 2026-08-10: scripts have "a very thin 'main' function ...
  that adapts from a bona-fide function of the same name (as the
  script)". The agent-written corollary: "if the core can return a plan
  the adapter then executes, the split is real and `--dry-run` falls out
  for free; if the plan can only be discovered by executing it, there is
  no core".
- **dotfiles redo test harness** (`default.checked.do`,
  `default.tested.do`, `test.do`). Each check or test writes
  "a gitignored pass certificate" (`date -Iseconds`) as its target. The
  test result is a file in the build graph (STOPS_KEPT), and
  `redo X.tested` reruns one stage.
- **research.graphics `bin/phase=NNN-*`** (Buck Evan, 2025-10). Each phase
  script, traced (`PS4=$'\n$ '; set -x`), only *prepares* a
  `research/lang=X/phase=NNN/` directory with a symlinked CLAUDE.md and
  leaves launching the agent to the owner. `key=value` path segments
  recur here, in chatfs (`noun=`, `verb=`) and in measure2 (`q=`, `a=`):
  self-describing identifiers.

---

## Synthesis

### The recurring design

Since at least 2023, the owner has built systems the same way:

- Every step is a small command on PATH.
- A tiny `sh` library traces each subprocess as a copy-pasteable
  `PS4`-prefixed line, then runs it, so a program's log reads as a shell
  script.
- Data goes to stdout as JSON or JSON lines; logs and traces go to
  stderr.
- Composition happens in the most ordinary tool available (make whose
  recipes are scripts, redo, `xargs`, plain pipes), and drivers are
  themselves pipes of exposed commands.
- Vendor prose is converted to JSON once, at one adapter command.
- State is mirrored to disk, where `git grep`, `find` and `jq` become the
  query language.

Two refinements arrived in 2026. Preview became the default (sandbox
`| bash`, tmpwatch `--write`, psi-oom-watch), and the trace narrowed to
effects only (`xtrace.run` vs `query`, `show`).

### Best and worst supported policies

- **Best supported:** "expose, run, print" (all four top systems),
  ONE_SURFACE (tacos-gha, chatfs with a ruling), EFFECT_PREVIEW (four
  independent instances, two ruled by the owner), STRUCTURED_DATA and
  DATA_IO's stdout discipline, TEST_AT_SEAMS (fake binaries on PATH,
  real-PR specs).
- **Weakest:**
  - MINT_IDS_FIRST: no evidence found either way.
  - HELP_IS_DOC: only incidental (`usage()` heredocs, argparse); nothing
    deliberate.
  - ONE_RULE_ONE_SOURCE: stated in chatfs, but violated in the owner's
    best system (TF_LOCK_EHELD three times).
  - DATA_IO's "paths as arguments" and its 0/1/2 exit codes: both
    contradicted (chatfs uses stdio for single streams; tacos-gha uses
    exit 3 for "held").

### Proposed new or revised policies

- **PREVIEW_IS_DEFAULT** (revises EFFECT_PREVIEW): a command that writes,
  spends or launches does nothing by default. It either prints the exact
  script that would act (run with `| bash`), or reports and needs
  `--write` to act. The act is the preview, executed. *Evidence:*
  sandbox `create.md` `[!@bukzor]`; tmpwatch "dry-run default"
  `[!@bukzor]`; psi-oom-watch.
- **PLAN_IS_ATOMIC**: a command that prints a plan validates every input
  first, and on any failure prints no plan and exits 1, so a partial
  plan cannot be executed. *Evidence:*
  `create_test.py::it_reports_every_failed_path_and_prints_nothing`.
- **TRACE_EFFECTS** (sharpens "expose, run, print"): every effectful
  subprocess is printed as a copy-pasteable line (`shlex`-quoted, PS4
  prefix) on stderr before it runs. Reads are traced only at a higher
  verbosity, so the default log is the replayable script of effects.
  *Evidence:* `bukzor/xtrace.py` run/query; gcloud-data `show`; tacos
  `xtrace(level=)`.
- **SAME_NAME_WRAPPER** (refines VENDOR_INTERFACE): when CI or the
  orchestrator needs vendor settings the owner would not type, wrap
  under the vendor's own name and set them by environment, so the
  traced argv is the one the owner would type. *Evidence:*
  `tacos-gha/lib/ci/bin/terragrunt:3` and `lib/unix/super`.
- **PROSE_ADAPTER** (completes DATA_IO): where a vendor speaks only
  prose, one adapter command per vendor surface converts it to JSON;
  nothing else parses it. *Evidence:* `tacos-gha/lib/tf_lock/tf-lock-info`.
- **EXERCISED_SURFACE** (gives ONE_SURFACE its reason): internal stages
  hand off through argv and stdio even when an import would be cheaper,
  so the exposed surface is tested by normal operation. Importable cores
  exist for tests only. *Evidence:* chatfs `driver-model.md:81-95`
  (settled with the user).
- **ALIASES_ON_DISK** (an alternative to IDENTITIES_JOINED): where
  identities are many names for one object, store the object once under
  its minted ID and symlink each other name to it; a standard command
  lists all aliases. Where the system mints every name, use one string
  for all of them (EXACT_STRING) and need no join at all. *Evidence:*
  `gcloud-dump-project`, gcloud-data `README.md` (`find -follow
  -samefile`); sandbox `exact-string-equality.md`.
- **STDIO_OR_TARGET** (revises DATA_IO's path clause): one logical input
  and one logical output use stdin and stdout; a stage that reads or
  writes several files takes the directory (target) holding them; never
  a path to one input file. *Evidence:* chatfs
  `stdio-pipeline-shape.md:22,48`.
- **STOPS_KEPT via tee** (a mechanism for STOPS_KEPT): a value that must
  be both passed on and recorded goes through a tee filter that streams
  it to stdout and appends it to the record, keeping the chain linear.
  *Evidence:* `tacos-gha/lib/github_actions/set-output`; redo pass
  certificates.
