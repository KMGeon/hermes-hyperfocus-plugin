import json
from types import SimpleNamespace

from hermes_sdk import middleware, tool, turn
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


def start(
    host,
    tid="turn1",
    text="자료를 정리하고 검증해 줘",
    platform="cli",
    history=0,
    edited=True,
):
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
        {
            "session_id": "demo",
            "turn_id": tid,
            "tool_name": "write_file",
            "args": {"path": path},
            "result": json.dumps({"bytes_written": 5, "resolved_path": path}),
            "status": "error" if error else "ok",
            "tool_call_id": "write-" + tid,
        },
    )


def verify(host, text=TEXT, attempt=0, files=("report.md",)):
    [result] = host.fire_hook(
        turn.before_verify,
        dict(
            SESSION,
            coding=False,
            attempt=attempt,
            changed_paths=list(files),
            final_response=text,
        ),
    )
    return result


def todo(host, pending=1, revision=1, tid="turn1", **extra):
    summary = {
        "pending": pending,
        "in_progress": 0,
        "cancelled": 0,
        "completed": 1,
        "total": pending + 1,
    }
    data = dict(revision=revision, summary=summary, **extra)
    host.fire_hook(
        tool.finished,
        {
            "session_id": "demo",
            "turn_id": tid,
            "tool_name": "todo_list",
            "args": {},
            "result": json.dumps(data),
            "tool_call_id": f"call-{revision}",
            "status": "ok",
        },
    )


def request(host, count, tid="turn1"):
    ctx = middleware.MiddlewareContext(
        "hyperfocus",
        host.services.session.to_session_service(),
        host.services.to_services(),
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
