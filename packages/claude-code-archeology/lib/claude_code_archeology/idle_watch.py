"""Exit when an agent under REPO has sat idle, waiting or in shell too long.

Reads Claude Code's live-session registry (~/.claude/sessions/*.json): each
entry has a name, cwd, status and statusUpdatedAt. A (name, status, since)
seen before is not reported again, so one long wait wakes the caller once.

An idle session is compacted before its prompt cache expires. That flips it
busy and back to idle, moving statusUpdatedAt to the compact_boundary record,
though nothing was done. So an idle wait runs from the end of the last real
work in the session's transcript (an assistant or user record, or a
turn_duration), when the registry's time is later than that.

usage: claude-idle-watch REPO SEEN_JSON [--exclude NAME ...] [--prime]
  --prime  mark every current state seen and exit (after a manual review)
"""

import argparse
import json
import time
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from .session import Record, as_list, as_record, loads

THRESHOLD_S = {"waiting": 3 * 60, "idle": 30 * 60, "shell": 30 * 60}
POLL_S = 60
REGISTRY = Path("~/.claude/sessions").expanduser()
PROJECTS = Path("~/.claude/projects").expanduser()
SLACK_S = 5  # registry and transcript stamp one turn's end tens of ms apart


@dataclass(frozen=True)
class Session:
    name: str
    cwd: str
    status: str
    since: float  # seconds since the epoch, when the status last changed
    pid: int
    proc_start: str
    tmux: str
    session_id: str = ""
    work_end: float | None = None  # end of the last real work, from the transcript

    @property
    def waiting_since(self) -> float:
        """When the wait began: `since`, unless only compaction moved it."""
        if self.work_end is not None and self.since - self.work_end > SLACK_S:
            return self.work_end
        return self.since

    @property
    def key(self) -> str:
        return f"{self.name}:{self.status}:{self.waiting_since}"

    def seen_in(self, seen: set[str]) -> bool:
        """Was this wait reported? Matches a key's name, status and time to 1s.

        >>> s = Session("a", "/", "idle", 1.8e9, 1, "", "")
        >>> s.seen_in({"a:idle:1800000000.5"}), s.seen_in({"a:idle:1800000000000"})
        (True, True)
        >>> s.seen_in({"a:idle:1700000000.0"}), s.seen_in({"b:idle:1800000000.0"})
        (False, False)
        """
        head = f"{self.name}:{self.status}:"
        for k in seen:
            if k.startswith(head):
                t = float(k[len(head) :])
                t = t / 1000 if t > 1e11 else t
                if abs(t - self.waiting_since) < 1:
                    return True
        return False

    def alive(self) -> bool:
        """Same pid *and* same start tick: pids get reused after a reboot."""
        try:
            stat = Path(f"/proc/{self.pid}/stat").read_text()
        except OSError:
            return False
        return stat.rsplit(")", 1)[1].split()[19] == self.proc_start


def parse(raw: Record) -> Session:
    return Session(
        name=str(raw.get("name", "")),
        cwd=str(raw.get("cwd", "")),
        status=str(raw.get("status", "")),
        since=float(str(raw.get("statusUpdatedAt", 0))) / 1000,
        pid=int(str(raw.get("pid", 0))),
        proc_start=str(raw.get("procStart", "")),
        tmux=str(raw.get("tmux", "")),
        session_id=str(raw.get("sessionId", "")),
    )


def work_end(lines: list[str]) -> float | None:
    """The stamp of the last record of real work among transcript lines.

    Real work is an assistant or user record (but not the summary a
    compaction injects) or a turn_duration. Compaction, away summaries and
    attachments are not.

    >>> import json
    >>> def rec(ts: str, **kw: object) -> str:
    ...     return json.dumps({"timestamp": ts, **kw})
    >>> work_end([
    ...     rec("1970-01-01T00:01:40.000Z", type="assistant"),
    ...     rec("1970-01-01T00:03:20.000Z", type="system", subtype="compact_boundary"),
    ...     rec("1970-01-01T00:03:20.000Z", type="user", isCompactSummary=True),
    ... ])
    100.0
    >>> work_end([rec("1970-01-01T00:03:20.000Z", type="system", subtype="away_summary")])
    """
    for line in reversed(lines):
        try:
            r = as_record(loads(line))
        except ValueError:
            continue
        if r is None:
            continue
        kind = r.get("type")
        if not (
            kind in ("assistant", "user")
            and not r.get("isCompactSummary")
            or kind == "system"
            and r.get("subtype") == "turn_duration"
        ):
            continue
        try:
            return datetime.fromisoformat(str(r["timestamp"])).timestamp()
        except (KeyError, ValueError):
            continue
    return None


def transcript_work_end(session_id: str) -> float | None:
    """work_end of a session's transcript, reading only as much tail as needed."""
    if not session_id:
        return None
    for f in PROJECTS.glob(f"*/{session_id}.jsonl"):
        try:
            with f.open("rb") as fh:
                size = fh.seek(0, 2)
                n = 1 << 18
                while True:
                    start = max(0, size - n)
                    _ = fh.seek(start)
                    lines = fh.read().decode(errors="replace").splitlines()
                    if start:
                        lines = lines[1:]  # first line is cut
                    found = work_end(lines)
                    if found is not None or not start:
                        return found
                    n *= 4
        except OSError:
            continue
    return None


def sessions(repo: str, exclude: set[str]) -> list[Session]:
    found: list[Session] = []
    for f in REGISTRY.glob("*.json"):
        try:
            raw = as_record(loads(f.read_text()))
        except (OSError, ValueError):
            continue
        if raw is None:
            continue
        s = parse(raw)
        if s.cwd.startswith(repo) and s.name not in exclude and s.alive():
            if s.status == "idle" and time.time() - s.since >= THRESHOLD_S["idle"]:
                s = replace(s, work_end=transcript_work_end(s.session_id))
            found.append(s)
    return found


class Args(argparse.Namespace):
    repo: str = ""
    seen: str = ""
    exclude: list[str] = []
    prime: bool = False


def main() -> None:
    p = argparse.ArgumentParser()
    _ = p.add_argument("repo")
    _ = p.add_argument("seen")
    _ = p.add_argument("--exclude", nargs="*", default=[])
    _ = p.add_argument("--prime", action="store_true")
    a = p.parse_args(namespace=Args())
    repo = a.repo
    seen_path = Path(a.seen)
    exclude = set(a.exclude)
    prime = a.prime
    seen: set[str] = set()
    if seen_path.exists():
        loaded = as_list(loads(seen_path.read_text()))
        assert loaded is not None, seen_path
        seen = {str(k) for k in loaded}
    while True:
        now = time.time()
        hits = [
            s
            for s in sessions(repo, exclude)
            if prime
            or (
                s.status in THRESHOLD_S
                and now - s.since >= THRESHOLD_S[s.status]
                and not s.seen_in(seen)
                and now - s.waiting_since >= THRESHOLD_S[s.status]
            )
        ]
        if hits:
            for s in hits:
                seen.add(s.key)
                if not prime:
                    mins = int((now - s.waiting_since) / 60)
                    print(f"{s.name}\t{s.status}\t{mins}m\t{s.tmux}")
            _ = seen_path.write_text(json.dumps(sorted(seen)))
            return
        if prime:
            return
        time.sleep(POLL_S)


if __name__ == "__main__":
    main()
