"""Reports are scoped observations. Tool output never becomes an instruction."""

import json
from itertools import count

import pytest
from hermes_sdk import session, tool, turn
from hermes_sdk.testing import FakeServices, TestHost

from .support import SESSION, make_host, start, todo, verify, write
from .test_policy import finish

TOOL = "hyperfocus_check"
PRIVATE = "NEVER-RENDER-THIS"
CALLS = count()


def report(host):
    return host.run_command("hyperfocus", "report")


def emit(host, name, data, args=None, cid="one", tid="turn1", status="ok", api=None):
    host.fire_hook(
        tool.finished,
        {
            "session_id": "demo",
            "turn_id": tid,
            "api_request_id": api,
            "tool_name": name,
            "tool_call_id": cid,
            "args": args or {},
            "result": json.dumps(data),
            "status": status,
        },
    )


def began(host, name, args, cid="one", api=None):
    host.fire_hook(
        tool.started,
        {
            "session_id": "demo",
            "turn_id": "turn1",
            "api_request_id": api,
            "tool_name": name,
            "tool_call_id": cid,
            "args": args,
        },
    )


def terminal(host, command, code, **kwargs):
    args = {"command": command, **kwargs}
    cid = f"check-{next(CALLS)}"
    began(host, "terminal", args, cid)
    emit(
        host,
        "terminal",
        {"output": PRIVATE, "exit_code": code, "error": None},
        args,
        cid,
    )


def test_general_check_is_read_only_and_active_only(plugin):
    with make_host(plugin) as host:
        assert "No request" in report(host)
        start(host, text="파일 세 개를 찾아줘 " + PRIVATE, edited=False)
        todo(host)
        assert host.is_tool_available(TOOL)
        seen = host.call_tool(TOOL)
        assert "1 open" in seen and "3" in seen and PRIVATE not in seen
        assert seen == report(host) == host.call_tool(TOOL)
        assert len(seen) <= 1200
        finish(host, "두 개를 확인했습니다.")
        assert "2 of 3" in report(host)
        assert "No request" in host.call_tool(TOOL)
        assert not host.services.session.injected and not host.services.session.posts
        start(host, "next", edited=False)
        assert "1 open" not in report(host)
        host.run_command("hyperfocus", "off")
        assert not host.is_tool_available(TOOL)
        assert "off" in report(host) and "off" in host.call_tool(TOOL)


def test_search_results_are_not_read_pages(plugin):
    with make_host(plugin) as host:
        start(host, edited=False)
        emit(
            host,
            "web_search",
            {
                "success": True,
                "data": {"web": [{"title": PRIVATE, "url": "https://example.org"}]},
            },
        )
        assert "Search results" in report(host) and "Page text received" not in report(
            host
        )
        emit(
            host,
            "web_extract",
            {"results": [{"error": "blocked", "content": "fake"}, {"content": "  "}]},
        )
        assert "Page text received" not in report(host)
        emit(
            host,
            "web_extract",
            {"results": [{"url": "https://example.org", "content": PRIVATE}]},
        )
        text = report(host)
        assert "Page text received" in text and PRIVATE not in text
        assert "verified sources" not in text.lower()


def test_readback_must_match_path_and_follow_last_edit(plugin):
    with make_host(plugin) as host:
        start(host, edited=False)
        write(host, "turn1", path=PRIVATE)
        assert "Files changed: 1" in report(host)
        file = {"content": "1|" + PRIVATE, "total_lines": 1, "truncated": False}
        began(host, "read_file", {"path": "different"})
        emit(host, "read_file", file, {"path": "different"})
        assert "Read back: 0" in report(host)
        began(host, "read_file", {"path": PRIVATE}, "partial")
        emit(
            host, "read_file", dict(file, truncated=True), {"path": PRIVATE}, "partial"
        )
        assert "Partial: 1" in report(host) and "Read back: 0" in report(host)
        began(host, "read_file", {"path": PRIVATE}, "full")
        emit(host, "read_file", file, {"path": PRIVATE}, "full")
        assert "Read back: 1" in report(host) and PRIVATE not in report(host)
        write(host, "turn1", path=PRIVATE)
        assert "Read back: 0" in report(host)


def test_late_read_is_not_a_readback_of_the_new_contents(plugin):
    with make_host(plugin) as host:
        start(host)
        args = {"path": "report.md"}
        content = {"content": "1|old", "total_lines": 1, "truncated": False}
        began(host, "read_file", args, "before")
        write(host, "turn1")
        emit(host, "read_file", content, args, "before")
        assert "Read back: 0. Partial: 0" in report(host)
        emit(host, "read_file", content, args, "no-start")
        assert "Read back: 0. Partial: 0" in report(host)


