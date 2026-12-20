"""Read skill evidence from client events without retaining message or tool bodies."""

from __future__ import annotations

import json
import re
from pathlib import Path, PureWindowsPath

EXCLUDED = {"skill-curator-cn", "skill-usage-stats", "skill-tracker"}
_NAME = re.compile(r"[\w-][\w.-]*(?::[\w-][\w.-]*)?", re.UNICODE)
_MARKER = re.compile(r"📌\s*本轮使用\s*Skill\s*[：:]\s*(.+)", re.IGNORECASE)
_PATH = re.compile(
    r"(?:^|[\s'\\/\x22\x60])([\w.-]+)[\\/]+SKILL\.md(?=$|[\s,;|)'\x22\x60\\])",
    re.IGNORECASE,
)
_READER = re.compile(
    r"(?:^|[;&|\n=(])\s*(?:get-content|cat|head|tail|sed|more|type)\s+([^;|&<>\r\n]{1,4096})",
    re.IGNORECASE,
)
_LOCATION = re.compile(
    r"(?:^|[;&\n])\s*(?:cd|set-location|pushd)\s+(?:-literalpath\s+|-path\s+)?"
    r"(?:'([^']+)'|\x22([^\x22]+)\x22|([^\s;&|]+))",
    re.IGNORECASE,
)
_SKILL_TOOLS = {
    "skill",
    "use_skill",
    "activate_skill",
    "invoke_skill",
    "read_skill",
    "skill_call",
    "skill_used",
    "skill_invocation",
    "skills.read",
}
_FILE_TOOLS = {
    "read",
    "read_file",
    "readfile",
    "view_file",
    "open_file",
    "read_text_file",
}
_SHELL_TOOLS = {
    "bash",
    "shell",
    "shell_command",
    "exec_command",
    "exec",
    "functions.exec",
    "run_command",
    "run_terminal_cmd",
    "run_terminal_command",
    "powershell",
    "terminal",
}


def parse_skills(raw: str) -> list[str]:
    """Accept only complete names. A plugin prefix is part of its identity."""
    if not isinstance(raw, str):
        return []
    cleaned = re.sub(r"[(（][^()（）\n]*[）)]", "", raw[:8192])
    result = []
    for part in re.split("[、,，;；]", cleaned):
        name = part.strip(" \t\n\r\x60*_").removeprefix("$")
        if not _NAME.fullmatch(name) or len(name) > 160 or not name[0].isalnum():
            continue
        if name.casefold().split(":")[-1] in EXCLUDED | {
            "无",
            "none",
            "null",
            "无使用",
        }:
            continue
        if name not in result:
            result.append(name)
    return result


def _footer(text):
    if not isinstance(text, str) or "📌" not in text:
        return []
    # A marker in a snippet, quote or a list of installed skills is not a usage event.
    marker = _MARKER.fullmatch(text.rstrip().rsplit("\n", 1)[-1].strip())
    if not marker:
        return []
    return parse_skills(marker[1])


def _remember_dir(state, path, *, workspace=False):
    if not isinstance(path, str) or not path or len(path) > 4096 or "\0" in path:
        return
    if path.startswith(("\\", "//")) or not (
        path.startswith("/") or PureWindowsPath(path).is_absolute()
    ):
        return
    if workspace or not state.get("cwd"):
        state["cwd"] = path


def _project_hint(state, path):
    """Antigravity sometimes gives only absolute file paths, without a workspace."""
    if state.get("cwd") or not isinstance(path, str) or len(path) > 4096:
        return
    if path.startswith(("\\", "//")) or "\0" in path:
        return
    file = Path(path)
    if not file.is_absolute() or file.name.lower() == "skill.md":
        return
    try:
        for parent in file.parents:
            if (parent / ".git").exists():
                _remember_dir(state, str(parent))
                break
    except OSError:
        pass


def _paths(value):
    if not isinstance(value, str):
        return []
    return [n for match in _PATH.finditer(value) for n in parse_skills(match[1])]


