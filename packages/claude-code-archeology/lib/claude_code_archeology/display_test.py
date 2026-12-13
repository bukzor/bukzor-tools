"""The rendered log is a record: what it shows must be exactly what was sent."""

import yaml

from .display import State, format_attachment, render, render_tree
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