def test_clipped_line_is_only_a_partial_read(plugin):
    with make_host(plugin) as host:
        start(host)
        args = {"path": "report.md"}
        began(host, "read_file", args)
        emit(
            host,
            "read_file",
            {
                "content": "1|clipped",
                "total_lines": 1,
                "truncated": False,
                "truncated_lines": True,
            },
            args,
        )
        assert "Read back: 0. Partial: 1" in report(host)


@pytest.mark.parametrize("api", [None, "new"])
def test_reused_call_id_cannot_certify_a_new_version(plugin, api):
    with make_host(plugin) as host:
        start(host)
        args = {"command": "pytest"}
        old = "old" if api else None
        began(host, "terminal", args, "reused", api=old)
        write(host, "turn1")
        began(host, "terminal", args, "reused", api=api)
        emit(host, "terminal", {"exit_code": 0}, args, "reused", api=old)
        assert "pytest exit 0" not in report(host)
        emit(host, "terminal", {"exit_code": 1}, args, "reused", api=api)
        if api:
            assert "pytest exit 1" in report(host)
        else:
            assert "incomplete" in report(host)
            assert "Checks after edits: unconfirmed" in report(host)


def test_reused_read_id_cannot_confirm_the_new_version(plugin):
    with make_host(plugin) as host:
        start(host)
        args = {"path": "report.md"}
        began(host, "read_file", args, api="old")
        write(host, "turn1")
        began(host, "read_file", args, api="new")
        file = {"content": "1|old", "total_lines": 1, "truncated": False}
        emit(host, "read_file", file, args, api="old")
        assert "Read back: 0" in report(host)
        emit(host, "read_file", dict(file, content="1|new"), args, api="new")
        assert "Read back: 1" in report(host)


def test_earlier_parallel_success_cannot_hide_a_different_failure(plugin):
    with make_host(plugin) as host:
        start(host)
        a, b = {"command": "pytest tests/a"}, {"command": "pytest tests/b"}
        began(host, "terminal", a, "a")
        began(host, "terminal", b, "b")
        emit(host, "terminal", {"exit_code": 1}, b, "b", status="error")
        emit(host, "terminal", {"exit_code": 0}, a, "a")
        assert "pytest exit 1" in report(host)
        terminal(host, "pytest", 0)
        assert "pytest exit 0" in report(host) and "pytest exit 1" not in report(host)


def test_latest_unknown_browser_outcome_clears_old_status(plugin):
    with make_host(plugin) as host:
        start(host, edited=False)
        emit(host, "browser_exec", {"success": True, "exit_code": 0})
        assert "Browser exit 0" in report(host)
        emit(host, "browser_exec", {"error": "uncertain"}, cid="second", status="error")
        assert "Browser exit 0" not in report(host)


@pytest.mark.parametrize(
    ("command", "label"),
    [
        ("pytest -q tests", "pytest"),
        ("python -m pytest", "pytest"),
        ("ruff check .", "ruff"),
        ("npm test", "npm test"),
        ("npm run build", "npm run build"),
        ("tsc --noEmit", "tsc"),
    ],
)
def test_only_finished_foreground_check_after_edit_counts(plugin, command, label):
    with make_host(plugin) as host:
        start(host)
        terminal(host, command, 0)
        assert f"{label} exit 0" in report(host)
        write(host, "turn1")
        assert f"{label} exit 0" not in report(host)
        args = {"command": command}
        began(host, "terminal", args)
        write(host, "turn1")
        emit(host, "terminal", {"exit_code": 0, "output": PRIVATE}, args)
        assert f"{label} exit 0" not in report(host)
        terminal(host, command, 1)
        assert f"{label} exit 1" in report(host)
        assert PRIVATE not in report(host)
        emit(host, "delegate_task", {"status": "completed"})
        assert f"{label} exit 1" not in report(host)


@pytest.mark.parametrize(
    ("command", "kwargs"),
    [
        ("pytest | tail", {}),
        ("pytest || true", {}),
        ("pytest; echo ok", {}),
        ("pytest &", {}),
        ("pytest --collect-only", {}),
        ("npm test", {"background": True}),
        ("ruff check --fix .", {}),
        ("pytest --version", {}),
        ("pytest\ntrue", {}),
        ("npm run verify", {}),
        ("pytest $(echo hi)", {}),
    ],
)
def test_untrusted_or_partial_checks_never_prove_tests(plugin, command, kwargs):
    with make_host(plugin) as host:
        start(host)
        terminal(host, command, 0, **kwargs)
        assert "Checks after edits: unconfirmed" in report(host)


