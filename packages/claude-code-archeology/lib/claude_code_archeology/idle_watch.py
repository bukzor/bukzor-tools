"""Exit when an agent under REPO has sat idle, waiting or in shell too long.

Reads Claude Code's live-session registry (~/.claude/sessions/*.json): each
entry has a name, cwd, status and statusUpdatedAt. A (name, status, since)
seen before is not reported again, so one long wait wakes the caller once.

usage: claude-idle-watch REPO SEEN_JSON [--exclude NAME ...] [--prime]
  --prime  mark every current state seen and exit (after a manual review)
"""

import argparse
import json
import time
from dataclasses import dataclass
from pathlib import Path

THRESHOLD_S = {"waiting": 3 * 60, "idle": 30 * 60, "shell": 30 * 60}
POLL_S = 60
REGISTRY = Path("~/.claude/sessions").expanduser()


@dataclass(frozen=True)
class Session:
    name: str
    cwd: str
    status: str
    since: float  # seconds since the epoch, when the status last changed
    pid: int
    proc_start: str
    tmux: str

    @property
    def key(self) -> str:
        return f"{self.name}:{self.status}:{self.since}"

    def alive(self) -> bool:
        """Same pid *and* same start tick: pids get reused after a reboot."""
        try:
            stat = Path(f"/proc/{self.pid}/stat").read_text()
        except OSError:
            return False
        return stat.rsplit(")", 1)[1].split()[19] == self.proc_start


def parse(raw: dict[str, object]) -> Session:
    return Session(
        name=str(raw.get("name", "")),
        cwd=str(raw.get("cwd", "")),
        status=str(raw.get("status", "")),
        since=float(str(raw.get("statusUpdatedAt", 0))) / 1000,
        pid=int(str(raw.get("pid", 0))),
        proc_start=str(raw.get("procStart", "")),
        tmux=str(raw.get("tmux", "")),
    )


def sessions(repo: str, exclude: set[str]) -> list[Session]:
    found: list[Session] = []
    for f in REGISTRY.glob("*.json"):
        try:
            raw: dict[str, object] = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        s = parse(raw)
        if s.cwd.startswith(repo) and s.name not in exclude and s.alive():
            found.append(s)
    return found


def main() -> None:
    p = argparse.ArgumentParser()
    _ = p.add_argument("repo")
    _ = p.add_argument("seen")
    _ = p.add_argument("--exclude", nargs="*", default=[])
    _ = p.add_argument("--prime", action="store_true")
    a = p.parse_args()
    repo = str(a.repo)
    seen_path = Path(str(a.seen))
    exclude = {str(n) for n in a.exclude}
    prime = bool(a.prime)
    seen: set[str] = set()
    if seen_path.exists():
        seen = {str(k) for k in json.loads(seen_path.read_text())}
    while True:
        now = time.time()
        hits = [
            s
            for s in sessions(repo, exclude)
            if prime
            or (
                s.status in THRESHOLD_S
                and now - s.since >= THRESHOLD_S[s.status]
                and s.key not in seen
            )
        ]
        if hits:
            for s in hits:
                seen.add(s.key)
                if not prime:
                    mins = int((now - s.since) / 60)
                    print(f"{s.name}\t{s.status}\t{mins}m\t{s.tmux}")
            _ = seen_path.write_text(json.dumps(sorted(seen)))
            return
        if prime:
            return
        time.sleep(POLL_S)


if __name__ == "__main__":
    main()
