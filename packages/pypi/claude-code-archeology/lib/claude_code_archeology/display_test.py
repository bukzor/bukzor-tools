"""The rendered log is a record: what it shows must be exactly what was sent."""

import re
from datetime import timedelta, timezone
from typing import cast

import yaml
from yaml.constructor import BaseConstructor

from .display import (
    Color,
    LineRunDedup,
    MinuteStamps,
    State,
    Text,
    format_attachment,
    format_boxed_message,
    format_item,
    format_tool_use,
    render,
    render_tree,
)
from .session import JsonValue

TRICKY: list[JsonValue] = [
    "plain words",
    "",
    " padded ",
    "true",
    "yes",
    "Off",
    "null",
    "1",
    "1e5",
    "key: value",
    "- dash",
    "# hash",
    "a # comment?",
    "|",
    "|-",
    ">",
    "{x}",
    "'quoted'",
    '"double"',
    "*alias",
    "&anchor",
    "~",
    "@at",
    "%pct",
    "!tag",
    "tab\there",
    "emoji 🤖 and — dash",
    "line\u2028separator",
    "del\x7f",
    "nel\x85 c1\x9b",
    "lone \ud83e surrogate",
    "bom\ufeff",
    "block\x7f\nwith del",
    "one\ntwo",
    "one\ntwo\n",
    "one\ntwo\n\n",
    "\nleading blank",
    "  indented first\nsecond",
    "first\n  indented second",
    "trailing spaces  \nnext",
    "crlf\r\nline",
    "\n",
    "\n\n",
    0,
    -3,
    1.5,
    1e-05,
    1e100,
    True,
    False,
    None,
    [],
    {},
    [[1, [2]], {"k": []}],
    {"nested": {"deeper": ["a\nb", {"c": "d\n"}]}},
    {"key: colon": 1, "": 2, "multi\nline key": 3},
]


class DescribeRenderTree:
    def it_reads_back_exactly_as_yaml(self):
        for value in TRICKY:
            doc = {"v": value, "items": [value, value]}
            text = "".join(line + "\n" for line in render_tree(doc))
            assert yaml.safe_load(text) == doc, (value, text)

    def it_prints_multiline_text_as_a_literal_block(self):
        assert render_tree({"text": "one\ntwo\n"}) == ["text: |", "  one", "  two"]

    def it_points_at_the_sent_lines_a_field_repeats(self):
        sent = ["a", "b", "c", "d"]
        fields: JsonValue = {"text": "b\nc", "lines": ["c", "d"], "other": "x\ny"}
        lines = render_tree(fields, sent)
        assert lines == [
            "text: !sent L2-3",
            "lines: !sent-lines L3-4",
            "other: |-",
            "  x",
            "  y",
        ]
        assert reads_back_with_sent(lines, sent, fields)

    def it_reads_back_exactly_through_sent_tags(self):
        for value in TRICKY:
            doc: JsonValue = {"v": value, "items": [value, value]}
            sent = ["before", *str(value).split("\n"), "after"]
            assert reads_back_with_sent(render_tree(doc, sent), sent, doc), value


def reads_back_with_sent(lines: list[str], sent: list[str], doc: JsonValue) -> bool:
    """YAML `lines` read back as `doc`, each `!sent` tag resolved to the lines it
    names."""

    def span(loader: BaseConstructor, node: yaml.Node) -> list[str]:
        assert isinstance(node, yaml.ScalarNode), node
        first, last = loader.construct_scalar(node).removeprefix("L").split("-")
        return sent[int(first) - 1 : int(last)]

    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor("!sent", lambda loader, node: "\n".join(span(loader, node)))
    Loader.add_constructor("!sent-lines", span)
    loaded = cast(JsonValue, yaml.load("".join(line + "\n" for line in lines), Loader))
    return loaded == doc


class DescribeFormatToolUse:
    def it_reads_back_exactly_as_yaml(self):
        for value in TRICKY:
            tool_input = {"v": value, "items": [value, value]}
            text = format_tool_use({"name": "T", "input": tool_input}, State("", 1, 0))
            body = render(text, use_color=False).split("\n")[1:]
            doc = "".join(line.removeprefix("║ ") + "\n" for line in body)
            assert yaml.safe_load(doc) == tool_input, (value, doc)

    def it_prints_a_one_line_value_on_its_key_line(self):
        call = {"name": "Bash", "input": {"description": "Commit the README"}}
        text = format_tool_use(call, State("", 2, 0))
        assert render(text, use_color=False).split("\n") == [
            "╔═ [2] Tool Call: Bash",
            "║ description: Commit the README",
        ]


def attachment(att: dict[str, JsonValue], sent: str) -> list[str]:
    record: dict[str, JsonValue] = {
        "type": "attachment",
        "attachment": att,
        "rendered": [{"content": sent}],
    }
    text = format_attachment(record, State("user", 1, 5))
    assert text is not None
    return render(text, use_color=False).split("\n")


