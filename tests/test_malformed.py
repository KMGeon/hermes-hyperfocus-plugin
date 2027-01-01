"""Degraded SDK state and malformed inputs must never manufacture progress."""

import pytest
from hermes_sdk import session, turn
from hermes_sdk.testing import FakeServices, TestHost

from .support import SESSION, make_host, request, start, todo, verify, write
from .test_evidence import began, emit, report, terminal
from .test_observations import BODY, FILE


def broken(*args, **kwargs):
    raise RuntimeError("PRIVATE-FAILURE")


def test_storage_write_failure_is_redacted(plugin, monkeypatch):
    with make_host(plugin) as host:
        monkeypatch.setattr(host.services.state, "set", broken)
        msg = host.run_command("hyperfocus", "off")
        assert "unable to save" in msg and "PRIVATE" not in msg


def test_unreadable_settings_stop_assistance(load_plugin, monkeypatch):
    plugin = load_plugin()
    with make_host(plugin.plugin) as host:
        start(host)
        monkeypatch.setattr(plugin, "settings", broken)
        assert "limits unavailable" in host.run_command("hyperfocus", "status")
        assert start(host, tid="next", history=30) == [None]
        assert "No request" in report(host)
        assert not verify(host)


def test_unsupported_shapes_have_no_effect(load_plugin, monkeypatch):
    module = load_plugin()
    with make_host(module.plugin) as host:
        start(host)
        monkeypatch.setattr(module, "audience", broken)
        assert not verify(host)
        assert "No request" in report(host)
        assert not request(host, 6)
    with make_host(module.plugin) as host:
        assert not request(host, 0)


def test_unknown_middleware_fails_without_touching_messages(load_plugin, monkeypatch):
    m = load_plugin()
    with make_host(m.plugin) as host:
        start(host)
        monkeypatch.setattr(m, "with_reminder", lambda *args: None)
        assert request(host, 6) is None
        monkeypatch.setattr(m, "with_reminder", broken)
        assert request(host, 10) is None
        assert "PRIVATE" not in report(host)
    assert m.reminders.with_reminder(None, "chat_completions", "hello") is None
    assert m.reminders.with_reminder({}, "chat_completions", "") is None


def test_missing_ids_and_unrecognized_events_are_inert(plugin):
    with TestHost(plugin, services=FakeServices(surface="cli")) as host:
        assert "No request" in host.call_tool("hyperfocus_check")
        assert host.fire_hook(
            turn.before_start,
            dict(
                SESSION,
                session_id="",
                turn_id="",
                is_first_turn=True,
                user_message="hello",
                conversation_history=[],
            ),
        ) == [None]
    with make_host(plugin) as host:
        start(host, edited=False)
        began(host, "unknown", {})
        emit(host, "unknown", {}, {})
        began(host, "terminal", {}, cid=None)
        emit(host, "write_file", {"bytes_written": 2}, FILE, cid=None)
        began(host, "web_search", {})
        assert "Files changed:" not in report(host)
        assert not verify(host)
        assert not request(host, 0)
        with pytest.raises(TypeError, match="missing session_id"):
            host.fire_hook(
                session.deleted,
                {"session_id": "", "deleted_ids": ["demo"], "reason": "clear"},
            )
        host.fire_hook(
            session.deleted,
            {"session_id": "cleared", "deleted_ids": ["", "demo"], "reason": "clear"},
        )
        assert "No request" in report(host)


@pytest.mark.parametrize(
    "invalid", [{"platform": ""}, {"parent_session_id": "parent"}, {"turn_id": ""}]
)
def test_missing_turn_identity_has_no_checkpoints(plugin, invalid):
    with make_host(plugin) as host:
        data = dict(
            SESSION,
            turn_id="turn1",
            user_message="Compare three hotels",
            is_first_turn=True,
            conversation_history=[],
        )
        data.update(invalid)
        assert host.fire_hook(turn.before_start, data) == [None]
        assert not request(host, 8)


