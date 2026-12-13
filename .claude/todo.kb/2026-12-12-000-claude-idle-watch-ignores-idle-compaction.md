---
managed-by: Skill(llm-subtask)
status: not-started
---

# claude-idle-watch ignores idle compaction

A brief for one sub-agent, from the coordinator of the bukzor-tea agents
(the session `generalized-mvc-boss`), at the owner's word: "a subagent to
fix the false wakes". It stands alone: no `CLAUDE.md` here covers it.

## Problem Statement

`claude-idle-watch` (`packages/claude-code-archeology/lib/claude_code_archeology/idle_watch.py`,
its docstring says what it does) reports an agent that has sat idle 30
minutes, keyed by name, status and `statusUpdatedAt`. Claude Code compacts
an idle session before its prompt cache expires ("Compacted while idle,
before the prompt cache expired" in the pane). That flips the session busy
and back to idle with a new `statusUpdatedAt`, so 30 minutes later the
watcher reports the same unchanged wait again. Each false report wakes the
coordinator for nothing.

Evidence, 2026-12-12 (`-06:00`): `design-scorer` (pid 20952) reported at
19:49 and `simple-f11n` (pid 459) at 19:50, both idle since about 18:25
with nothing done in between but an idle compaction. A true report to
keep: the session registered as `measure-explainer` (pid 13474), reported
at 17:31 after real work and then 30 idle minutes.

## Proposed Solution

Find what an idle compaction leaves that real work does not (in
`~/.claude/sessions/<pid>.json`, or in the session's transcript under
`~/.claude/projects/`: load `Skill(claude-code-archeology)` before parsing
one). Then make a wait survive it: its clock runs from the start of the
last idle stretch that held real work, and an interval holding only an
idle compaction doesn't restart it. If no reliable signal exists, stop
and report what you found instead of guessing.

## Success Criteria

- [ ] Replayed on today's three sessions, the fixed watcher reports
      `measure-explainer`'s wait and neither false wake. Show how you
      replayed it.
- [ ] The rule is covered by a doctest or a test in the package. Make a
      fixture from what you found; don't depend on live files.
- [ ] Committed in this repository with `git commit-files PATHS -- -m MSG`,
      ending `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`,
      and its pre-commit hooks pass (pyright strict among them). Never
      push. Never `git stash`. If a hook's pytest fails because TMPDIR sits
      inside the home-directory work tree, run it with
      `TMPDIR=/run/user/1000/pytest-outside-git`.

## Notes

- The installed `claude-idle-watch` is an editable install, so a change
  takes effect on its next run. One copy is running now for the
  coordinator: leave it, and leave `trash/idle-watch/seen.json` under the
  bukzor-tea repository untouched (read it if useful).
- Read-only everywhere but this package and this file.
- When done, set `status: done` and write below what you found, what
  you changed (commit hash) and anything doubtful. Reply with this file's path.

## Record
