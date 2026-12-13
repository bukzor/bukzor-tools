"""The rendered log is a record: what it shows must be exactly what was sent."""

import re

import yaml

from .display import (
    Color,
    LineRunDedup,
    State,
    Text,
    format_attachment,
    format_boxed_message,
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


class DescribeFormatAttachment:
    def it_flags_an_unlisted_type_as_unknown(self):
        record = {"type": "attachment", "attachment": {"type": "brand_new"}}
        text = format_attachment(record, State("user", 1, 0))
        assert text is not None
        assert "UNKNOWN (attachment/brand_new)" in render(text, use_color=False)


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
