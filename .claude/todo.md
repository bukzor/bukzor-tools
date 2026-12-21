# bukzor-tools

## bukzor-tmpwatch

Rulings the owner has not made. The first two were raised in the 2026-08-28..31
session, the rest in the 2026-09-01 simplifying pass; both are recorded in
`~/.claude/sessions.kb/penguin.kb/bukzor-tmpwatch-scratch-gc.md`.

- [ ] Should an unreadable root abort the sweep, or be skipped with a warning?
      Today one `PermissionError` ends the run across every root. Aborting is
      loud and never hides a problem; skipping keeps an unattended nightly job
      useful when a single directory goes bad. Raised three times, no ruling.
- [ ] Add a `--porcelain` flat-path output mode? The grouped report states the
      action and root once and indents the names, so reassembling a full path
      needs the root line. The previous one-full-path-per-line form was
      pipeline-shaped. Offered, not ruled on.
- [ ] Veto check, agent-authored and already landed (2026-09-01): the seven
      `DEFAULT_*` constants moved out of `config.py` into `config_test.py`.
      The code holds no defaults by design -- a setting with no file is an
      error, never a guess -- so a defaults table in the shipped module
      contradicted its own docstring. The drift test survives, but now pins
      the templates to the tests rather than to the code, which amends the
      wording this session recorded for a future `bukzor-confdir` spec.
      One commit to revert.

Simplifications found in the same pass and deliberately left in place. Each is
a subtraction the owner may or may not want; none is a defect.

- [ ] Drop `read_values`' `MissingSettings` guard? Unreachable through
      `load_config`, which validates every file first; only a TOCTOU race
      reaches it. Removing it swaps a named error for `FileNotFoundError`.
- [ ] Drop `expand_keep`'s laziness? Three lines so that a host without
      `/proc/stat` stays configurable -- a host that cannot run this
      systemd-timer tool at all. The weakest surviving mechanism.
- [ ] Drop `DescribeIsRendezvous` and `DescribeHasRecentWrite`, 8 tests?
      Both helpers are fully covered through `idle_entries` and the
      acceptance tests. Kept because they localize a failure to the helper,
      which an acceptance failure cannot.
- [ ] `cli_test.py`'s `CONFIG = replace(DEFAULTS, quarantine_dir=...)` is a
      no-op: `DEFAULTS` already holds that value, so the `replace` reads as
      an override that overrides nothing. Cosmetic.
- [ ] Is `entry_count` worth its cost? It walks a whole batch with `rglob`
      just to print `(N entries)`, against a quarantine last measured at
      3.8G. A feature question, not a simplification.

## claude-code-archeology

- [ ] [todo.kb/2026-09-11-000-session-re-entry-tooling-as-jsonl-streams.md](todo.kb/2026-09-11-000-session-re-entry-tooling-as-jsonl-streams.md)
      -- five jsonl emitters plus jq views replace four transcript decoders
      and two task listers; parts enumerated in the sibling `.kb/`
  - [x] Records stream: `claude-jsonl-records` (`80f5051`)
  - [ ] `claude-jq` wrapper and `sessions.jq`, built together since the
        wrapper needs a view to run (`commands.kb/claude-jq.md`,
        `stages.kb/session-reduction.md`; about 1.5 h)
  - [ ] Inventory view over the sessions stream (about 1 h)
  - [ ] Owner rulings in `open-questions.kb/`: entry command, contracts
        home, envelope shape, caching, uuid citation. None blocks the two
        items above
  - [ ] `llm-sessions uncovered` (about 0.5 h)
  - [ ] `git-fleet` and checkbox extraction, then the two `~/bin` task
        listers read them (about 3 h)
  - [ ] Cleanup: retire the duplicate decoders and recency rule, swap the
        survey's prune list for an `rg` ignore file, time humanizer, and
        try the live `claude --print` feed through the decoder
- [ ] `claude-inventory` can't answer "which sessions did the crash kill,
      and which are worth resuming" -- the 2026-09-23 tmux-crash triage
      (session `452afeb3`) needed an ad-hoc script for three things it lacks
      (`2026-05-19--task-archeology/trash/crash-triage-2026-09-23.py`):
  - [ ] Mark live sessions: `~/.claude/sessions/<pid>.json` maps a pid to a
        `sessionId`, and `/proc/<pid>` says whether it still runs. Without
        this, `--sh` hands back already-resumed sessions as resume commands.
  - [ ] Show resume cost: context at the tip, i.e. the last assistant
        record's `input_tokens` + both `cache_*_input_tokens` on the tip
        chain. It ranged 26k-465k across that one cohort.
  - [ ] Flag an unanswered tip (the last genuine user prompt has no reply),
        filtering task notifications and peer messages. Two of the 26 dead
        sessions held one; neither showed in the label column.