def _exec_script(source, state):
    """Extract only command literals from a Codex JS wrapper, never evaluate it."""
    if "skill.md" not in source.casefold() or len(source) > 65536:
        return []
    # A quoted command in an example, patch or test fixture isn't executed.
    literals = re.compile(
        r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\x60(?:\\.|[^\x60\\])*\x60""", re.DOTALL
    )
    names = []
    for token in literals.finditer(source):
        if "skill.md" not in token[0].casefold():
            continue
        context = source[max(0, token.start() - 100) : token.start()]
        if re.search(
            r"(?:\bcmd\s*:\s*|\beval\s*\(\s*load\([^)]*\)\s*\)\s*\(\s*|\bawait\s+\w+\s*\(\s*)(?:String\.raw)?$",
            context,
        ):
            names.extend(_command(token[0][1:-1], state))
    return names


def _command(cmd, state):
    if isinstance(cmd, list):
        cmd = " ".join(s for s in cmd if isinstance(s, str))
    if not isinstance(cmd, str):
        return []
    location = _LOCATION.search(cmd)
    if location:
        _remember_dir(state, next(s for s in location.groups() if s))
    if "skill.md" not in cmd.lower():
        return []
    if re.search(r"(?m)^\s*(@['\x22]|.*<<\s*['\x22]?\w+['\x22]?\s*$)", cmd):
        return []
    # Only inspect explicit read operations, not all paths in the invocation.
    matches = []
    for reader in _READER.finditer(cmd):
        if not reader[1].startswith("-i"):
            matches.extend(_paths(reader[1]))
    for read in re.finditer(
        r"(?i)(?:\bPath\(([^)\r\n]{1,1024})\)\.read_(?:text|bytes)\("
        r"|\breadFile(?:Sync)?\(([^)\r\n]{1,1024})\))",
        cmd,
    ):
        matches.extend(_paths(read[1] or read[2]))
    return matches


def _tool(call, state):
    if not isinstance(call, dict) or call.get("status") in {
        "failed",
        "error",
        "cancelled",
        "ERROR",
    }:
        return []
    if isinstance(call.get("function"), dict):
        call = call["function"]
    name = str(call.get("name") or call.get("tool_name") or "").casefold()
    args = call.get("arguments", call.get("args", call.get("input", {})))
    if isinstance(args, str):
        if name in {"exec", "functions.exec"} and re.search(
            r"\b(?:await|tools\.|store\(|cmd\s*:)", args
        ):
            return _exec_script(args, state)
        if name in _SHELL_TOOLS and not args.lstrip().startswith("{"):
            return _command(args, state)
        try:
            args = json.loads(args)
        except (ValueError, RecursionError):
            return []
    if not isinstance(args, dict):
        return []
    if name in _SKILL_TOOLS:
        return parse_skills(
            args.get("skill") or args.get("skill_name") or args.get("name")
        )
    if name in _FILE_TOOLS:
        path = (
            args.get("Path")
            or args.get("file_path")
            or args.get("path")
            or args.get("AbsolutePath")
        )
        _project_hint(state, path)
        return _paths(path)
    if name in _SHELL_TOOLS:
        _remember_dir(state, args.get("cwd") or args.get("Cwd") or args.get("workdir"))
        return _command(
            args.get("cmd") or args.get("command") or args.get("CommandLine"), state
        )
    return []


def _assistant(data, state):
    names = []
    content = data.get("content", data.get("text", data.get("message")))
    if isinstance(content, list):
        last = None
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") in {
                "tool_use",
                "function_call",
                "tool_call",
                "custom_tool_call",
            }:
                names.extend(_tool(block, state))
            elif block.get("type") in {"text", "output_text"}:
                last = block.get("text")
        content = last
    names.extend(_footer(content))
    calls = data.get("tool_calls")
    if isinstance(calls, list):
        for call in calls:
            names.extend(_tool(call, state))
    return names


def _turn(state, turn_id, line):
    state["turn"] = str(
        turn_id if isinstance(turn_id, (str, int)) and turn_id != "" else f"line-{line}"
    )[:160]


def _codex(obj, state, line):
    kind = obj.get("type")
    item = obj.get("payload")
    if not isinstance(item, dict):
        return []
    # A fork may contain its parent's complete history, including a second session_meta.
    if "skip_until" in state:
        ordinal = obj.get("ordinal")
        if (ordinal if isinstance(ordinal, int) else line) <= state["skip_until"]:
            return []
        state.pop("skip_until")
    if kind == "session_meta":
        boundary = item.get("subagent_history_start_ordinal")
        if isinstance(boundary, int):
            state["skip_until"] = boundary
        _remember_dir(state, item.get("cwd"), workspace=True)
        return []
    subtype = item.get("type")
    if kind == "turn_context" or (
        kind == "event_msg" and subtype in {"task_started", "turn_started"}
    ):
        if item.get("turn_id") or kind == "event_msg":
            _turn(state, item.get("turn_id"), line)
            state["codex_turn"] = True
        _remember_dir(state, item.get("cwd"), workspace=True)
        return []
    if not state.get("codex_turn") and (
        (kind == "event_msg" and subtype == "user_message")
        or (
            kind == "response_item"
            and subtype == "message"
            and item.get("role") == "user"
        )
    ):
        _turn(state, item.get("turn_id") or item.get("id"), line)
        return []
    if kind not in {"event_msg", "response_item"}:
        return []
    if subtype in {"function_call", "custom_tool_call", "tool_call"}:
        return _tool(item, state)
    if subtype in {"skill_used", "skill_invocation", "skill_call"}:
        return parse_skills(
            item.get("skill_name") or item.get("skill") or item.get("name")
        )
    if subtype == "agent_message" or (
        subtype == "message" and item.get("role") == "assistant"
    ):
        return _assistant(item, state)
    return []


def consume(client: str, obj: dict, state: dict, line_no: int) -> list[str]:
    """Return evidence on one line, retaining only cursor metadata across lines."""
    if not isinstance(obj, dict):
        return []
    state.setdefault("turn", "initial")
    if client == "codex":
        names = _codex(obj, state, line_no)
    else:
        kind = obj.get("type")
        if client == "antigravity" and kind == "USER_INPUT":
            _turn(state, obj.get("step_index"), line_no)
            _remember_dir(state, obj.get("cwd"), workspace=True)
            return []
        if client == "antigravity" and kind == "PLANNER_RESPONSE":
            if (
                obj.get("source", "MODEL") != "MODEL"
                or obj.get("status", "DONE") != "DONE"
            ):
                return []
            _remember_dir(state, obj.get("cwd"), workspace=True)
            names = _assistant(obj, state)
        else:
            # Claude Code and Cursor JSONL exports may wrap the message body.
            message = obj.get("message")
            body = message if isinstance(message, dict) else obj
            role = obj.get("role") or body.get("role") or kind
            if role == "user":
                blocks = body.get("content")
                tool_result = "toolUseResult" in obj or (
                    isinstance(blocks, list)
                    and any(
                        isinstance(v, dict) and v.get("type") == "tool_result"
                        for v in blocks
                    )
                )
                if not tool_result:
                    _turn(
                        state,
                        obj.get("turn_id") or obj.get("uuid") or obj.get("id"),
                        line_no,
                    )
                    _remember_dir(state, obj.get("cwd"), workspace=True)
                return []
            if role != "assistant":
                return []
            _remember_dir(state, obj.get("cwd"), workspace=True)
            names = _assistant(body, state)
    return list(dict.fromkeys(names))
