"""Make Claude Code transcripts more readable.

Reads JSONL records from stdin and renders them as a structured, role-labeled
transcript on stderr. The final `result.result` (if any) is written to stdout
so a downstream pipeline can capture it independently of the rendered log.
A run of lines already printed is shown as a `┊≡` reference to its first
print (see `LineRunDedup`).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import signal
import sys
from collections import defaultdict
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import NamedTuple, TextIO, TypeGuard, TypeIs, final, override

from .session import JsonValue, Record, loads

Content = Record

EMPTY: Content = {}


class Output(NamedTuple):
    text: Text
    dest: TextIO = sys.stderr

    def print(self, *, use_color: bool) -> None:
        print(render(self.text, use_color), file=self.dest)


@dataclass(frozen=True)
class State:
    """Track conversation state for numbering messages"""

    role: str
    msg_num: int
    sub_num: int

    @override
    def __str__(self) -> str:
        if self.sub_num > 0:
            sub_num = f".{self.sub_num}"
        else:
            sub_num = ""
        return f"[{self.msg_num}{sub_num}]"


type Formatter = Callable[[Content, State], Text]


# ANSI color codes
@final
class Color:
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"

    @final
    class Bright:
        RED = "\033[91m"
        GREEN = "\033[92m"
        YELLOW = "\033[93m"
        BLUE = "\033[94m"
        MAGENTA = "\033[95m"
        CYAN = "\033[96m"

    RESET = "\033[0m"
    BOLD = "\033[1m"

    to_bright = {
        RED: Bright.RED,
        GREEN: Bright.GREEN,
        YELLOW: Bright.YELLOW,
        BLUE: Bright.BLUE,
        MAGENTA: Bright.MAGENTA,
        CYAN: Bright.CYAN,
    }


class colorize(NamedTuple):
    """A run of text, optionally styled with an ANSI code.

    Constructor doubles as the tagging operation; lowercase name reads as a
    verb at call sites (cf. `tuple`, `partial`, `namedtuple`). `code=None`
    means "no styling, render text as-is".
    """

    text: str
    code: str | None = None


class BodyLine(NamedTuple):
    """One line of a section's body: the renderer's gutter, then text verbatim.
    Only these lines are candidates for `LineRunDedup`."""

    gutter: colorize
    text: str


Text = list[colorize | BodyLine | str]
"""Formatter output: styled spans, with bare strings as unstyled spans."""


def _render_span(span: colorize | str, use_color: bool) -> str:
    if isinstance(span, str):
        return span
    elif span.code and use_color:
        return f"{span.code}{span.text}{Color.RESET}"
    else:
        return span.text


def render(text: Text, use_color: bool) -> str:
    """Flatten Text into a string, applying ANSI codes when `use_color`."""
    return "".join(
        (
            _render_span(span.gutter, use_color) + span.text
            if isinstance(span, BodyLine)
            else _render_span(span, use_color)
        )
        for span in text
    )


def is_record(val: JsonValue) -> TypeGuard[Content]:
    """A JSON object. Keys of parsed JSON are always strings."""
    return isinstance(val, dict)


def is_list(val: JsonValue) -> TypeIs[list[JsonValue]]:
    return isinstance(val, list)


def is_content_list(val: JsonValue) -> TypeGuard[list[Content]]:
    """A list of JSON objects."""
    return is_list(val) and all(is_record(item) for item in val)


def req_record(value: JsonValue) -> Content:
    """`value`, which must be a JSON object: a malformed record fails loudly."""
    if not is_record(value):
        raise TypeError(f"expected a JSON object, got {value!r}")
    return value


def req_list(value: JsonValue) -> list[JsonValue]:
    """`value`, which must be a JSON array."""
    if not is_list(value):
        raise TypeError(f"expected a JSON array, got {value!r}")
    return value


def req_str(value: JsonValue) -> str:
    """`value`, which must be a string."""
    if not isinstance(value, str):
        raise TypeError(f"expected a string, got {value!r}")
    return value


def req_number(value: JsonValue) -> int | float:
    """`value`, which must be a number."""
    if not isinstance(value, (int, float)):
        raise TypeError(f"expected a number, got {value!r}")
    return value


def format_boxed_message(
    label: str,
    text: str,
    state: State | str,
    color: str,
) -> Text:
    """Format a message with a boxed header and colored border"""
    parts: Text = [colorize(f"┌─ {state} {label}", Color.to_bright[color])]
    for line in text.split("\n"):
        parts += ["\n", BodyLine(colorize("│ ", color), line)]
    return parts


def as_content_list(content: JsonValue) -> list[Content]:
    """Coerce a single content block (or string) into a list of content blocks."""
    if is_content_list(content):
        return content
    blocks: list[JsonValue]
    if isinstance(content, str):
        blocks = [{"type": "text", "text": content}]
    else:
        blocks = [content]
    assert is_content_list(blocks), blocks
    return blocks


def format_unknown(
    label: str,
    data: JsonValue,
    state: State,
    color: str = Color.RED,
) -> Text:
    """Format unknown/unexpected data with a clear error indicator"""
    json_str = json.dumps(data, indent=2)
    return format_boxed_message(f"UNKNOWN ({label})", json_str, state, color)


def update_state(content: Content, state: State) -> State:
    """Update role and message counters. Turn number increments when role changes between user and assistant."""
    item_type = content.get("type")

    # Determine the role of this message
    if item_type == "user":
        message_content = req_record(content["message"])["content"]
        # User text messages are user role; tool results are part of assistant turn
        if isinstance(message_content, str) or (
            is_content_list(message_content)
            and message_content
            and message_content[0]["type"] != "tool_result"
        ):
            new_role = "user"
        else:
            new_role = "assistant"
    elif item_type == "assistant":
        new_role = "assistant"
    else:
        # Everything else (attachments, system, notes) belongs to the
        # surrounding turn. Advance the sub-number anyway: section labels are
        # back-reference targets, so each must be unique.
        return State(state.role, state.msg_num, state.sub_num + 1)

    # Increment turn number when role changes, otherwise increment sub-number
    if new_role != state.role and state.role != "":
        return State(new_role, state.msg_num + 1, 0)
    elif state.role == "":
        # First message with a role
        return State(new_role, 1, 0)
    else:
        return State(new_role, state.msg_num, state.sub_num + 1)


def format_stream_event(content: Content) -> Text:
    """Format stream event messages"""
    event_type = req_record(content["event"])["type"]
    if event_type == "message_start":
        return [colorize("⏵ Message starting...", Color.YELLOW)]
    elif event_type == "message_stop":
        return [colorize("⏹ Message complete", Color.YELLOW)]
    else:
        raise ValueError(f"Unknown stream event type: {event_type}")


def format_snapshot(content: Content) -> Text:
    """Format file history snapshot message"""
    snapshot = req_record(content["snapshot"])
    tracked = req_record(snapshot["trackedFileBackups"])
    num_files = len(tracked)

    if num_files == 0:
        return [colorize("▸ Snapshot (no files)", Color.CYAN)]
    elif num_files <= 3:
        files = ", ".join(tracked.keys())
        return [colorize(f"▸ Snapshot: {files}", Color.CYAN)]
    else:
        files = list(tracked.keys())[:3]
        files_str = ", ".join(files)
        return [colorize(f"▸ Snapshot: {files_str}... ({num_files} files)", Color.CYAN)]


def format_system(content: Content) -> Text:
    """Format system/session start message"""
    tools = ", ".join(req_str(tool) for tool in req_list(content["tools"]))
    return [
        colorize("## SESSION START", Color.BOLD),
        f"\n## Session: {content['session_id']}"
        + f"\n## Model: {content['model']}"
        + f"\n## CWD: {content['cwd']}"
        + f"\n## Tools: {tools}",
    ]


def format_user_message(
    content: Content, state: State, calls: Mapping[str, str]
) -> Text:
    """Format a single user message content block. A tool result names its
    call's label from `calls`, or the call's raw id if this log never showed it."""
    content_type = content["type"]

    if content_type == "text":
        text = req_str(content["text"])
        # Special case for user interruption
        if text.startswith("[Request interrupted by user"):
            return [colorize(f"✗ {state} {text}", Color.RED)]
        else:
            return format_boxed_message("USER", text, state, Color.BLUE)
    elif content_type == "tool_result":
        is_error = content.get("is_error", False)
        result_content = content["content"]
        if is_list(result_content):
            text_parts: list[str] = []
            for item in result_content:
                if is_record(item) and "text" in item:
                    text_parts.append(req_str(item["text"]))
                else:
                    text_parts.append(json.dumps(item, indent=2))
            result_text = "\n".join(text_parts)
        else:
            result_text = req_str(result_content)
        tool_use_id = req_str(content["tool_use_id"])
        call = calls.get(tool_use_id, tool_use_id)
        if is_error:
            return format_boxed_message(
                f"Tool Result ❌ ERROR ← {call}", result_text, state, Color.RED
            )
        else:
            return format_boxed_message(
                f"Tool Result ✓ ← {call}", result_text, state, Color.GREEN
            )
    else:
        return format_unknown("user_content", content, state)


def format_tool_use(content: Content, state: State) -> Text:
    """A tool call whose input, with the `║ ` gutter stripped, is YAML that
    reads back exactly. Multi-line text sits verbatim behind a deeper gutter,
    so `LineRunDedup` matches it against the same text printed elsewhere."""
    tool_name = content["name"]
    tool_input = req_record(content["input"])

    parts: Text = [colorize(f"╔═ {state} Tool Call: {tool_name}", Color.Bright.MAGENTA)]
    for key, value in tool_input.items():
        lines = render_tree(value)
        if isinstance(value, (dict, list)) and value:
            head, body = "", lines
        else:
            # A literal block's lines carry its two-space indent; the gutter has it.
            head, body = f" {lines[0]}", [line.removeprefix("  ") for line in lines[1:]]
        parts += ["\n", colorize(f"║ {_yaml_scalar(key)}:{head}", Color.MAGENTA)]
        for line in body:
            parts += ["\n", BodyLine(colorize("║   ", Color.MAGENTA), line)]

    return parts


def format_assistant_message(content: Content, state: State) -> Text:
    """Format a single assistant message content block"""
    content_type = content["type"]

    if content_type == "text":
        return format_boxed_message(
            "ASSISTANT", req_str(content["text"]), state, Color.CYAN
        )
    elif content_type == "tool_use":
        return format_tool_use(content, state)
    elif content_type == "thinking":
        return format_boxed_message(
            "THINKING 💭", req_str(content["thinking"]), state, Color.YELLOW
        )
    else:
        return format_unknown("assistant_content", content, state)


def format_result(content: Content) -> tuple[Text, Text]:
    """Format session result/end message. Returns (stderr_output, stdout_result)."""
    duration = content["duration_ms"]
    num_turns = content["num_turns"]
    cost = content["total_cost_usd"]
    is_error = content["is_error"]
    permission_denials = req_list(content["permission_denials"])
    result_content = req_str(content["result"])

    status_span = (
        colorize("❌ ERROR", Color.Bright.RED)
        if is_error
        else colorize("✓ SUCCESS", Color.Bright.GREEN)
    )

    parts: Text = [
        colorize("## SESSION END", Color.BOLD),
        f"\n## Duration: {duration}ms ({num_turns} turns)"
        + f"\n## Cost: ${cost}"
        + "\n## Status: ",
        status_span,
    ]
    if len(permission_denials) > 0:
        parts.append(f"\n## Permission denials: {len(permission_denials)}")

    result: Text = [colorize(result_content)]
    return parts, result


def format_summary(content: Content) -> Text:
    """Format summary message"""
    return [colorize(f"▸ Summary: {content['summary']}", Color.CYAN)]


_HOOK_MARKER = {
    "hook_success": ("⊕", Color.GREEN),
    "hook_non_blocking_error": ("⊘", Color.YELLOW),
    "hook_blocking_error": ("⊖", Color.RED),
    "hook_failure": ("⊖", Color.RED),
}


def format_hook_attachment(att: Content, state: State, att_type: str) -> Text:
    """One-line summary for hook event records."""
    hook_name = att.get("hookName", "?")
    exit_code = att.get("exitCode", "?")
    duration = att.get("durationMs", "?")
    stderr = req_str(att.get("stderr") or "").strip()

    decision: JsonValue = ""
    rewrote_input = False
    stdout = att.get("stdout") or ""
    if stdout:
        try:
            # A non-string stdout is as undecodable as malformed JSON.
            parsed = loads(stdout) if isinstance(stdout, str) else None
        except json.JSONDecodeError:
            parsed = None
        if is_record(parsed):
            hso = req_record(parsed.get("hookSpecificOutput") or EMPTY)
            decision = hso.get("permissionDecision", "") or ""
            rewrote_input = "updatedInput" in hso

    marker, color = _HOOK_MARKER.get(att_type, ("⊘", Color.YELLOW))

    summary: list[str] = [f"hook {hook_name}"]
    if decision:
        summary.append(f"→ {decision}")
    if rewrote_input:
        summary.append("(input rewritten)")
    summary.append(f"[exit={exit_code}, {duration}ms]")

    parts: Text = [colorize(f"{marker} {state} {' '.join(summary)}", color)]
    if stderr:
        for line in stderr.split("\n"):
            parts += ["\n", BodyLine(colorize("│ ", color), line)]
    return parts


def format_note(state: State, text: str) -> Text:
    """One-line annotation for low-salience records."""
    return [colorize(f"▸ {state} {text}", Color.CYAN)]


def format_edited_text_file(att: Content, state: State) -> Text:
    filename = att.get("filename", "?")
    snippet = req_str(att.get("snippet") or "")
    return format_boxed_message(f"EDITED {filename}", snippet, state, Color.CYAN)


def format_nested_memory(att: Content, state: State) -> Text:
    path = att.get("displayPath") or att.get("path", "?")
    # `content` is a {path, type, content, ...} envelope; the file text is one level in.
    inner = att.get("content")
    body = req_str(inner.get("content", "")) if is_record(inner) else ""
    return format_boxed_message(f"NESTED MEMORY {path}", body, state, Color.CYAN)


def format_queued_command(att: Content, state: State) -> Text:
    prompt = req_str(att.get("prompt") or "").strip()
    mode = att.get("commandMode", "?")
    return format_boxed_message(f"QUEUED [{mode}]", prompt, state, Color.BLUE)


def _diagnostic_line(uri: JsonValue, d: Content) -> str:
    sev = d.get("severity", "?")
    start = req_record(req_record(d.get("range") or EMPTY).get("start") or EMPTY)
    line, char = start.get("line", "?"), start.get("character", "?")
    tag_bits = [b for b in (d.get("source"), d.get("code")) if b]
    tag = f" [{' '.join(str(b) for b in tag_bits)}]" if tag_bits else ""
    return f"{sev} {uri}:{line}:{char}{tag} {d.get('message', '')}"


def _diagnostics(file: Content) -> list[Content]:
    """The diagnostic records of one file entry (none if absent or empty)."""
    return [req_record(d) for d in req_list(file.get("diagnostics") or [])]


def format_diagnostics(att: Content, state: State) -> Text:
    files = [req_record(f) for f in req_list(att.get("files") or [])]
    severities = {
        sev
        for f in files
        for d in _diagnostics(f)
        if isinstance(sev := d.get("severity", ""), str)
    }
    if "Error" in severities:
        marker, color = "⊖", Color.RED
    elif "Warning" in severities:
        marker, color = "⊘", Color.YELLOW
    else:
        marker, color = "▸", Color.CYAN
    total = sum(len(_diagnostics(f)) for f in files)
    parts: Text = [
        colorize(
            f"{marker} {state} Diagnostics: {total} across {len(files)} file(s)",
            color,
        )
    ]
    for f in files:
        uri = f.get("uri", "?")
        for d in _diagnostics(f):
            parts += ["\n", BodyLine(colorize("│ ", color), _diagnostic_line(uri, d))]
    return parts


def format_file(att: Content, state: State) -> Text:
    display = att.get("displayPath") or att.get("filename", "?")
    file_data = req_record(req_record(att.get("content") or EMPTY).get("file") or EMPTY)
    return format_boxed_message(
        f"FILE {display}",
        req_str(file_data.get("content", "")),
        state,
        Color.BLUE,
    )


# A string prints unquoted only if YAML reads it back unchanged: no
# indicator characters, no `: ` or ` #`, no edge whitespace, and not a word
# YAML 1.1 resolves to a bool or null.
_PLAIN_STRING = re.compile(r"[A-Za-z_/][\w/.@,()+ -]*")
_YAML_WORDS = frozenset({"y", "n", "yes", "no", "on", "off", "true", "false", "null"})
# Characters YAML forbids raw, or reads as line breaks. JSON quoting
# already escapes C0 controls; these need escaping on top.
_YAML_UNPRINTABLE = re.compile("[\x7f-\x9f\u2028\u2029\ud800-\udfff\ufeff\ufffe\uffff]")
# Block text YAML would not read back verbatim: line-break normalization,
# controls, or the unprintables above.
_UNBLOCKABLE = re.compile(
    "[\r\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff\ufeff\ufffe\uffff]"
)


def _yaml_quote(text: str) -> str:
    """A YAML double-quoted scalar: JSON's escapes, plus YAML's unprintables."""
    return _YAML_UNPRINTABLE.sub(
        lambda m: f"\\u{ord(m[0]):04x}", json.dumps(text, ensure_ascii=False)
    )


def _yaml_scalar(value: JsonValue) -> str:
    """One YAML scalar on one line, read back as exactly `value`."""
    if isinstance(value, str):
        plain = (
            _PLAIN_STRING.fullmatch(value) is not None
            and value == value.rstrip()
            and value.lower() not in _YAML_WORDS
        )
        return value if plain else _yaml_quote(value)
    elif isinstance(value, float):
        if math.isnan(value):
            return ".nan"
        elif math.isinf(value):
            return ".inf" if value > 0 else "-.inf"
        else:
            # YAML 1.1 reads an exponent without a `.` as a string.
            text = repr(value)
            return text.replace("e", ".0e") if "e" in text and "." not in text else text
    else:
        return json.dumps(value)


def _yaml_block(text: str) -> list[str] | None:
    """`text` as a literal block scalar, or None if YAML can't hold it verbatim."""
    body = text.removesuffix("\n")
    lines = body.split("\n")
    first = next((line for line in lines if line), "")
    if _UNBLOCKABLE.search(text) or first.startswith((" ", "\t")) or not body.strip():
        return None
    chomp = "+" if body.endswith("\n") else "" if text.endswith("\n") else "-"
    return [f"|{chomp}"] + ["  " + line for line in lines]


