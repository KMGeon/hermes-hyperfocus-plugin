"""Bounded structured observations. No commands, paths or tool bodies survive a call."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Recognize a narrow set of single foreground commands. This is never an
# execution allow-list. Even a recognized exit code cannot prove test coverage.
_CHECKS = {
    ("pytest",): "pytest",
    ("python", "-m", "pytest"): "pytest",
    ("python3", "-m", "pytest"): "pytest",
    ("ruff", "check"): "ruff",
    ("npm", "test"): "npm test",
    ("npm", "run", "build"): "npm run build",
    ("tsc", "--noEmit"): "tsc",
}
_WORDS = re.compile(r"[A-Za-z0-9_.:/=-]+(?: +[A-Za-z0-9_.:/=-]+)*")
_SKIP = {
    "--help",
    "-h",
    "-V",
    "--version",
    "--collect-only",
    "--co",
    "--fix",
    "--fix-only",
    "--dry-run",
    "--if-present",
    "--show-config",
    "--showConfig",
}
OBSERVE = {
    "web_search",
    "web_extract",
    "browser_exec",
    "terminal",
    "execute_code",
    "delegate_task",
    "write_file",
    "patch",
    "read_file",
    "todo_list",
}


def check_name(args):
    cmd = args.get("command")
    if (
        args.get("background")
        or not isinstance(cmd, str)
        or len(cmd) > 2048
        or not _WORDS.fullmatch(cmd)
    ):
        return None
    parts = tuple(cmd.split())
    if any(word.split("=", 1)[0] in _SKIP for word in parts):
        return None
    for prefix, label in _CHECKS.items():
        if parts[: len(prefix)] == prefix:
            return label
    return None


def _exit(data):
    code = data.get("exit_code")
    if (
        type(code) is int
        and -255 <= code <= 255
        and not any(
            data.get(flag)
            for flag in (
                "background",
                "timed_out",
                "timeout",
                "truncated",
                "cancelled",
                "running",
            )
        )
    ):
        return code
    return None


def _text(value):
    return isinstance(value, str) and bool(value[:131072].strip())


def _call_id(event):
    # Providers may reuse tool_call_id on the next API request. Keep the
    # identity only, with no request body or command line.
    return hash((event.api_request_id, event.tool_call_id, event.tool_name))


@dataclass
class Evidence:
    searches: bool = False
    pages: bool = False
    terminal: int | None = None
    browser: int | None = None
    version: int = 0
    running: dict[int, tuple[int, str]] = field(default_factory=dict)
    reading: set[int] = field(default_factory=set)
    seen: set[int] = field(default_factory=set)
    checks: dict[str, int] = field(default_factory=dict)
    full: set[int] = field(default_factory=set)
    partial: set[int] = field(default_factory=set)
    incomplete: bool = False

    def invalidate(self):
        self.version += 1
        self.checks.clear()
        self.reading.clear()
        self.full.clear()
        self.partial.clear()

    def begin(self, event):
        if event.tool_name in {"read_file", "terminal"}:
            token = _call_id(event)
            if token in self.seen or len(self.seen) >= 512:
                # Two starts with the same identity make both results
                # ambiguous. Never replace a pending call with a fresh one.
                self.incomplete = True
                self.running.pop(token, None)
                self.reading.discard(token)
                if event.tool_name == "terminal":
                    self.invalidate()
                return
            self.seen.add(token)
        if event.tool_name == "terminal":
            label = check_name(event.args)
            if not label:
                self.invalidate()
                return
            # A new independent run replaces the previous result. Concurrent
            # runs with this label share the worst outcome until they finish.
            if (self.version, label) not in self.running.values():
                self.checks.pop(label, None)
            if len(self.running) < 32:
                self.running[token] = (self.version, label)
            else:
                self.incomplete = True
        elif event.tool_name == "read_file":
            if len(self.reading) < 32:
                self.reading.add(token)
            else:
                self.incomplete = True
        elif event.tool_name == "browser_exec":
            self.browser = None
        elif event.tool_name in {
            "delegate_task",
            "execute_code",
            "write_file",
            "patch",
        }:
            self.invalidate()

    def observe(self, event, data, edits):
        name = event.tool_name
        if name in {"delegate_task", "execute_code", "write_file", "patch"}:
            self.invalidate()
        if name == "terminal":
            began = self.running.pop(_call_id(event), None)
            self.terminal = _exit(data) if data else None
            label = check_name(event.args)
            if not label:
                self.invalidate()
            elif began != (self.version, label):
                self.terminal = None
                self.incomplete = True
            elif edits:
                if self.terminal is None:
                    self.incomplete = True
                elif not self.checks.get(label):
                    self.checks[label] = self.terminal
            return
        if name == "read_file":
            token = _call_id(event)
            if token in self.reading:
                self.reading.remove(token)
                if data:
                    self._read(event.args, data, edits)
            return
        if name == "browser_exec":
            code = _exit(data) if data else None
            self.browser = (
                code
                if code is not None and data.get("success") is (code == 0)
                else None
            )
            return
        if not data:
            return
        if name == "web_search":
            payload = data.get("data")
            hits = payload.get("web") if isinstance(payload, dict) else None
            if data.get("success") is True and isinstance(hits, list):
                self.searches |= any(
                    isinstance(h, dict) and _text(h.get("url")) for h in hits[:100]
                )
        elif name == "web_extract":
            results = data.get("results")
            if isinstance(results, list):
                self.pages |= any(
                    isinstance(r, dict)
                    and not r.get("error")
                    and not r.get("blocked")
                    and r.get("success") is not False
                    and _text(r.get("content"))
                    for r in results[:100]
                )

    def _read(self, args, data, edits):
        path = data.get("resolved_path") or args.get("path")
        if not isinstance(path, str) or hash(path) not in edits:
            return
        token = hash(path)
        content = data.get("content")
        if (
            not isinstance(content, str)
            or data.get("not_found")
            or data.get("is_binary")
        ):
            return
        lines = data.get("total_lines")
        if (
            data.get("truncated") is False
            and data.get("truncated_lines", False) is False
            and type(lines) is int
            and lines >= 0
            and len(content.splitlines()) == lines
            and args.get("offset", 1) in (0, 1)
        ):
            self.full.add(token)
            self.partial.discard(token)
        elif token not in self.full:
            self.partial.add(token)

    def lines(self, edit_count):
        out = []
        if self.searches:
            out.append("Search results received. Check original sources.")
        if self.pages:
            out.append("Page text received. Check claims and coverage against sources.")
        if edit_count:
            out.append(
                f"Files changed: {edit_count}. Read back: {len(self.full)}. Partial: {len(self.partial)}."
            )
            checks = ", ".join(
                f"{key} exit {value}" for key, value in sorted(self.checks.items())
            )
            out.append(
                f"Checks after edits: {checks or 'unconfirmed'}. Verify scope and results."
            )
        if self.running:
            out.append("Check started. Final result not observed.")
        if self.terminal is not None:
            out.append(f"Terminal exit {self.terminal}.")
        if self.browser is not None:
            out.append(
                f"Browser exit {self.browser}. Confirm the actual state before retrying."
            )
        if self.incomplete:
            out.append("Some observations are incomplete.")
        return out