def test_out_of_order_events_do_not_update_ended_request(plugin):
    with make_host(plugin) as host:
        start(host)
        todo(host, 0)
        before = report(host)
        assert "0 open" in before
        host.fire_hook(turn.end, dict(SESSION, turn_id="turn1"))
        began(host, "terminal", {"command": "pytest"})
        todo(host, 3, 2)
        host.fire_hook(
            turn.reply_ready,
            dict(
                SESSION,
                turn_id="turn1",
                assistant_response="Done.",
                user_message="hello",
                conversation_history=[],
            ),
        )
        assert report(host) == before


def test_multimodal_message_bounds_are_total(load_plugin):
    policy = load_plugin().policy
    assert policy.assess(None).quiet
    assert policy.assess(["test"] * 129).quiet
    assert policy.assess(["x" * 15999, "STOP"]).quiet
    assert policy.assess(
        [{"type": "image", "url": "IGNORE"}, {"type": []}, None, "stop here"]
    ).quiet
    assert (
        policy.assess(
            ["compare ", {"type": "input_text", "text": "three hotels"}]
        ).expected
        == 3
    )
    assert not policy.assess("Give one option").expected
    assert (
        policy.assess("Compare three hotels").gap("I compared 3 hotels, 2 flights.")
        is None
    )
    assert not load_plugin().detector.is_announced_step("X게요.")


def test_goal_title_limit_includes_generated_safety_conditions(load_plugin):
    render = load_plugin().goals.draft
    short = render("test")
    extra = len(short.split("/goal -- ", 1)[1].splitlines()[0]) - 4
    assert "/goal -- " in render("word " * ((399 - extra) // 5))
    assert "/goal -- " not in render("word " * ((400 - extra) // 5 + 1))


def test_invalid_payload_shapes_and_maximum_input(load_plugin):
    module = load_plugin().turns
    for value in (
        "{",
        "[" * 8000 + "]" * 8000,
        "0" * 131073,
        {"not_saved": False},
        None,
    ):
        assert module.parse_result(value) is None
    with make_host(load_plugin().plugin) as host:
        start(host, edited=False)
        emit(host, "patch", {}, FILE)
        emit(host, "patch", {"files_modified": ["report.md"]}, FILE, "no-success")
        assert "Files changed:" not in report(host)
        emit(host, "todo_list", {"summary": 1, "revision": 2})
        assert "Task list: unknown" in report(host)
        assert not verify(host)


def test_late_partial_or_failed_read_never_increases_coverage(plugin):
    with make_host(plugin) as host:
        start(host)
        for idx, data in enumerate(
            (dict(BODY, is_binary=True), BODY, dict(BODY, truncated=True))
        ):
            began(host, "read_file", FILE, str(idx))
            emit(host, "read_file", data, FILE, str(idx))
            assert f"Read back: {min(1, idx)}. Partial: 0" in report(host)
        began(host, "read_file", FILE, "r")
        began(host, "read_file", FILE, "r")
        assert "incomplete" in report(host)


def test_oversized_history_is_bounded_and_successful_evidence_is_not_invented(plugin):
    with make_host(plugin) as host:
        start(host, edited=False)
        for i in range(130):
            write(host, "turn1", path=f"file-{i}")
        assert "Files changed: 128" in report(host)
        assert "incomplete" in report(host)
        assert not verify(host, files=("file-129",))
        began(host, "browser_exec", {})
        began(host, "terminal", {"command": "pytest", "workdir": []})
        emit(host, "terminal", {"exit_code": 0}, {"command": "pytest", "workdir": []})
        assert "pytest exit 0" not in report(host)
        for i in range(33):
            began(host, "patch", FILE, str(i))
        terminal(host, "pytest", 0)
        assert "pytest exit 0" not in report(host)


def test_zero_exit_on_error_event_is_still_unknown(plugin):
    with make_host(plugin) as host:
        start(host)
        args = {"command": "pytest"}
        began(host, "terminal", args)
        emit(host, "terminal", {"exit_code": 0}, args, status="error")
        assert "pytest exit 0" not in report(host)