def _sent_ref(value: JsonValue, sent: Sequence[str]) -> str | None:
    """A tag naming the whole lines of `sent` that `value` repeats, if it does:
    `!sent L4-34` for multi-line text, `!sent-lines L4-34` for a list of 2+
    one-line strings. Lines count from 1."""
    if isinstance(value, str) and "\n" in value:
        tag, needle = "!sent", value.split("\n")
    elif (
        isinstance(value, list)
        and len(value) >= 2
        and all(isinstance(item, str) and "\n" not in item for item in value)
    ):
        tag, needle = "!sent-lines", value
    else:
        return None
    n = len(needle)
    first = next(
        (i for i in range(len(sent) - n + 1) if list(sent[i : i + n]) == needle), None
    )
    return None if first is None else f"{tag} L{first + 1}-{first + n}"


def render_tree(value: JsonValue, sent: Sequence[str] = ()) -> list[str]:
    """`value` as YAML lines that `yaml.safe_load` reads back exactly.
    Multi-line strings print as literal blocks, so their text stays readable
    and greppable. A value repeating whole lines of `sent` prints as a tag
    naming them (see `_sent_ref`); no plain string starts with `!`, so a tag
    is always meta-text."""
    if (ref := _sent_ref(value, sent)) is not None:
        return [ref]
    elif isinstance(value, dict) and value:
        lines: list[str] = []
        for key, item in value.items():
            sub = render_tree(item, sent)
            if (
                isinstance(item, (dict, list))
                and item
                and _sent_ref(item, sent) is None
            ):
                lines += [f"{_yaml_scalar(key)}:"] + ["  " + line for line in sub]
            else:
                lines += [f"{_yaml_scalar(key)}: {sub[0]}"] + sub[1:]
        return lines
    elif isinstance(value, list) and value:
        lines = []
        for item in value:
            sub = render_tree(item, sent)
            lines += ["- " + sub[0]] + ["  " + line for line in sub[1:]]
        return lines
    elif isinstance(value, str) and "\n" in value and (block := _yaml_block(value)):
        return block
    else:
        return [_yaml_scalar(value)]


