"""Read local coding-agent transcripts into a flat, source-independent event list.

Supported:
  Claude Code  ~/.claude/projects/<project>/<session>.jsonl   (messages, tool calls, tool errors)
  Codex CLI    ~/.codex/sessions/**/rollout-*.jsonl            (messages only; tool evidence not parsed)

Nothing leaves the machine. Readers skip malformed lines instead of failing.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterator

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch"}
RUN_TOOLS = {"Bash", "shell", "local_shell", "exec_command"}


@dataclass
class Event:
    kind: str                     # human | text | tool_use | tool_result
    text: str = ""
    ts: str = ""
    model: str = ""
    tool: str = ""
    command: str = ""
    is_error: bool = False


@dataclass
class Session:
    source: str
    project: str
    session_id: str
    path: str
    events: list[Event] = field(default_factory=list)


def _parse_ts(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone()
    except (ValueError, AttributeError):
        return None


def local_time(ts: str) -> datetime | None:
    return _parse_ts(ts)


def _is_human_prompt(text: str) -> bool:
    t = text.lstrip()
    if not t:
        return False
    # command echoes, hook/system injections, resumed-session summaries
    return not (t.startswith("<") or t.startswith("This session is being continued")
                or t.startswith("Caveat:") or t.startswith("[Request interrupted"))


def read_claude(path: Path) -> Session | None:
    s = Session("claude-code", path.parent.name, path.stem, str(path))
    try:
        fh = path.open(encoding="utf-8", errors="replace")
    except OSError:
        return None
    with fh:
        for line in fh:
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if d.get("isSidechain") or d.get("isMeta"):
                continue
            t, msg = d.get("type"), d.get("message") or {}
            ts = d.get("timestamp", "")
            content = msg.get("content")
            if t == "user":
                if isinstance(content, str):
                    if _is_human_prompt(content):
                        s.events.append(Event("human", content, ts))
                elif isinstance(content, list):
                    for b in content:
                        if not isinstance(b, dict):
                            continue
                        if b.get("type") == "tool_result":
                            c = b.get("content")
                            txt = c if isinstance(c, str) else " ".join(
                                x.get("text", "") for x in (c or []) if isinstance(x, dict))
                            s.events.append(Event("tool_result", txt[:2000], ts, is_error=bool(b.get("is_error"))))
                        elif b.get("type") == "text" and _is_human_prompt(b.get("text", "")):
                            s.events.append(Event("human", b["text"], ts))
            elif t == "assistant" and isinstance(content, list):
                model = msg.get("model", "")
                if model == "<synthetic>":
                    continue
                for b in content:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "text" and b.get("text", "").strip():
                        s.events.append(Event("text", b["text"], ts, model=model))
                    elif b.get("type") == "tool_use":
                        inp = b.get("input") or {}
                        s.events.append(Event("tool_use", "", ts, model=model, tool=b.get("name", ""),
                                              command=str(inp.get("command", ""))[:500]))
    return s if s.events else None


def read_codex(path: Path) -> Session | None:
    s = Session("codex", "codex", path.stem, str(path))
    try:
        fh = path.open(encoding="utf-8", errors="replace")
    except OSError:
        return None
    model = ""
    with fh:
        for line in fh:
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            p = d.get("payload") if isinstance(d.get("payload"), dict) else {}
            ts = d.get("timestamp", "")
            if d.get("type") == "session_meta":
                s.project = Path(p.get("cwd", "codex")).name or "codex"
            elif d.get("type") == "turn_context":
                model = p.get("model", model)
            elif d.get("type") == "event_msg" and p.get("type") == "user_message":
                if _is_human_prompt(p.get("message", "")):
                    s.events.append(Event("human", p["message"], ts))
            elif d.get("type") == "event_msg" and p.get("type") == "agent_message":
                if p.get("message", "").strip():
                    s.events.append(Event("text", p["message"], ts, model=model or "codex"))
    return s if s.events else None


def default_roots() -> dict[str, Path]:
    home = Path(os.path.expanduser("~"))
    return {"claude-code": Path(os.environ.get("CLAUDE_CONFIG_DIR", home / ".claude")) / "projects",
            "codex": Path(os.environ.get("CODEX_HOME", home / ".codex")) / "sessions"}


def iter_sessions(sources: tuple[str, ...] = ("claude-code", "codex"),
                  roots: dict[str, Path] | None = None) -> Iterator[Session]:
    roots = roots or default_roots()
    if "claude-code" in sources and roots["claude-code"].exists():
        for p in sorted(roots["claude-code"].glob("*/*.jsonl")):
            s = read_claude(p)
            if s:
                yield s
    if "codex" in sources and roots["codex"].exists():
        for p in sorted(roots["codex"].rglob("*.jsonl")):
            s = read_codex(p)
            if s:
                yield s