- [ ] `claude-jsonl-display` as an exact record, compact without loss
      (owner's frame, 2026-12-13 session `jsonl-display-types`: the log's
      utility is a frozen, repeatable record of what happened; nothing the
      agent saw may be truncated or summarized away):
  - [x] Line-run back-references (`display.LineRunDedup`): a run of >=10
        body lines identical to a run printed earlier becomes one gutter line,
        `┊≡ [412.3] L12-49` (lines counted from the section header as 0;
        the sketched `38 lines =` count dropped as implied by the range),
        pointing only at literal lines (no second hop). Reference log:
        2,137k → 1,626k chars/4 tokens in 523 references; `display_test.expand`
        resolves them back to the full log byte-for-byte. The minimum was 5
        (1,598k, 1,088 references) until a readability spot check: half the
        references covered under 10 lines, each a hop for little saving.
        > [!DRAFT] 2026-12-13, 0e6648fc, vetoable: line numbers count every
        > printed line after the header (tool-call field lines included, so
        > no per-field address); a run is referenced only if its text is
        > over twice the reference line's length (digit-heavy reference
        > lines cost about twice the tokens per character); among equally
        > long matches the most recent print wins.
  - [x] Exactness pass (2026-12-15, session 665fd2c4): tree attachments print
        their fields, then the record's `rendered` text (what the model read)
        as the body; a field repeating whole lines of it prints as
        `content: !sent L4-57` / `addedLines: !sent-lines L5-22`. Tool inputs
        go through `render_tree` (string "true" vs boolean true; one-line
        values on the key line). Results name their call by `tool_use_id`:
        `Tool Result ✓ ← [2.1]`. Owner approved each; three logs net
        -1.5%/+1.0%/+1.4% chars.
        > [!DRAFT] 2026-12-15, 665fd2c4, vetoable: YAML tags rather than the
        > owner's sketched `⊂ L4-34` (owner asked for valid YAML, distinct
        > meta-text; a tag is both, and resolvable on read-back); `L` numbers
        > count from 1 within the sent text; tags only for multi-line strings
        > and lists of 2+ one-line strings; a `---` line splits fields from
        > sent text in a box, while a note keeps fields on its header line;
        > a result whose call this log never showed names the raw
        > `tool_use_id`; `bash_output_audience_note` registered alongside the
        > approved `batching_reminder_sent`, since only a registered type
        > shows its sent text.
  - [ ] `rendered` is still ignored by the dedicated formatters
        (`edited_text_file`, `queued_command`, `file`, `nested_memory`): they
        print their own field (`snippet`, `prompt`, ...) as the body, not what
        was sent. `file` and `queued_command` can carry 2 `rendered` items.
        Measured 2026-12-15 (200 transcripts): deleting the four formatters
        would send them down the tree path. The big field is whole lines of
        the sent text in every `nested_memory`, `queued_command` and non-empty
        `edited_text_file` record (so `!sent` points at it). It never is for
        `file`, whose sent text is line-numbered, so its content would print
        twice (~530k chars, ~0.75% of the corpus).
  - [x] Other attachments (2026-12-15): an unregistered type takes the tree
        layout, labeled `other <type>`, without the record envelope.
        > [!@bukzor] 2026-12-15: call it "other attachments": `attachment/`
        > means it's not entirely unknown.
        > [!DRAFT] 2026-12-15, 665fd2c4, vetoable: the label text `other
        > <type>`; the registered list kept, to flag new types for review.
        > In transcripts since 2026-09: `read_truncation_notice` (30),
        > `total_tokens_reminder` (14), `thinking_stripped` (9),
        > `fork_briefing`, `at_mention_reference`, `critical_system_reminder`.
  - [ ] `prompt_snapshot` prints each tool's description twice
        (`description` == `schema.description`): 26k chars, 12% of a small
        log. A YAML anchor/alias keeps it exact.
  - [x] Timestamps (2026-12-15): `MinuteStamps` puts a line before the first
        shown record of each new minute, any record kind. In 200 transcripts
        that is 4,097 stamps (~0.1% of tokens), versus 1,344 for USER headers
        only and 58,021 for every record.
        > [!@bukzor] 2026-12-15: ISO format(s); the full date on the first
        > stamp and when the day changes, the time alone otherwise. "local
        > time each new minute would be nice."
        > [!DRAFT] 2026-12-15, 665fd2c4, vetoable: a line of its own,
        > `@ 2026-12-15T10:43:10-06:00` then `@ 10:44:20`, rather than inside
        > each formatter's header; seconds kept, fractions dropped.
  - [ ] Smaller, measured 2026-12-15: the session-start attachments (~1,000
        lines between `[1] USER` and the first reply) folded under one header;
        `▸ Snapshot` lines lack a `[N]` label; silent records leave label gaps
        (8.10 → 8.14) that read as elisions.
  - [ ] Markdown output (owner's proposal, 2026-12-15; discussed with
        examples, not ruled): `> [!USER]` callouts for user messages (terse,
        so the per-line `> ` costs little), agent prose unquoted, fences for
        the rest. Fences replace per-line gutters: 8,178 gutter lines → ~900
        fence lines in a 492k-char log, ~6% of tokens. Needs: fences longer
        than any backtick run inside; reserved line shapes (`### [N`,
        `> [!USER]`, `- [N`, `≡ [`) with agent prose fenced when it contains
        one; one-line notes as list items (plain lines merge into one
        paragraph); back-references close and reopen the fence. GitHub shows
        an unknown callout type literally.
  - [ ] `┊≡` is unforgeable only inside gutters: `format_note` prints
        multi-line text (e.g. `system/informational` content) with its later
        lines bare at column 0, where text can mimic a reference or a
        header. Gutter those continuation lines.
  - [ ] A body that mostly repeats one earlier print of the same thing (a
        file re-read or re-`cat` after edits) prints as a diff from that one
        print, not as back-references. Literal-only references turn a file
        printed many times into a patchwork: the reference log's `[100.25]`
        `cat` of `kernel-to-tea-bridge.md` is 15 references into 5 sections
        across 96 turns. Open: how to pick "the same thing" (path? best
        overlap?), and a diff notation that stays exact and gutter-marked like
        `┊≡`. Subsumes the snapshot-diff item below if snapshots ever print
        file contents.
  - [ ] Compaction summaries in their own box style, not USER, with the
        boundary's metadata in its header; shown in full (their omissions
        and errors shape everything after)
  - [ ] Hook events identical to the first of their `hookName` (ignoring
        duration and ids) elided; the first says so
  - [ ] File-history snapshots as a diff from the previous one (client-only:
        never sent to the model)
  - [ ] A queued input's delivery points back to its `▸ Queued` arrival