def format_attachment_tree(
    att: Content, state: State, sent: str | None, label: str
) -> Text:
    """Every field of the attachment: a one-line note when it fits, else a box.
    Then the text `sent` to the model, if known; in a box, after a `---` line,
    which no field line can be. A field repeating whole lines of `sent` points
    at them instead (see `render_tree`)."""
    fields = {k: v for k, v in att.items() if k != "type"}
    lines = (
        render_tree(fields, () if sent is None else sent.split("\n")) if fields else []
    )
    one_line = f"{label}: {', '.join(lines)}" if lines else label
    if len(one_line) <= 120 and not any(line.startswith(" ") for line in lines):
        parts = format_note(state, one_line)
        body = [] if sent is None else sent.split("\n")
    else:
        parts = format_boxed_message(label, "\n".join(lines), state, Color.CYAN)
        body = [] if sent is None else ["---", *sent.split("\n")]
    for line in body:
        parts += ["\n", BodyLine(colorize("│ ", Color.CYAN), line)]
    return parts


def sent_text(record: Content) -> str | None:
    """The text Claude Code put in the prompt for this record, when it says."""
    if "rendered" not in record:
        return None
    items = req_list(record["rendered"])
    assert len(items) == 1, items
    return req_str(req_record(items[0])["content"])


