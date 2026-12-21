# TODOs

- [ ] Record each store's worktree in the store's own config:
      `[localhost-store] worktree = /path` (owner agreed 2026-12-16).
      Not `core.worktree`, which git would obey, breaking moved
      worktrees. `relocate.sh` writes it on relocate and recover, and
      refreshes it on every hook run past `[ -L .git ]` when it
      differs. That also gives the rename item below its detection
      point. A recorded path that no longer leads back is evidence,
      not proof of death: `mv` and bukzor-tmpwatch move worktrees
      without firing hooks.
- [ ] `git-localhost-store-scan`: the reverse index, store -> the
      worktrees pointing at it (`.git` symlinks, and linked-worktree
      `.git` files), over every filesystem holding the user's files.
      Report by default; `--write` backfills the key above where
      exactly one worktree points in, and reports, never writes, where
      several do (copies). The store prune in
      `~/.claude/sessions.kb/penguin.kb/prune-orphans-from-git-localhost-store.md`
      consumes the same scan, plus the alternates closure: a store
      that a surviving store borrows objects from survives.
- [ ] Renaming a workdir silently orphans its store name. `relocate.sh`
      exits at `[ -L .git ]` before `$STORE` is ever compared to
      `readlink .git`, so after an `mv` the symlink still points at the
      old encoded name and no run ever notices. Functionally harmless --
      the absolute symlink stays valid -- but the store name becomes a
      lie, which is the one thing a path-encoded store is for. Hit live
      2026-08-10 renaming `~/claude/bukzor-packaging.kb` ->
      `bukzor-packaging`; fixed by hand (`mv` the store, re-`ln -s`).
      Options: report the mismatch and exit non-zero (matches "don't
      quietly accommodate unknown states"), or detect and re-point. Note
      a rename is indistinguishable from a *copy* until you look, so
      auto-repair could steal a live store.
- [ ] No test covers the `post-index-change` deferral -- the one branch
      where `relocate.sh` must *not* adopt an existing store. Everything
      around it is tested; this is the branch whose failure corrupts an
      in-flight commit.
- [ ] No shellcheck hook in `bukzor-tools/.pre-commit-config.yaml`.
      `relocate.sh` and `hook.sh` are checked by hand.
- [ ] Check whether `docs/dev/testing.kb/recovery-after-deletion.md`
      still pulls its weight next to `reclone-after-workdir-deletion.md`
      -- names are close enough to invite confusion. (2026-07-12
      read-through: they cover distinct entry points -- explicit adopt of
      a ref-less `.git` vs. clone-with-refs merge -- so likely keep both,
      maybe rename.)
- [ ] Relocating a repo that has submodules breaks them. A submodule's
      `core.worktree`, in `.git/modules/<name>/config`, is relative to the
      real git dir, so it no longer resolves once `.git` is a symlink into
      the store: every git command in the submodule dies with `cannot chdir`.
      Hit live 2026-12-21, when `~/.git` became a store symlink at 14:49 and
      `~/.claude/sessions.kb` stopped working (which command triggered it was
      not traced). Fixed there by making that one path absolute. Any other
      submodule in a relocated repo is exposed. Options: rewrite the paths on
      relocate, or refuse to relocate while `.git/modules` exists.