class DescribeFormatAttachment:
    def it_shows_an_unlisted_type_as_other(self):
        lines = attachment({"type": "brand_new", "k": "v"}, "<r>")
        assert lines == ["▸ [1.5] other brand_new: k: v", "│ <r>"]

    def it_prints_what_was_sent_below_its_fields(self):
        assert attachment(
            {"type": "date", "date": "2026-12-15"}, "<r>\ntoday\n</r>"
        ) == [
            '▸ [1.5] date: date: "2026-12-15"',
            "│ <r>",
            "│ today",
            "│ </r>",
        ]

    def it_points_fields_at_what_was_sent(self):
        assert attachment({"type": "model", "text": "a\nb"}, "a\nb") == [
            "▸ [1.5] model: text: !sent L1-2",
            "│ a",
            "│ b",
        ]

    def it_fences_long_fields_off_from_what_was_sent(self):
        lines = attachment({"type": "model", "text": "a\nb"}, "sent")
        assert lines == [
            "┌─ [1.5] model",
            "│ text: |-",
            "│   a",
            "│   b",
            "│ ---",
            "│ sent",
        ]


class DescribeFormatItem:
    def it_points_a_result_at_its_call(self):
        calls: dict[str, str] = {}

        def headers(record: dict[str, JsonValue], state: State) -> list[str]:
            return [
                render(out.text, use_color=False).split("\n")[0]
                for out, _ in format_item(record, state, calls)
            ]

        def message(role: str, *blocks: JsonValue) -> dict[str, JsonValue]:
            return {"type": role, "message": {"content": list(blocks)}}

        call: JsonValue = {"type": "tool_use", "id": "t1", "name": "T", "input": {}}
        _ = headers(message("assistant", call), State("assistant", 2, 3))
        results = [
            {"type": "tool_result", "tool_use_id": tool_use_id, "content": "ok"}
            for tool_use_id in ("t1", "t9")
        ]
        assert headers(message("user", *results), State("assistant", 2, 4)) == [
            "┌─ [2.4] Tool Result ✓ ← [2.3]",
            "┌─ [2.5] Tool Result ✓ ← t9",
        ]


_HEADER = re.compile(r"(╔═|┌─|[⊕⊘⊖▸]) (\[[\d.]+\]) ")
_BACKREF = re.compile(r"┊≡ (\[[\d.]+\]) L(\d+)-(\d+)")


def expand(log: str) -> str:
    """Resolve each back-reference of a rendered log to the lines it stands for,
    in the referring section's gutter. One pass: targets are literal lines."""
    lines = log.split("\n")
    sections: dict[str, tuple[int, str]] = {}
    gutter = ""
    out: list[str] = []
    for n, line in enumerate(lines):
        if m := _HEADER.match(line):
            gutter = "║   " if m[1] == "╔═" else "│ "
            sections[m[2]] = (n, gutter)
        if m := _BACKREF.fullmatch(line):
            start, target_gutter = sections[m[1]]
            for target in lines[start + int(m[2]) : start + int(m[3]) + 1]:
                assert target.startswith(target_gutter), target
                out.append(gutter + target.removeprefix(target_gutter))
        else:
            out.append(line)
    return "\n".join(out)


def passage(length: int) -> str:
    return "\n".join(
        f"line {n} of a passage printed more than once" for n in range(length)
    )


def sections(body: str) -> list[tuple[str, Text]]:
    """A user message quoting `body`, a Write of it, and a result echoing it."""
    states = [State("user", 1, 0), State("assistant", 2, 0), State("assistant", 2, 1)]
    write = {"name": "Write", "input": {"file_path": "/x", "content": body + "\ntail"}}
    return [
        (str(s), t)
        for s, t in zip(
            states,
            [
                format_boxed_message("USER", "intro\n" + body, states[0], Color.BLUE),
                format_tool_use(write, states[1]),
                format_boxed_message("Tool Result ✓", body, states[2], Color.GREEN),
            ],
        )
    ]


def render_log(texts: list[tuple[str, Text]], dedup: LineRunDedup | None) -> str:
    return "\n".join(
        render(dedup(text, label) if dedup else text, use_color=False)
        for label, text in texts
    )


class DescribeMinuteStamps:
    def it_stamps_the_first_record_of_each_minute_in_local_time(self):
        stamp = MinuteStamps(timezone(timedelta(hours=-8)))
        assert [
            stamp(t)
            for t in [
                "2026-12-15T07:59:30.123Z",
                "2026-12-15T07:59:59.999Z",
                "2026-12-15T08:00:00.000Z",
                None,
                "2026-12-15T08:00:01.000Z",
                "2026-12-16T08:00:00.000Z",
                "2026-12-16T08:01:00.000Z",
            ]
        ] == [
            "@ 2026-12-14T23:59:30-08:00",
            None,
            "@ 2026-12-15T00:00:00-08:00",
            None,
            None,
            "@ 2026-12-16T00:00:00-08:00",
            "@ 00:01:00",
        ]


class DescribeLineRunDedup:
    def it_expands_back_to_the_full_log(self):
        texts = sections(passage(12))
        full = render_log(texts, None)
        log = render_log(texts, LineRunDedup())
        assert len(log) < len(full)
        assert expand(log) == full

    def it_points_every_repeat_at_the_literal_first_print(self):
        log = render_log(sections(passage(12)), LineRunDedup()).split("\n")
        assert log.count("┊≡ [1] L2-13") == 2, log

    def it_prints_runs_shorter_than_ten_lines_in_full(self):
        texts = sections(passage(9))
        assert render_log(texts, LineRunDedup()) == render_log(texts, None)