_ATTACHMENT_FORMATTERS: dict[str, Callable[[Content, State], Text]] = {
    "edited_text_file": format_edited_text_file,
    "nested_memory": format_nested_memory,
    "queued_command": format_queued_command,
    "diagnostics": format_diagnostics,
    "file": format_file,
}

# Shown in full by `format_attachment_tree`. An explicit list, so a type
# Claude Code adds later is labeled `other`, for review.
_TREE_ATTACHMENT_TYPES = frozenset(
    {
        "agent_listing_delta",
        "already_read_file",
        "auto_mode",
        "auto_mode_exit",
        "auto_mode_rules",
        "bash_output_audience_note",
        "batching_reminder_sent",
        "budget_usd",
        "command_permissions",
        "compact_file_reference",
        "date",
        "date_change",
        "deferred_tools_delta",
        "environment",
        "instructions",
        "invoked_skills",
        "mcp_instructions_delta",
        "model",
        "plan_mode",
        "plan_mode_exit",
        "prompt_snapshot",
        "remote_session_change",
        "session_context",
        "session_cron_carry",
        "silent_turn_reminder",
        "skill_listing",
        "skill_mention",
        "task_reminder",
        "task_status",
        "ultrathink_effort",
    }
)

# Client-side bookkeeping: absent from the requests sent to the model.
_SILENT_ATTACHMENT_TYPES = frozenset(
    {
        "credential_org",
        "deferred_tools_record",
    }
)


