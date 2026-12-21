---
managed-by: Skill(llm-subtask)
status: done
---

# claude-idle-watch ignores idle compaction

A brief for one sub-agent, from the coordinator of the bukzor-tea agents
(the session `generalized-mvc-boss`), at the owner's word: "a subagent to
fix the false wakes". It stands alone: no `CLAUDE.md` here covers it.

## Problem Statement

`claude-idle-watch` (`packages/pypi/claude-code-archeology/lib/claude_code_archeology/idle_watch.py`,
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

2026-12-12, the sub-agent.

**Found.** The registry (`~/.claude/sessions/<pid>.json`) keeps nothing of a
compaction, but the transcript does: `statusUpdatedAt` after an idle
compaction equals the stamp of the transcript's `system/compact_boundary`
record to about 0.1 s (design-scorer 1797124750.535 against .000 in the
record; simple-f11n .197 against .086). After real work it equals the last
`system/turn_duration` to about 15 ms (measure-explainer .093 against .081).
So the last real work (assistant or user record that is not the
`isCompactSummary`, or a `turn_duration`) ends well before `statusUpdatedAt`
exactly when something other than work moved it. `away_summary` records come
during the wait and do not move `statusUpdatedAt`; they are not work.

**Changed** (commit c4ff724). `idle_watch.py`: for an idle session past its
threshold, read the transcript tail (found by `sessionId` under
`~/.claude/projects/*/`) for the last work stamp. If `statusUpdatedAt` is more
than 5 s later, the wait runs from that stamp (`Session.waiting_since`), and
it is what the key and the reported minutes use. The seen check is now
`Session.seen_in`: same name and status and time within 1 s, so the old keys
(seconds with ms, or integer ms) in `seen.json` still match, and a compacted
wait that was already reported stays reported. No transcript, no change.
`idle_watch_test.py` is new: fixtures in the shape of today's records.

**Replayed**, on the live registry and transcripts, with `seen.json` minus the
three keys added at 19:49-19:50 (the two false wakes and measure-explainer's
true one): `design-scorer` (waiting since 1797121451.613, its 18:24 report
already seen) and `simple-f11n` (1797121547.436, likewise) are not reported
again; `measure-explainer` is. That is a replay of the keys, not of the
clock. `seen.json` was only read.

**Doubtful.** A wait whose compaction came before its first report is now
reported at 30 minutes after the work, not after the compaction: right, but
earlier than the old watcher would. A busy-to-idle flip after more than 5 s
of non-work (a long hook, say) would date the wait earlier than the registry
does. Only `idle` is adjusted, not `shell` or `waiting`. The running copy
for the coordinator still has the old code in memory until restarted.
