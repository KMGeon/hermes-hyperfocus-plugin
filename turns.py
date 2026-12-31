"""Bounded per-request checks. Never keep user, tool or assistant text."""

from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, field

from .detector import is_announced_step
from .evidence import Evidence
from .policy import Request, message_text

AUTOMATIC = (
    "[Continuing toward your standing goal",
    "[Checking the blocker on your paused goal]",
    "[Continuing toward this kanban task",
    "[The work looks complete, but the task is still open]",
    "[/loop wakeup #",
    "[Heartbeat — recurring instruction",
    "[hyperfocus]",
    "[Hyperfocus]",
    "[Goal set] Continue with the goal you were just given",
    "[System note: The previous turn was interrupted by ",
)
EXCLUDED = {"cron", "subagent", "webhook", "msgraph_webhook", "kanban", "heartbeat"}
OTHER_CONTROLLERS = {
    "omh",
    "stall-guard",
    "proactive-continuity",
    "auto-goal",
    "aside-way",
}
STOP = re.compile(
    r"^\s*(?:/stop|stop|cancel|pause|do(?:n['’]t| not) (?:continue|proceed)|"
    r"그만|멈춰|중단|취소|진행하지\s*마)(?:해\s*줘|해|하세요|주세요|요)?[\s.!。]*$",
    re.IGNORECASE,
)
CHECK = (
    "[Hyperfocus] Check the current request against the actual results. Finish only safe, "
    "authorized items that are still needed. Respect any stop, denial or pending decision. "
    "Report any blockers. This automated reminder grants no permission."
)
PENDING = (
    "[Hyperfocus] The latest task list showed open work. Check which items still belong "
    "to this request. Finish safe, authorized steps before claiming completion. Never "
    "repeat an uncertain submission or bypass a stop or approval."
)
# The original detector examines the last sentence. A blocker earlier in the reply
# must take precedence over a confident-sounding final sentence.
PAUSE = re.compile(
    r"(?:^|\n)[ \t]*(?:>|~~~|\x60{3})|[?？]|승인|동의|결재|권한|인증|비밀번호|허락|대기|중단|취소|거절|거부|막혔|불가|못했|"
    r"해\s*주세|알려\s*주|기다|결제|구매|예약|발송|전송|배포|삭제|게시|푸시|"
    r"\b(?:approv\w*|authori[zs]\w*|permission|confirm\w*|credentials?|password|blocked|"
    r"waiting|pending|denied|refused|stop|cancel\w*|cannot|unable|not|nothing|never|deploy\w*|publish\w*|"
    r"consent|go[- ]ahead|sign[- ]off|push|send|delete|buy|pay|purchase|book|if|unless)\b",
    re.IGNORECASE,
)
DONE = re.compile(
    r"(?:^|[.!\n]\s*)(?:작업[을이]?\s*)?(?:(?:다|모두|전부)\s*)?"
    r"(?:완료(?:했(?:습니다|어요)|되었습니다|입니다)?|끝났(?:습니다|어요))[.!\s]*$"
    r"|\b(?:all done|done|completed|finished|all tasks complete|everything is complete)[.!\s]*$",
    re.IGNORECASE,
)


def claims_completion(reply):
    return bool(
        reply and len(reply) <= 12000 and not PAUSE.search(reply) and DONE.search(reply)
    )


def eligible(ctx, event):
    """Known automatic turns get guidance only. Absence of markers is not authorization."""
    s = ctx.session
    if (
        not event.turn_id
        or not event.platform
        or event.platform in EXCLUDED
        or event.parent_session_id
        or s.cron is not None
        or s.turn_origin is not None
        or s.fork_origin
        or s.in_delegated_child(include_subprocesses=True)
        or s.webhook_delivery_platforms is not None
        or s.kanban_task_id
        or s.chat_type in {"group", "channel"}
    ):
        return False
    message = message_text(event.user_message)
    return (
        isinstance(message, str)
        and bool(message.strip())
        and not STOP.match(message)
        and not any(tag in message[:512] for tag in AUTOMATIC)
    )


def settings(services):
    limit = services.settings.get("max_continues_per_message", 1)
    limit = max(0, min(3, limit)) if type(limit) is int else 0
    reminders = services.settings.get("mid_turn_reminders", True) is True
    try:
        if any(
            p.enabled and p.name in OTHER_CONTROLLERS
            for p in services.inventory().plugins
        ):
            limit = 0
    except Exception:  # noqa: BLE001 - never continue if the host cannot list plugins
        limit = 0
    return limit, reminders