def format_attachment(content: Content, state: State) -> Text | None:
    """Format an attachment record (hook events, etc.); None for silent types."""
    att = content.get("attachment")
    if not is_record(att):
        return format_unknown("attachment", content, state)

    att_type = att.get("type")
    if not isinstance(att_type, str):
        return format_unknown(f"attachment/{att_type}", content, state)
    elif att_type.startswith("hook_"):
        return format_hook_attachment(att, state, att_type)
    elif att_type in _SILENT_ATTACHMENT_TYPES:
        return None
    elif (fn := _ATTACHMENT_FORMATTERS.get(att_type)) is not None:
        return fn(att, state)
    else:
        label = att_type if att_type in _TREE_ATTACHMENT_TYPES else f"other {att_type}"
        return format_attachment_tree(att, state, sent_text(content), label)


def format_system_record(content: Content, state: State) -> Text:
    subtype = content.get("subtype", "")
    if subtype == "local_command":
        return format_boxed_message(
            "local command", req_str(content["content"]), state, Color.BLUE
        )
    elif subtype == "init":
        return format_system(content)
    elif subtype == "turn_duration":
        return format_note(
            state,
            (
                f"Turn took {req_number(content['durationMs']) / 1000:.1f}s"
                + f" ({content['messageCount']} messages)"
            ),
        )
    elif subtype == "away_summary":
        return format_boxed_message(
            "AWAY SUMMARY", req_str(content["content"]), state, Color.CYAN
        )
    elif subtype == "compact_boundary":
        meta = req_record(content.get("compactMetadata") or EMPTY)
        return [
            colorize(
                f"══ {state} Conversation compacted ({meta.get('trigger', '?')}:"
                + f" {meta.get('preTokens', '?')} → {meta.get('postTokens', '?')} tokens)",
                Color.BOLD,
            )
        ]
    elif subtype == "informational":
        return format_note(state, req_str(content["content"]))
    else:
        return format_unknown(f"system/{subtype}", content, state)


