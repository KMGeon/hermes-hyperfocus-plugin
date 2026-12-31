import json
from types import SimpleNamespace

import pytest
from hermes_sdk import approval, middleware, tool, turn
from hermes_sdk.testing import FakeServices, FakeSession, TestHost

SESSION = {"session_id": "demo", "platform": "cli"}
TEXT = "테스트를 돌려볼게요."


def make_host(plugin, profile="local", limit=1, conflict=False, **session):
    inventory = SimpleNamespace(plugins=[SimpleNamespace(name="omh", enabled=conflict)])
    fake = FakeSession("demo", surface="cli", **session)
    services = FakeServices(
        session=fake,
        profile=profile,
        settings={"max_continues_per_message": limit},
        inventory=lambda: inventory,
    )
    return TestHost(plugin, services=services, plugin_id="hyperfocus")


def start(host, tid="turn1", text="자료를 정리하고 검증해 줘", platform="cli", history=0, edited=True):
    result = host.fire_hook(
        turn.before_start,
        dict(
            SESSION,
            platform=platform,
            turn_id=tid,
            user_message=text,
            is_first_turn=not history,
            conversation_history=[{}] * history,
        ),
    )

    if edited:
        write(host, tid)
    return result


def write(host, tid, path="report.md", error=False):
    host.fire_hook(
        tool.finished,
        dict(
            session_id="demo",
            turn_id=tid,
            tool_name="write_file",
            args={"path": path},
            result=json.dumps({"bytes_written": 5, "resolved_path": path}),
            status="error" if error else "ok",
            tool_call_id="write-" + tid,
        ),
    )


def verify(host, text=TEXT, attempt=0, files=("report.md",)):
    [result] = host.fire_hook(
        turn.before_verify,
        dict(SESSION, coding=False, attempt=attempt, changed_paths=list(files), final_response=text),
    )
    return result


def todo(host, pending=1, revision=1, tid="turn1", **extra):
    summary = dict(pending=pending, in_progress=0, cancelled=0, completed=1, total=pending + 1)
    data = dict(revision=revision, summary=summary, **extra)
    host.fire_hook(
        tool.finished,
        dict(
            session_id="demo",
            turn_id=tid,
            tool_name="todo_list",
            args={},
            result=json.dumps(data),
            tool_call_id=f"call-{revision}",
            status="ok",
        ),
    )


def request(host, count, tid="turn1"):
    ctx = middleware.MiddlewareContext(
        "hyperfocus", host.services.session.to_session_service(), host.services.to_services()
    )
    body = {"messages": [{"role": "system", "content": "Original"}]}
    event = middleware.ModelRequest(
        request=body,
        original_request=body,
        session_id="demo",
        turn_id=tid,
        api_mode="chat_completions",
        api_call_count=count,
        platform="cli",
    )
    return host.plugin.wrappers[0].callback(ctx, event)


def test_exact_budget_and_new_turn(plugin):
    with make_host(plugin) as host:
        start(host)
        assert verify(host, "보고서를 작성했습니다.") is None
        assert verify(host)["action"] == "continue"
        assert verify(host) is None
        assert verify(host, attempt=1) is None
        host.fire_hook(turn.end, dict(SESSION, turn_id="turn1"))
        start(host, "turn2")
        assert verify(host, "I'll check the results.")["action"] == "continue"


@pytest.mark.parametrize(
    "limit,expected", [(0, 0), (1, 1), (2, 2), (3, 3), (10, 3), (-1, 0), (True, 0), ("3", 0)]
)
def test_limit(plugin, limit, expected):
    with make_host(plugin, limit=limit) as host:
        start(host)
        assert sum(bool(verify(host, attempt=i)) for i in range(5)) == expected


@pytest.mark.parametrize("platform", ["subagent", "cron", "webhook", "msgraph_webhook"])
def test_no_automatic_followup(plugin, platform):
    with make_host(plugin) as host:
        start(host, platform=platform)
        assert not verify(host)
        assert request(host, 6) is None


@pytest.mark.parametrize(
    "facts",
    [
        dict(turn_origin="delegation_result"),
        dict(delegated_child=True),
        dict(fork_origin="background_review"),
        dict(kanban_task_id="job"),
        dict(webhook_delivery_platforms=()),
        dict(conflict=True),
    ],
)
def test_noninteractive_and_conflict(plugin, facts):
    with make_host(plugin, **facts) as host:
        start(host)
        assert not verify(host)


@pytest.mark.parametrize(
    "text",
    [
        "승인이 있어야 합니다. 그다음 배포할게요.",
        "비밀번호가 필요합니다. 확인하겠습니다.",
        "Waiting for approval. I'll check again.",
        "I'll publish the report.",
        "I'll send the email.",
        "Are you sure?\nI'll run it.",
        "확인해 주세요. 결과를 확인할게요.",
        "x" * 20000 + "\n이제 실행할게요.",
    ],
)
def test_no_permission_by_announcement(plugin, text):
    with make_host(plugin) as host:
        start(host)
        assert not verify(host, text)