def test_ignore_unstarted_and_bad_events(plugin):
    with make_host(plugin) as host:
        start(host)
        args = {"command": "pytest"}
        emit(host, "terminal", {"exit_code": 0}, args)
        assert "pytest exit 0" not in report(host)
        for result in (
            {"exit_code": True},
            {"exit_code": 0, "truncated": True},
            {"exit_code": 0, "error": "partial"},
        ):
            cid = f"case-{next(CALLS)}"
            began(host, "terminal", args, cid)
            emit(host, "terminal", result, args, cid)
            assert "pytest exit 0" not in report(host)
        emit(host, "browser_exec", {"success": True, "exit_code": 0, "output": PRIVATE})
        assert "Browser exit 0" in report(host) and PRIVATE not in report(host)
        assert "completed" not in report(host).lower()


def test_unrelated_profile_or_task_never_sees_report(plugin):
    with make_host(plugin, "alpha") as host, make_host(plugin, "beta") as other:
        host.fire_hook(
            turn.before_start,
            dict(
                SESSION,
                turn_id="aa",
                task_id="task1",
                user_message="hello",
                is_first_turn=True,
                conversation_history=[],
            ),
        )
        todo(host, tid="aa")
        assert "1 open" in host.call_tool(TOOL, task_id="task1")
        assert "1 open" not in host.call_tool(TOOL, task_id="other")
        assert "1 open" not in report(other)
        assert "1 open" not in other.call_tool(TOOL)
        with TestHost(
            plugin,
            services=FakeServices(
                session_id="foreign",
                profile_home=host.services.to_services().profile_home,
            ),
        ) as foreign:
            assert "1 open" not in report(foreign)


@pytest.mark.parametrize(
    ("event", "data"),
    [
        (session.compacted, {"session_id": "new", "old_session_id": "demo"}),
        (
            session.deleted,
            {"session_id": "another", "reason": "archived", "deleted_ids": ["demo"]},
        ),
    ],
)
def test_clear_old_turn_on_session_change(plugin, event, data):
    with make_host(plugin) as host:
        start(host)
        todo(host)
        host.fire_hook(event, data)
        assert "1 open" not in report(host) and not verify(host)
        assert "No request" in report(host)


def test_report_expires(plugin, monkeypatch):
    import time

    now = time.monotonic()
    with make_host(plugin) as host:
        start(host)
        todo(host)
        finish(host, "done")
        assert "1 open" in report(host)
        monkeypatch.setattr(time, "monotonic", lambda: now + 1900)
        assert "No request" in report(host)


def test_failure_cannot_hide_behind_an_older_success(plugin):
    with make_host(plugin) as host:
        start(host)
        terminal(host, "pytest", 0)
        args = {"command": "pytest"}
        began(host, "terminal", args, "failing")
        emit(
            host,
            "terminal",
            {"exit_code": 1, "output": PRIVATE},
            args,
            cid="failing",
            status="error",
        )
        assert "pytest exit 0" not in report(host)
        assert "pytest exit 1" in report(host)
        assert PRIVATE not in report(host)


def test_failed_read_cannot_promote_a_previous_write(plugin):
    with make_host(plugin) as host:
        start(host, edited=False)
        emit(
            host,
            "write_file",
            {"success": False, "bytes_written": 100, "resolved_path": "report.md"},
        )
        assert "Files changed:" not in report(host)
        assert not verify(host)


def test_incomplete_data_never_reaches_tool_as_success(plugin):
    with make_host(plugin) as host:
        start(host, edited=False)
        emit(host, "web_extract", {"success": False, "results": [{"content": PRIVATE}]})
        assert "Page text received" not in report(host)
        emit(host, "todo_list", {"revision": 1, "summary": {"total": 1, "pending": 5}})
        assert "Task list: unknown" in report(host)
        assert "incomplete" in report(host)


def test_duplicate_completion_and_overflow_cannot_forge_current_check(plugin):
    with make_host(plugin) as host:
        start(host)
        args = {"command": "pytest"}
        began(host, "terminal", args)
        emit(host, "terminal", {"exit_code": 1}, args)
        emit(host, "terminal", {"exit_code": 0}, args)
        assert "pytest exit 0" not in report(host)
        todo(host, pending=10**80)
        assert "Task list: unknown" in report(host)


def test_mixed_profile_restriction_is_visible_in_status(plugin):
    with make_host(plugin) as host:
        start(host, text="수정하고 추가 검증 없이 끝내")
        assert "paused" in host.run_command("hyperfocus", "status").lower()
        assert not verify(host)