# Record type → field; re-emitted every turn, so shown only when the value changes.
SESSION_SETTING_FIELDS = {
    "agent-name": "agentName",
    "ai-title": "aiTitle",
    "custom-title": "customTitle",
    "mode": "mode",
    "permission-mode": "permissionMode",
    "relocated": "relocatedCwd",
}

# API/telemetry bookkeeping that carries nothing a transcript reader wants.
_SILENT_ITEM_TYPES = frozenset(
    {
        "api-request",
        "api-request-blob",
        "api-request-route",
        "api-request-shape",
        "atis-latch",
        "cost-state",
        "data-flow-incomplete",
        "data-flow-records",
        "derived-from",
        "file-history-delta",
        "last-prompt",
        "progress",
        "session-owner",
        "tools-used",
    }
)


def format_queue_operation(content: Content, state: State) -> Text | None:
    """Show what the user queued while the agent was busy; other queue ops are silent."""
    if content["operation"] != "enqueue":
        return None
    first_line = str(content.get("content") or "").strip().split("\n")[0]
    if len(first_line) > 100:
        first_line = first_line[:100] + "…"
    return format_note(state, f"Queued: {first_line}")


def format_turn(
    formatter: Formatter, content: Content, state: State, calls: dict[str, str]
) -> Generator[tuple[Output, State]]:
    """Format a user or assistant turn (may contain multiple content blocks),
    recording each tool call's section label in `calls` by its id."""
    contents = as_content_list(req_record(content["message"])["content"])
    for content in contents:
        if content["type"] == "tool_use":
            calls[req_str(content["id"])] = str(state)
        try:
            yield Output(formatter(content, state)), state
        except:
            raise ValueError(json.dumps(content, indent=2))
        state = State(state.role, state.msg_num, state.sub_num + 1)