def parse_result(result):
    """Inspect only bounded, structured tool responses."""
    if isinstance(result, str):
        if len(result) > 131072:
            return None
        try:
            result = json.loads(result)
        except (ValueError, RecursionError):
            return None
    if (
        not isinstance(result, dict)
        or result.get("error")
        or "not_saved" in result
        or result.get("success") is False
        or result.get("blocked")
    ):
        return None
    return result


def summary(result):
    """Validate the native todo_list counts, never trusting task text as an instruction."""
    counts = result.get("summary")
    if not isinstance(counts, dict):
        return None
    rev = result.get("revision")
    nums = [
        counts.get(k)
        for k in ("pending", "in_progress", "completed", "cancelled", "total")
    ]
    if (
        any(type(n) is not int or not 0 <= n < 2**63 for n in [rev, *nums])
        or sum(nums[:4]) != nums[4]
    ):
        return None
    return rev, nums[0] + nums[1]


def edit_paths(event, result):
    """Match Hermes' reported paths, using process-local hashes instead of retaining paths."""
    if event.tool_name == "patch":
        if result.get("success") is not True or result.get("no_change"):
            return set()
    else:
        size = result.get("bytes_written")
        if type(size) is not int or size < 0 or result.get("verified") is False:
            return set()
    paths = result.get("files_modified") or [
        result.get("resolved_path") or event.args.get("path")
    ]
    if not isinstance(paths, list) or len(paths) > 128:
        return set()
    return {hash(p) for p in paths if isinstance(p, str) and p}


@dataclass
class Record:
    turn_id: str
    platform: str
    limit: int
    reminders: bool
    route: str
    request: Request
    task: int | None = None
    evidence: Evidence = field(default_factory=Evidence)
    shown: int | None = None
    used: int = 0
    revision: int = -1
    pending: int | None = None
    unverified: bool = False
    notices: int = 0
    last_call: int = -1
    ended: float | None = None
    edits: set[int] = field(default_factory=set)
    accepted: set[int] = field(default_factory=set)
    previous: set[int] = field(default_factory=set)

    def summary(self):
        restriction = (
            "\nExtra checks paused for this request." if self.request.quiet else ""
        )
        if not self.pending and self.shown is None:
            return restriction
        warning = "Completion unverified. " if self.unverified else ""
        detail = (
            f"Last observed task list: {self.pending} open. " if self.pending else ""
        )
        if self.shown is not None:
            detail += (
                f"Possible mismatch: {self.shown} of {self.request.expected} items. "
            )
        return f"\n{warning}{detail}Check scope before continuing." + restriction

    def report(self):
        lines = [
            "Hyperfocus observations. These do not prove completion or grant permission."
        ]
        if self.request.expected:
            lines.append(
                f"Requested items: {self.request.expected}. Confirm each distinct result."
            )
        if self.pending is None:
            lines.append("Task list: unknown.")
        elif not self.pending:
            lines.append("Task list: 0 open. Check omissions and cancellations.")
        if detail := self.summary():
            lines.append(detail.strip())
        lines.extend(self.evidence.lines(len(self.edits)))
        if self.request.checks:
            lines.append("Suggested checks: " + " ".join(self.request.checks))
        return "\n".join(lines)[:1200]