- [ ] `git-localhost-store-install`: skip `git config --global init.templateDir` when it already resolves to its template. Today it always writes an absolute path, which rewrites the shared dotfiles `.gitconfig`'s `~/...` value (found 2026-11-18, dotfiles reunify unit 005, Open Question 3; worked around with `GIT_CONFIG_GLOBAL=` a scratch file).
- [ ] JSON narrowing comes in two flavors: `session.py`'s tolerant
      `as_str`/`as_record`/`as_list` (value or None) and `display.py`'s
      asserting `req_record`/`req_list`/`req_str`/`req_number`. Move the
      `req_*` beside the `as_*` in `session.py`? (raised by the
      `jsonl-display-types` session, 2026-12-13)

## bkz libraries

- [ ] [todo.kb/2026-12-15-000-bkz-libraries--make-the-design-rules-the-shortest-path.md](todo.kb/2026-12-15-000-bkz-libraries--make-the-design-rules-the-shortest-path.md)
      -- `bkz.*` namespace dists so code that follows
      `~/.claude/design-rules.kb/` is the shortest code to write

## upstream-replies

- [ ] Watch GitHub Discussions. `upstream-replies add
      https://github.com/orgs/community/discussions/214979` fails with
      "unsupported issue URL". GraphQL `resource(url:)` cannot resolve a
      Discussion, and an org discussion's URL does not name the repository
      that holds it (`community/community` here), so the URL needs a
      resolution step before `repos/O/R/discussions/N`'s `updated_at` can be
      read. Check that a new comment moves `updated_at`. Raised 2026-12-07
      by the session `pyright-gap-report`.

## PSGalleryWorkspace

- [ ] Commands by name on Windows: one user `PSModulePath` entry for
      `<checkout>\packages\psgallery`, kept as an intent.d registry leg.
      Deferred 2026-12-21 (agent standing, vetoable): no consumer needs a
      name yet, since stubs import by checkout path; and the costs are
      standing ones -- every PowerShell session's module lookup reads the
      `\\wsl.localhost` share (starting a stopped WSL, or stalling), and
      Windows PowerShell stops adding its default user module path unless
      the leg lists it. Do it when a Windows-side caller wants a module by
      name. Plan: `~/.claude/plans/6701dad8-a6b2-4e95-b824-0eb88d6e4bdb-drafts/bukzor-tools-psgallery.md`,
      increment 6.
- [ ] Publish to the PowerShell Gallery? Not now (agent standing, 2026-12-21); the same
      plan's increment 9 is the recipe if that changes.