def format_item(
    content: Content, state: State, calls: dict[str, str]
) -> Generator[tuple[Output, State]]:
    """Format a single transcript content, yielding (Output, state) tuples.
    `calls` maps each tool call's id to its label, for results to point back."""
    item_type = content.get("type")

    if item_type == "stream_event":
        yield Output(format_stream_event(content)), state

    elif item_type == "system":
        yield Output(format_system_record(content, state)), state

    elif item_type == "user":
        yield from format_turn(
            lambda block, state: format_user_message(block, state, calls),
            content,
            state,
            calls,
        )

    elif item_type == "assistant":
        yield from format_turn(format_assistant_message, content, state, calls)

    elif item_type == "result":
        stderr_output, stdout_result = format_result(content)
        yield Output(stderr_output), state
        yield Output(stdout_result, dest=sys.stdout), state

    elif item_type == "file-history-snapshot":
        yield Output(format_snapshot(content)), state

    elif item_type == "summary":
        yield Output(format_summary(content)), state

    elif item_type == "attachment":
        if (text := format_attachment(content, state)) is not None:
            yield Output(text), state

    elif item_type == "queue-operation":
        if (text := format_queue_operation(content, state)) is not None:
            yield Output(text), state

    elif isinstance(item_type, str) and item_type in SESSION_SETTING_FIELDS:
        value = content[SESSION_SETTING_FIELDS[item_type]]
        yield Output(format_note(state, f"{item_type}: {value}")), state

    elif item_type == "continued-in":
        yield Output(
            format_note(
                state, f"Continued in session {content['continuedInSessionId']}"
            )
        ), state

    elif item_type in _SILENT_ITEM_TYPES:
        pass

    else:
        yield Output(format_unknown("item_type", content, state)), state


@dataclass
class _PrintedBody:
    label: str
    first_line: int
    """Line number of `lines[0]`, counting the section's header as line 0."""
    lines: list[str | None]
    """Text of each printed line; None for a back-reference."""


@final
class MinuteStamps:
    """The time of the first record in each new minute, in local time unless
    given `tz`: in full (ISO 8601) at first and when the day changes, else the
    time of day alone. A record without a timestamp gets none."""

    def __init__(self, tz: tzinfo | None = None) -> None:
        self.tz = tz
        self.last: datetime | None = None

    def __call__(self, timestamp: JsonValue) -> str | None:
        if not isinstance(timestamp, str):
            return None
        t = datetime.fromisoformat(timestamp).astimezone(self.tz)
        t = t.replace(microsecond=0)
        last, self.last = self.last, t
        if last is None or t.date() != last.date():
            return f"@ {t.isoformat()}"
        elif t.replace(second=0) != last.replace(second=0):
            return f"@ {t.time().isoformat()}"
        else:
            return None


@final
class LineRunDedup:
    """Print a run of body lines already printed verbatim as a reference to them.

    `┊≡ [412.3] L12-49` stands for lines 12 through 49 of section [412.3],
    counting its header line as 0, each redrawn in the referring section's
    gutter. The marker sits where the gutter goes, so no body text can forge
    it. A reference points only at literally printed lines: resolving one
    never takes a second hop.
    """

    MIN_LINES = 10
    # Of the earlier prints of a line, how many recent ones to try a run from.
    MAX_CANDIDATES = 64

    def __init__(self) -> None:
        self.bodies: list[_PrintedBody] = []
        self.index: defaultdict[str, list[tuple[int, int]]] = defaultdict(list)

    def __call__(self, text: Text, label: str) -> Text:
        """`text`, a section headed by `label`, with repeated runs referenced."""
        out: Text = []
        line_no = 0
        i = 0
        while i < len(text):
            span = text[i]
            if not isinstance(span, BodyLine):
                out.append(span)
                line_no += (span if isinstance(span, str) else span.text).count("\n")
                i += 1
                continue
            body = [span]
            while (
                i + 2 < len(text)
                and text[i + 1] == "\n"
                and isinstance(nxt := text[i + 2], BodyLine)
                and nxt.gutter == span.gutter
            ):
                body.append(nxt)
                i += 2
            printed = self._dedup_body(body, label, line_no)
            for n, line in enumerate(printed):
                out += [line] if n == 0 else ["\n", line]
            line_no += len(printed) - 1
            i += 1
        return out

    def _dedup_body(
        self, body: list[BodyLine], label: str, first_line: int
    ) -> list[colorize | BodyLine]:
        lines = [line.text for line in body]
        printed: list[colorize | BodyLine] = []
        record: list[str | None] = []
        pos = 0
        while pos < len(lines):
            target, start, length = self._longest_match(lines, pos)
            ref = (
                f"┊≡ {target.label} L{target.first_line + start}"
                + f"-{target.first_line + start + length - 1}"
            )
            # Digit-heavy reference lines cost about twice the tokens per
            # character of the text they replace.
            run_chars = sum(len(line) + 1 for line in lines[pos : pos + length])
            if length >= self.MIN_LINES and run_chars > 2 * len(ref):
                printed.append(colorize(ref, body[pos].gutter.code))
                record.append(None)
                pos += length
            else:
                printed.append(body[pos])
                record.append(lines[pos])
                pos += 1
        n = len(self.bodies)
        self.bodies.append(_PrintedBody(label, first_line, record))
        for offset, line in enumerate(record):
            if line is not None:
                self.index[line].append((n, offset))
        return printed

    def _longest_match(
        self, lines: list[str], pos: int
    ) -> tuple[_PrintedBody, int, int]:
        """The earlier literal run matching most of `lines[pos:]`, most recent first:
        (body, start, length). Length 0 if none."""
        best = (_NO_BODY, 0, 0)
        for n, start in reversed(self.index[lines[pos]][-self.MAX_CANDIDATES :]):
            target = self.bodies[n].lines
            length = 0
            while (
                pos + length < len(lines)
                and start + length < len(target)
                and target[start + length] == lines[pos + length]
            ):
                length += 1
            if length > best[2]:
                best = (self.bodies[n], start, length)
        return best