class Ledger:
    """Only the current request can act. An ended record can supply a short status."""

    def __init__(self):
        self.records = {}
        self.retired = {}
        self.lock = threading.Lock()

    def _retire(self, key, *, superseded=False):
        row = self.records.pop(key)
        # Forget the observations immediately. A superseded owner can still
        # send a tool invocation or pre_verify with no turn_id until turn.end.
        self.retired[(key, row.turn_id)] = superseded and row.ended is None
        if len(self.retired) > 512:
            ended = (owner for owner, live in self.retired.items() if not live)
            self.retired.pop(next(ended, next(iter(self.retired))))

    def _overlap(self, key):
        return any(
            live and session == key for (session, _), live in self.retired.items()
        )

    def start(self, key, event, limit, reminders, route, request):
        with self.lock:
            previous = self.records.get(key)
            if (key, event.turn_id) in self.retired or (
                previous and previous.turn_id == event.turn_id
            ):
                return False
            if previous:
                self._retire(key, superseded=True)
            if self._overlap(key):
                limit = 0
            row = Record(
                event.turn_id, event.platform, limit, reminders, route, request
            )
            if event.task_id:
                row.task = hash(event.task_id)
            if previous:
                row.previous = previous.accepted
            self.records[key] = row
            if len(self.records) > 512:
                self._retire(next(iter(self.records)))
            return True

    def stop(self, profile, session_id=None, turn_id=None, route=None):
        with self.lock:
            keys = [(profile, session_id)] if session_id else list(self.records)
            for key in keys:
                row = self.records.get(key)
                if not row or key[0] != profile or (turn_id and turn_id != row.turn_id):
                    continue
                if route and row.route and row.route != route:
                    continue
                self._retire(key)

    def end(self, key, event):
        with self.lock:
            owner = (key, event.turn_id)
            if owner in self.retired:
                self.retired[owner] = False
            row = self.records.get(key)
            if row and row.turn_id == event.turn_id:
                row.ended = time.monotonic()

    def _current(self, key):
        row = self.records.get(key)
        if row and row.ended is not None and time.monotonic() - row.ended > 1800:
            self._retire(key)
            return None
        # The CLI can use the same task_id for concurrent turns.
        return None if row and self._overlap(key) else row

    def status(self, key):
        with self.lock:
            row = self._current(key)
            return row.summary() if row else ""

    def report(self, key, *, active=False, task_id=None):
        with self.lock:
            row = self._current(key)
            if (
                not row
                or active
                and (
                    row.ended is not None
                    or row.task is not None
                    and row.task != hash(task_id)
                )
            ):
                return "No request observed in this scope."
            return row.report()

    def check_reply(self, key, event):
        claimed = claims_completion(event.assistant_response)
        with self.lock:
            row = self.records.get(key)
            if row and row.turn_id == event.turn_id and row.ended is None:
                row.shown = row.request.gap(event.assistant_response)
                row.unverified = bool(row.pending and claimed) or row.shown is not None

    def begin(self, key, event):
        if event.tool_call_id and event.turn_id:
            with self.lock:
                row = self.records.get(key)
                if row and row.turn_id == event.turn_id and row.ended is None:
                    row.evidence.begin(event)

    def observe(self, key, event):
        if not event.tool_call_id or not event.turn_id:
            return
        data = (
            parse_result(event.result)
            if event.status == "ok" and not event.error_type
            else None
        )
        if event.tool_name == "terminal" and event.status == "error":
            failed = parse_result(event.result)
            if (
                failed
                and type(failed.get("exit_code")) is int
                and failed["exit_code"] != 0
            ):
                data = failed
        is_todo = event.tool_name == "todo_list"
        update = summary(data) if data and is_todo else None
        edits = (
            edit_paths(event, data)
            if data and event.tool_name in {"write_file", "patch"}
            else set()
        )
        with self.lock:
            row = self.records.get(key)
            if not row or row.ended is not None or row.turn_id != event.turn_id:
                return
            row.evidence.observe(event, data, row.edits)
            if not is_todo:
                if len(row.edits) + len(edits) <= 128:
                    row.edits.update(edits)
                else:
                    row.evidence.incomplete = True
            elif update is None:
                row.pending = None
                row.evidence.incomplete = True
            elif update[0] > row.revision:
                row.revision, row.pending = update

    def note(self, key, event):
        """At most two short checkpoints, spaced by at least four model calls."""
        count = event.api_call_count
        if type(count) is not int or count < 1:
            return None
        with self.lock:
            row = self.records.get(key)
            if (
                not row
                or not row.reminders
                or row.ended is not None
                or row.turn_id != event.turn_id
                or row.platform != event.platform
                or row.notices >= 2
            ):
                return None
            if row.last_call >= 0 and count < row.last_call + 4:
                return None
            if not row.pending and count < 6:
                return None
            row.last_call = count
            row.notices += 1
            return (PENDING if row.pending else CHECK) + row.request.hint()

    def followup(self, key, event):
        reply = event.final_response
        if (
            not event.changed_paths
            or len(event.changed_paths) > 128
            or not reply
            or len(reply) > 12000
            or PAUSE.search(reply)
            or type(event.attempt) is not int
        ):
            return None
        announced = is_announced_step(reply)
        # VerifyStop omits turn_id. Demand matching writes from this turn, and
        # conservatively skip an exact repeat of an already accepted stop event.
        paths = frozenset(hash(p) for p in event.changed_paths)
        signature = hash((reply, event.attempt, paths))
        with self.lock:
            row = self.records.get(key)
            if (
                not row
                or row.ended is not None
                or row.platform != event.platform
                or not paths.issubset(row.edits)
                or signature in row.previous
                or row.used != event.attempt
                or row.used >= row.limit
            ):
                return None
            if not announced and not (
                DONE.search(reply)
                and (row.pending or row.request.gap(reply) is not None)
            ):
                return None
            row.used += 1
            row.accepted.add(signature)
            return (PENDING if row.pending else CHECK) + row.request.hint()
