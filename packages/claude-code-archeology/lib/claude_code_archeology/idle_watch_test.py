"""An idle compaction is not work: replay of 2026-12-12's three sessions.

The fixtures keep the shape (not the content) of what the registry and the
transcripts held: the registry's statusUpdatedAt follows a turn's end by tens
of ms, and a compaction moves it to the compact_boundary record.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from . import idle_watch
from .idle_watch import Session, transcript_work_end


def iso(t: float) -> str:
    return datetime.fromtimestamp(t, UTC).isoformat()


def rec(t: float, kind: str, **kw: object) -> str:
    return json.dumps({"timestamp": iso(t), "type": kind, **kw})


TURN_END = 1797121451.636  # design-scorer's last turn_duration
COMPACTED = 1797124750.535  # the registry's time after its idle compaction
EXPLAINER_END = 1797118447.081  # measure-explainer's, with no compaction since


@pytest.fixture
def projects(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    d = tmp_path / "slug"
    d.mkdir()
    monkeypatch.setattr(idle_watch, "PROJECTS", tmp_path)
    _ = (d / "scorer.jsonl").write_text(
        "\n".join(
            [
                rec(TURN_END - 3, "assistant"),
                rec(TURN_END, "system", subtype="turn_duration"),
                rec(TURN_END + 180, "system", subtype="away_summary"),
                rec(COMPACTED - 0.1, "system", subtype="compact_boundary"),
                rec(COMPACTED - 0.1, "user", isCompactSummary=True),
                rec(COMPACTED - 0.1, "attachment"),
            ]
        )
    )
    _ = (d / "explainer.jsonl").write_text(
        "\n".join(
            [
                rec(EXPLAINER_END - 5, "assistant"),
                rec(EXPLAINER_END, "system", subtype="turn_duration"),
                rec(EXPLAINER_END + 180, "system", subtype="away_summary"),
            ]
        )
    )
    return d


def idle(name: str, since: float, session_id: str) -> Session:
    return Session(
        name,
        "/r",
        "idle",
        since,
        1,
        "",
        "",
        session_id,
        transcript_work_end(session_id),
    )


class DescribeIdleCompaction:
    def it_dates_a_compacted_wait_from_the_last_work(self, projects: Path):
        s = idle("design-scorer", COMPACTED, "scorer")
        assert s.waiting_since == pytest.approx(TURN_END, abs=0.001)

    def it_keeps_the_registry_time_when_nothing_compacted(self, projects: Path):
        s = idle("measure-explainer", EXPLAINER_END + 0.012, "explainer")
        assert s.waiting_since == EXPLAINER_END + 0.012

    def it_does_not_report_a_wait_already_reported(self, projects: Path):
        seen = {"design-scorer:idle:1797121451.636"}
        assert idle("design-scorer", COMPACTED, "scorer").seen_in(seen)

    def it_reports_a_wait_not_yet_reported(self, projects: Path):
        s = idle("measure-explainer", EXPLAINER_END + 0.012, "explainer")
        assert not s.seen_in({"design-scorer:idle:1797121451.636"})

    def it_has_no_work_end_without_a_transcript(self, projects: Path):
        assert transcript_work_end("nope") is None
