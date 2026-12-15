# CLI policies to search prior art for

[!DRAFT] agent-authored 2026-12-15, vetoable. Back-derived in a chat
from proposals for measure2 (`measure2/` in this repo), then smoothed.
These are hypotheses about what the owner (GitHub `bukzor`) values. The
search is for the owner's own past work that shows them, or does better.

## Goals they serve

- EXPOSURE (owner's words): "the maximum amount of the system is exposed
  to me at the commandline as useful (or runnable, at least) commands".
- STRUCTURED_DATA (owner's): data trends toward well-factored structured
  data that `jq` can query; prose is acceptable where a problem is
  underdefined.
- THREE_COSTS (owner's): the owner's time, then model quota, are the costs.
- OWNER_PARITY (derived): anything the system does on the owner's behalf,
  the owner can repeat by hand, as the same act (same argv, stdin, env, cwd).

## The policies

- ONE_SURFACE: programs are built by chaining the commands they expose;
  an orchestrator takes each step by the command the owner would run.
- CUT_AT_SEAMS: a command boundary at every seam: a process boundary, a
  file handoff, or a point where the owner may rule.
- EXPOSURE_COSTS_LITTLE: a command over logic that already exists is
  cheap exposure; one needing new logic is a feature, weighed as such.
- DATA_IO: commands emit JSON lines, take paths as arguments, exit 0 ok /
  1 stop or finding / 2 usage; no consumer parses prose.
- STOPS_ARE_DATA: a stop or branch decision is a value carried in the
  output, so a chain of commands stays linear.
- STOPS_KEPT: every stop is also written where the record keeps it, so a
  consumer that loses stdout loses nothing.
- EFFECT_PREVIEW: every command that writes, spends or launches has a form
  that prints exactly what it would do (the command line), and does nothing.
- MINT_IDS_FIRST: the party that starts a thing names it before starting it.
- IDENTITIES_JOINED: every identifier the system mints converts to every
  other by command.
- LIMITS_BY_MECHANISM: limits on a launched party (sees, writes, spends,
  runs how long) are set by its launch and enforced by mechanism;
  instructions only restate them.
- ONE_RULE_ONE_SOURCE: a rule both stated and enforced, or computed by
  more than one consumer, has one implementation that all read.
- VENDOR_INTERFACE: call the vendor's machine interface directly; wrap only
  for policy the project owns, or once duplication is seen.
- HELP_IS_DOC: `--help` is the documentation, from the docstring, with no
  side effects.
- TEST_AT_SEAMS: tests run the commands themselves on data fixtures, each
  stage alone by its input and output.

Also of interest, named by the owner: systems that **expose, run, and
print** CLI commands -- e.g. a program that echoes each command before
running it, so its log is a replayable script.
