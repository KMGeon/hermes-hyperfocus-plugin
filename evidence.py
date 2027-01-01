"""Bounded structured observations. No commands, paths or tool bodies survive a call."""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field

# Recognize a narrow set of single foreground commands. This is never an
# execution allow-list. Even a recognized exit code cannot prove test coverage.
_CHECKS = {
    ("pytest",): "pytest",
    ("python", "-m", "pytest"): "pytest",
    ("ruff", "check"): "ruff",
    ("npm", "test"): "npm test",
    ("npm", "run", "test"): "npm test",
    ("pnpm", "test"): "pnpm test",
    ("yarn", "test"): "yarn test",
    ("npm", "run", "build"): "npm run build",
    ("tsc", "--noEmit"): "tsc",
}
# Runners hand over the exit code of the command that follows them.
_RUNNERS = (("uv", "run"), ("poetry", "run"), ("npx",))
# Quoted text may hold anything the shell leaves alone. Unquoted operators,
# expansions and redirections stay unrecognized.
_WORD = r"""(?:[A-Za-z0-9_.:/=-]|'[^'\n]*'|"[^"$\x60\\\n]*")+"""
_WORDS = re.compile(rf"{_WORD}(?: +{_WORD})*")
_CD = re.compile(rf"cd +{_WORD} *&& *")
_READERS = {
    "ls",
    "pwd",
    "cat",
    "head",
    "tail",
    "wc",
    "grep",
    "rg",
    "stat",
    "which",
    "diff",
}
_GIT_READERS = {"status", "diff", "log", "show", "rev-parse", "ls-files", "blame"}
# Options that let a reader write a file or start another program.
# Git accepts shortened names, so match from the first unambiguous letters.
_ACTIVE_OPTION = re.compile(r"--(?:outp|ext-d|textc|hostname-bin|pre(?:=|$))")
_JOIN = re.compile(r" *(?:&&|\|\||\||;) *")
_DISCARD = re.compile(r" 2>(?:&1|/dev/null)(?= |$)")
_SKIP = {
    "--help",
    "-h",
    "-V",
    "--version",
    "--collect-only",
    "--collectonly",
    "--co",
    "--fixtures",
    "--showfixtures",
    "--fixtures-per-test",
    "--markers",
    "--setup-plan",
    "--trace-config",
    "--fix",
    "--fix-only",
    "--add-noqa",
    "--show-files",
    "--show-settings",
    "--dry-run",
    "--if-present",
    "--show-config",
    "--showConfig",
    "--exit-zero",
    "--listFilesOnly",
}
_MUTATIONS = {"delegate_task", "execute_code", "write_file", "patch"}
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


# Tools outside OBSERVE, such as MCP servers, can also edit files. Assume they do
# unless the tool is known or named as a reader.
_PASSIVE = {
    "clarify",
    "hyperfocus_check",
    "memory",
    "skill_view",
    "skills_list",
    "text_to_speech",
    "vision_analyze",
}
_READ_VERBS = {
    "read",
    "get",
    "list",
    "search",
    "find",
    "fetch",
    "query",
    "view",
    "show",
}
_WRITE_VERBS = {
    *("write", "edit", "create", "update", "delete", "remove", "move", "rename"),
    *("patch", "replace", "insert", "append", "save", "apply", "set", "put"),
    *("run", "exec", "execute", "install", "upload"),
}


def may_change(name):
    if not isinstance(name, str):
        return True
    if name in OBSERVE or name in _PASSIVE or name.startswith("browser_"):
        return False
    # A server name says nothing about the tool it offers.
    tool = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", name.rsplit("__", 1)[-1])
    words = set(re.findall(r"[a-z]+", tool.lower()))
    return not words & _READ_VERBS or bool(words & _WRITE_VERBS)


def _command(args):
    cmd = args.get("command")
    if args.get("background") or not isinstance(cmd, str) or len(cmd) > 2048:
        return None
    return cmd


def reads_only(args):
    """True when every part of the command is a known reader."""
    cmd = _command(args)
    if cmd is None:
        return False
    for part in _JOIN.split(_CD.sub("", _DISCARD.sub("", cmd), count=1)):
        if not _WORDS.fullmatch(part):
            return False
        words = shlex.split(part)
        if any(_ACTIVE_OPTION.match(word) for word in words):
            return False
        if words[0] not in _READERS and not (
            words[0] == "git" and len(words) > 1 and words[1] in _GIT_READERS
        ):
            return False
    return True


def check_name(args):
    cmd = _command(args)
    if cmd is None:
        return None
    if prefix := _CD.match(cmd):
        cmd = cmd[prefix.end() :]
    if not _WORDS.fullmatch(cmd):
        return None
    parts = tuple(shlex.split(cmd))
    for runner in _RUNNERS:
        if parts[: len(runner)] == runner:
            parts = parts[len(runner) :]
            break
    if not parts:
        return None
    program = parts[0]
    if "/bin/" in program or "/.bin/" in program:
        program = program.rsplit("/", 1)[-1]
    if re.fullmatch(r"python3?(?:\.\d+)?", program):
        program = "python"
    parts = (program, *parts[1:])
    if any(word.split("=", 1)[0] in _SKIP for word in parts):
        return None
    # Short for --exit-zero, which reports success whatever it finds.
    if program == "ruff" and any(re.fullmatch(r"-[a-z]*e[a-z]*", w) for w in parts):
        return None
    if parts[:2] == ("tsc", "--noEmit") and (
        "false" in parts or parts.count("--noEmit") > 1
    ):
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