_NO_BODY = _PrintedBody("", 0, [])


class Args(argparse.Namespace):
    color: bool = False
    no_color: bool = False


def parse_args(argv: list[str]) -> Args:
    parser = argparse.ArgumentParser(
        prog="claude-jsonl-display",
        description=(
            "Render Claude Code JSONL transcripts as readable text. "
            + "Reads JSONL from stdin; rendered transcript goes to stderr, "
            + "the final result.result (if any) to stdout."
        ),
        epilog=(
            "Color is on by default and disabled automatically when "
            + "$CLAUDECODE or $NO_COLOR is set. Pass --color to force-enable."
        ),
    )
    group = parser.add_mutually_exclusive_group()
    _ = group.add_argument(
        "--color",
        action="store_true",
        help="force ANSI color even if $CLAUDECODE or $NO_COLOR is set",
    )
    _ = group.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI color",
    )
    return parser.parse_args(argv, namespace=Args())


def should_use_color(args: Args) -> bool:
    if args.color:
        return True
    if args.no_color:
        return False
    if os.environ.get("CLAUDECODE"):
        return False
    if os.environ.get("NO_COLOR"):  # https://no-color.org/
        return False
    return True


def main() -> None:
    # Restore default SIGPIPE handler (terminate on broken pipe, e.g., piping to head)
    _ = signal.signal(signal.SIGPIPE, signal.SIG_DFL)

    args = parse_args(sys.argv[1:])
    use_color = should_use_color(args)

    state = State("", 0, 0)
    calls: dict[str, str] = {}
    dedup = LineRunDedup()
    stamps = MinuteStamps()
    session_settings: dict[str, JsonValue] = {}

    for line_num, line in enumerate(sys.stdin, 1):
        line = line.strip()
        if not line:
            continue

        try:
            content = req_record(loads(line))
        except json.JSONDecodeError as error:
            print(
                f"WARN: unable to decode json (line {line_num}):",
                error,
                file=sys.stderr,
            )
            print(" ", repr(line), file=sys.stderr)
            continue

        item_type = content.get("type")
        if (
            isinstance(item_type, str)
            and (field := SESSION_SETTING_FIELDS.get(item_type)) is not None
        ):
            if session_settings.get(field) == content[field]:
                continue
            session_settings[field] = content[field]

        try:
            state = update_state(content, state)

            for n, (output, state) in enumerate(format_item(content, state, calls)):
                # Stamped only when shown, so a silent record keeps no minute.
                if n == 0 and (stamp := stamps(content.get("timestamp"))):
                    Output([colorize(stamp, Color.CYAN)]).print(use_color=use_color)
                output._replace(text=dedup(output.text, str(state))).print(
                    use_color=use_color
                )
        except Exception:
            _ = sys.stderr.flush()
            print(
                f"\n{'='*60}\n"
                + f"ERROR processing JSONL record (line {line_num}):\n"
                + f"  type={content.get('type', '?')}\n"
                + f"  subtype={content.get('subtype', '')}\n"
                + f"{'='*60}",
                file=sys.stderr,
            )
            raise


if __name__ == "__main__":
    main()