def test_conflicting_attempt_duplicate_start_and_cross_profile(plugin):
    with make_host(plugin, "one") as a, make_host(plugin, "two") as b:
        start(a)
        assert not verify(b)
        assert not verify(a, attempt=1)
        assert verify(a)
        start(a)
        assert not verify(a)
        start(b)
        assert verify(b)


def test_stop(plugin):
    with make_host(plugin) as host:
        start(host)
        host.fire_hook(
            approval.requested, dict(SESSION, turn_id="turn1", surface="cli", command="check")
        )
        assert not verify(host)
        assert request(host, 6) is None
        start(host, "t2")
        host.fire_hook(turn.end, dict(SESSION, turn_id="t2"))
        assert not verify(host)


def test_long_history_and_mid_turn_without_edits(plugin):
    with make_host(plugin) as host:
        assert start(host, history=30, edited=False)[0]["context"]
        assert request(host, 2) is None
        rewrite = request(host, 6)
        assert "Hyperfocus" in rewrite.request["messages"][0]["content"]
        assert request(host, 7) is None
        assert not verify(host, files=())
        assert not host.services.session.injected


def test_todo_catches_false_completion_and_non_edit_status(plugin):
    with make_host(plugin) as host:
        start(host)
        todo(host)
        assert request(host, 2, "other") is None
        assert request(host, 2)
        assert request(host, 3) is None
        assert not verify(host, "완료했습니다.", files=())
        assert verify(host, "완료했습니다.")["action"] == "continue"
        host.fire_hook(turn.end, dict(SESSION, turn_id="turn1"))
        assert "1 open" in host.run_command("hyperfocus", "status")
        assert not verify(host)
        start(host, "t2")
        assert "1 open" not in host.run_command("hyperfocus", "status")


@pytest.mark.parametrize("bad", [dict(not_saved={"count": 1}), dict(tid="stale")])
def test_incomplete_or_unrelated_summary(plugin, bad):
    with make_host(plugin) as host:
        start(host)
        todo(host, **bad)
        assert not verify(host, "All done.")
        assert request(host, 2) is None


def test_closed_list_supersedes_open_list(plugin):
    with make_host(plugin) as host:
        start(host)
        todo(host)
        todo(host, 0, revision=2)
        todo(host, 1, revision=1)
        assert request(host, 2) is None
        assert not verify(host, "완료했습니다.")


def test_opt_out_and_unknown_origin(plugin):
    with make_host(plugin) as host:
        start(host, text="[Continuing toward your standing goal: task]")
        assert not verify(host)
        start(host, "next")
        host.run_command("hyperfocus", "off")
        assert not verify(host)
        assert request(host, 6) is None
        host.run_command("hyperfocus", "on")
        assert not verify(host)


def test_overlapping_turns_never_borrow_another_turns_budget(plugin):
    # Hermes does not include a turn ID on pre_verify.
    with make_host(plugin) as host:
        start(host)
        start(host, "second")
        assert not verify(host)
        host.fire_hook(turn.end, dict(SESSION, turn_id="turn1"))
        host.fire_hook(turn.end, dict(SESSION, turn_id="second"))
        start(host, "third")
        assert verify(host)


@pytest.mark.parametrize(
    "answer",
    ["Not done.", "Nothing has been completed.", "작업이 아직 안 끝났습니다.", "아직 못 했어요."],
)
def test_no_false_positive_completion(plugin, answer):
    with make_host(plugin) as host:
        start(host)
        todo(host)
        assert not verify(host, answer)


def test_malformed_todo_invalidates_previous_count(plugin):
    with make_host(plugin) as host:
        start(host)
        todo(host)
        host.fire_hook(
            tool.finished,
            dict(
                session_id="demo",
                turn_id="turn1",
                tool_name="todo_list",
                args={},
                result="not-json",
                tool_call_id="bad",
                status="ok",
            ),
        )
        assert not verify(host, "완료했습니다.")


def test_control_events_cancel(plugin):
    from hermes_sdk import input as human_input

    with make_host(plugin) as host:
        start(host)
        host.fire_hook(
            human_input.requested, dict(SESSION, kind="clarify", request_id="q", prompt="Question")
        )
        assert not verify(host)
        start(host, "next")
        host.fire_hook(
            turn.steer_drained, dict(SESSION, turn_id="next", text="stop", stage="after_tools")
        )
        assert not verify(host)
        start(host, "last")
        host.fire_hook(
            turn.interrupted,
            dict(session_key="route", platform="cli", reason="stop", invalidation_reason="user"),
        )
        assert not verify(host)


def test_checkpoint_budget(plugin):
    with make_host(plugin) as host:
        start(host)
        assert [i for i in range(1, 24) if request(host, i)] == [6, 10]


def test_user_can_disable_checkpoints(plugin):
    with make_host(plugin) as host:
        host.services.settings.set("mid_turn_reminders", False)
        assert start(host, history=30) == [None]
        todo(host)
        assert not request(host, 6)


def test_same_step_cannot_be_spent_twice_from_parallel_callbacks(plugin):
    from concurrent.futures import ThreadPoolExecutor

    with make_host(plugin, limit=3) as host:
        start(host)
        with ThreadPoolExecutor(4) as pool:
            assert sum(bool(x) for x in pool.map(lambda _: verify(host), range(12))) == 1