def _arguments(args, *fields):
    # Requiring a matching call ID alone is insufficient for a reused ID or
    # a rewritten command. Retain no command, directory or file names.
    values = tuple(args.get(field) for field in fields)
    if all(value is None or type(value) in (str, int, bool) for value in values):
        return hash(tuple((type(value), value) for value in values))
    return None


@dataclass
class Evidence:
    searches: bool = False
    pages: bool = False
    terminal: int | None = None
    browser: int | None = None
    version: int = 0
    running: dict[int, tuple[int, str, int]] = field(default_factory=dict)
    reading: dict[int, int] = field(default_factory=dict)
    mutating: set[int] = field(default_factory=set)
    uncertain: bool = False
    seen: set[int] = field(default_factory=set)
    checks: dict[str, int] = field(default_factory=dict)
    full: set[int] = field(default_factory=set)
    partial: set[int] = field(default_factory=set)
    incomplete: bool = False

    def invalidate(self):
        self.version += 1
        self.checks.clear()
        self.terminal = None
        self.reading.clear()
        self.full.clear()
        self.partial.clear()

    def begin(self, event):
        token = _call_id(event)
        if event.tool_name in {"read_file", "terminal"}:
            if token in self.seen or len(self.seen) >= 512:
                # Two starts with the same identity make both results
                # ambiguous. Never replace a pending call with a fresh one.
                self.incomplete = True
                self.running.pop(token, None)
                self.reading.pop(token, None)
                if event.tool_name == "terminal":
                    self.invalidate()
                    self.uncertain = True
                return
            self.seen.add(token)
        if event.tool_name == "terminal":
            if reads_only(event.args):
                return
            label = check_name(event.args)
            args = _arguments(event.args, "command", "workdir", "cwd", "background")
            if not label or args is None:
                self._mutation_started(token)
                return
            # A new independent run replaces the previous result. Concurrent
            # runs with this label share the worst outcome until they finish.
            if not any(
                pair[:2] == (self.version, label) for pair in self.running.values()
            ):
                self.checks.pop(label, None)
            self.terminal = None
            if len(self.running) < 32:
                self.running[token] = (self.version, label, args)
            else:
                self.incomplete = True
                self.uncertain = True
        elif event.tool_name == "read_file":
            args = _arguments(event.args, "path", "offset", "limit")
            if len(self.reading) < 32 and args is not None:
                self.reading[token] = args
            else:
                self.incomplete = True
        elif event.tool_name == "browser_exec":
            self.browser = None
        elif event.tool_name in _MUTATIONS:
            self._mutation_started(token)

    def _mutation_started(self, token):
        self.invalidate()
        if token in self.mutating or len(self.mutating) >= 32:
            self.incomplete = True
            self.uncertain = True
        else:
            self.mutating.add(token)

    def observe(self, event, data, edits):
        name = event.tool_name
        token = _call_id(event)
        if name in _MUTATIONS:
            self.mutating.discard(token)
            self.invalidate()
        if (
            name == "terminal"
            and token not in self.running
            and token not in self.mutating
            and reads_only(event.args)
            and data
            and _exit(data) is not None
        ):
            # Looking at the result leaves earlier checks valid.
            return
        if name == "terminal":
            began = self.running.pop(token, None)
            self.mutating.discard(token)
            code = _exit(data) if data else None
            self.terminal = None
            label = check_name(event.args)
            args = _arguments(event.args, "command", "workdir", "cwd", "background")
            if event.args.get("background") or (
                data
                and any(
                    data.get(key)
                    for key in (
                        "background",
                        "running",
                        "timeout",
                        "timed_out",
                        "cancelled",
                    )
                )
            ):
                self.uncertain = True
                self.incomplete = True
            if not label:
                self.invalidate()
                if began is None and not self.uncertain and not self.mutating:
                    self.terminal = code
            elif (
                self.mutating or self.uncertain or began != (self.version, label, args)
            ):
                if self.checks.get(label) == 0:
                    self.checks.pop(label)
                self.incomplete = True
            elif code is None:
                self.incomplete = True
            else:
                self.terminal = code
                if edits and not self.checks.get(label):
                    self.checks[label] = code
            return
        if name == "read_file":
            began = self.reading.pop(token, None)
            if (
                began is not None
                and data
                and not self.mutating
                and not self.uncertain
                and began == _arguments(event.args, "path", "offset", "limit")
            ):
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
                    and r.get("success", True) is True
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
        if self.mutating:
            out.append("Possible change still running. Recheck the final version.")
        if self.terminal is not None:
            out.append(f"Terminal exit {self.terminal}.")
        if self.browser is not None:
            out.append(
                f"Browser exit {self.browser}. Confirm the actual state before retrying."
            )
        if self.incomplete:
            out.append("Some observations are incomplete.")
        return out