@pytest.mark.parametrize("msg", ["그만", "진행하지 마", "Stop.", "Don't continue.", "취소해줘"])
def test_explicit_stop_request(plugin, msg):
    with make_host(plugin) as host:
        start(host, text=msg)
        assert not request(host, 8)
        assert not verify(host)


def test_blocked_tool_ends_nudges_even_without_approval_prompt(plugin):
    with make_host(plugin) as host:
        start(host)
        host.fire_hook(
            tool.finished,
            dict(
                session_id="demo",
                turn_id="turn1",
                tool_name="terminal",
                args={},
                result="denied",
                tool_call_id="call-3",
                status="blocked",
            ),
        )
        assert not verify(host)
        assert not request(host, 7)


def test_approval_cannot_be_reopened_by_a_replayed_turn_start(plugin):
    with make_host(plugin) as host:
        start(host)
        payload = dict(SESSION, turn_id="turn1", surface="cli", command="check")
        host.fire_hook(approval.requested, payload)
        start(host)
        assert not verify(host)
        start(host, "fresh")
        host.fire_hook(approval.requested, payload)
        assert verify(host)


def test_off_clears_counts_across_same_profile(plugin):
    with make_host(plugin) as host:
        start(host)
        todo(host)
        assert "1 open" in host.run_command("hyperfocus", "status")
        host.run_command("hyperfocus", "off")
        host.run_command("hyperfocus", "on")
        assert "1 open" not in host.run_command("hyperfocus", "status")
        start(host)
        assert not verify(host)


@pytest.mark.parametrize(
    "message",
    [
        "[Goal set] Continue with the goal you were just given",
        "[System note: The previous turn was interrupted by a restart]",
    ],
)
def test_recovery_and_goal_markers(plugin, message):
    with make_host(plugin) as host:
        start(host, text=message)
        assert not verify(host)
        assert not request(host, 8)


def test_interrupt_is_scoped_to_route(plugin):
    with make_host(plugin, key="route-one") as host:
        start(host)
        host.fire_hook(
            turn.interrupted,
            dict(session_key="route-two", platform="cli", reason="stop", invalidation_reason="user"),
        )
        assert verify(host)
        host.fire_hook(
            turn.interrupted,
            dict(session_key="route-one", platform="cli", reason="stop", invalidation_reason="user"),
        )
        assert not request(host, 7)


@pytest.mark.parametrize(
    "text",
    [
        "작업을 모두 완료했어요.",
        "모두 완료했습니다!",
        "전부 끝났습니다.",
        "All done.",
        "Everything is complete.",
    ],
)
def test_incomplete_claim_in_non_editing_task(plugin, text):
    with make_host(plugin) as host:
        start(host, edited=False)
        todo(host)
        [reply] = host.fire_hook(
            turn.reply_ready,
            dict(
                SESSION,
                turn_id="turn1",
                user_message="hello",
                assistant_response=text,
                conversation_history=[],
            ),
        )
        assert reply is None
        host.fire_hook(turn.end, dict(SESSION, turn_id="turn1"))
        assert "Completion unverified" in host.run_command("hyperfocus", "status")
        assert not host.services.session.injected
        assert not host.services.session.posts


def test_reviewed_counts_are_session_scoped(plugin):
    with make_host(plugin) as host:
        start(host)
        todo(host)
        home = host.services.to_services().profile_home
        with TestHost(plugin, services=FakeServices(session_id="other", profile_home=home)) as other:
            assert "1 open" not in other.run_command("hyperfocus", "status")


@pytest.mark.parametrize(
    "answer",
    [
        "사용자 동의가 필요합니다. 이제 실행할게요.",
        "결재가 필요합니다. 다음 단계를 하겠습니다.",
        "I need your go-ahead. I'll try again.",
        "I need consent. I'll check it.",
    ],
)
def test_waiting_for_consent_above_last_sentence(plugin, answer):
    with make_host(plugin) as host:
        start(host)
        assert not verify(host, answer)


def test_late_verify_must_match_current_turn_edit_and_not_be_a_replay(plugin):
    with make_host(plugin) as host:
        start(host)
        assert verify(host)
        host.fire_hook(turn.end, dict(SESSION, turn_id="turn1"))
        start(host, "other", edited=False)
        assert not verify(host)
        write(host, "turn1")
        assert not verify(host)
        write(host, "other", error=True)
        assert not verify(host)
        write(host, "other", "different.txt")
        assert not verify(host)
        write(host, "other")
        assert not verify(host)
        assert verify(host, "I'll run the tests.")


def test_patch_confirmation_and_noop(plugin):
    with make_host(plugin) as host:
        start(host, edited=False)
        for noop in (True, False):
            host.fire_hook(
                tool.finished,
                dict(
                    session_id="demo",
                    turn_id="turn1",
                    tool_name="patch",
                    args={},
                    status="ok",
                    tool_call_id=str(noop),
                    result={"success": True, "no_change": noop, "files_modified": ["report.md"]},
                ),
            )
            assert bool(verify(host)) is not noop
