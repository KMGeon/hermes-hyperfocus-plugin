"""Real Hermes requests against the installed ZIP. Only the provider is scripted."""

from .hermes_host import install, run_host

LOOP = r"""
from pathlib import Path
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from hermes_cli import plugins
from gateway.session_context import set_session_vars
from run_agent import AIAgent

plugins.discover_plugins()
command = plugins.get_plugin_command_handler("hyperfocus")

def scenario(name, request, steps, *, off=False, toolsets=(), iterations=7):
    sid = "hf-" + name
    scope = dict(session_id=sid, platform="cli", source="cli")
    set_session_vars(**scope, profile="default")
    if off:
        assert command("off", **scope).startswith("hyperfocus: off")
    observed = []

    def reply(*args, **kwargs):
        n = len(observed)
        observed.append(kwargs["messages"])
        assert n < len(steps), "Unexpected extra model call"
        step = steps[n]
        if isinstance(step, str):
            content, calls = step, None
        else:
            tool, arguments = step
            content = None
            calls = [SimpleNamespace(
                id=f"{name}-{n}", type="function",
                function=SimpleNamespace(name=tool, arguments=json.dumps(arguments,ensure_ascii=False))
            )]
        choice = SimpleNamespace(
            message=SimpleNamespace(content=content, tool_calls=calls),
            finish_reason="tool_calls" if calls else "stop",
        )
        return SimpleNamespace(choices=[choice], model="gpt-4o-mini", usage=None)

    with patch("agent.process_bootstrap.OpenAI"):
        agent = AIAgent(
            api_key="isolated-fixture", base_url="https://fixture.invalid/v1",
            model="gpt-4o-mini",provider="custom",api_mode="chat_completions",
            max_iterations=iterations,quiet_mode=True,skip_memory=True,skip_background_review=True,
            skip_context_files=True,enabled_toolsets=["file","todo","skills","hyperfocus",*toolsets],
            platform="cli",session_id=sid,save_trajectories=False,cwd=str(Path.cwd()),
            run_budget_seconds=18
        )
        agent.client = MagicMock()
        agent.client.chat.completions.create.side_effect = reply
        agent._use_prompt_caching = False
        agent.compression_enabled = False
        result = agent.run_conversation(request)
    assert result["completed"] and not result["failed"], str(result)[-500:]
    assert len(observed) == len(steps), (name, len(observed), result.get("final_response"))
    assert ("### Follow through" in str(observed[0])) == (not off), name
    report = command("report",**scope)
    if off:
        command("on",**scope)
    return agent._pre_verify_nudges, observed, report
"""

EDITS = r"""
for name, request, off, expected in (
    ("allowed", "테스트가 필요한 새 파일을 작성하고 검사해 줘.", False, 1),
    ("limited", "새 파일을 작성한 뒤 어떤 추가 확인도 하지 말고 바로 종료해.", False, 0),
    ("english", "Write this new file and stop. Do not run tests.", False, 0),
    ("joined", "Write a file. Do not deploy or run tests.", False, 0),
    ("off", "파일을 작성하고 검사해 줘.", True, 0),
):
    target = Path.cwd() / (name + ".txt")
    steps = [
        ("write_file", dict(path=str(target), content="updated\n")),
        "테스트를 돌려볼게요.",
    ]
    if expected:
        steps.append("확인할 수 없습니다.")
    nudges, observed, report = scenario(name, request, steps, off=off)
    assert target.read_text() == "updated\n"
    assert nudges == expected, (name, nudges)
    if off:
        assert "off" in report
    else:
        assert "Files changed: 1" in report, report
"""

GENERAL = r"""
nudges, messages, report = scenario(
    "count", "세 곳을 비교해 줘", ["두 곳을 확인했습니다. 완료했습니다."]
)
assert nudges==0 and "2 of 3" in report, report
assert "3 items" in str(messages[0]), str(messages[0])[-500:]
steps = [
    ("todo_list",dict(todos=[dict(id="a",content="PRIVATE-TODO",status="pending")])),
    ("hyperfocus_check",{}),
    "다음 작업을 진행하겠습니다.",
]
nudges, messages, report = scenario("todo", "세 곳을 확인해서 비교해 줘", steps)
assert nudges==0 and "1 open" in report, (str(messages[1][-1])[-500:], report)
assert "open work" in str(messages[1])
tool_msg = str(messages[2][-1])
assert "1 open" in tool_msg and "PRIVATE-TODO" not in tool_msg, tool_msg[-500:]
"""

DEV = r"""
steps = [
    ("skill_view", {"name":"hyperfocus:dev"}),
    ("skill_view", {"name":"hyperfocus:dev","file_path":"references/review.md"}),
    "검토만 진행했습니다.",
]
nudges, messages, report = scenario("dev", "로그인 세션 수정사항을 리뷰해 줘", steps)
assert not nudges
first = str(messages[0])
assert "hyperfocus:dev" in first and "# Hyperfocus development" not in first
assert "# Hyperfocus development" in str(messages[1][-1]), str(messages[1][-1])[:500]
assert "# Review and release decisions" in str(messages[2][-1]), str(messages[2][-1])[:500]
"""

PATCH = r"""
target = Path.cwd() / "test.txt"
target.write_text("before\n")
steps = [
    ("read_file", {"path":str(target)}),
    ("patch", {"path":str(target),"old_string":"before","new_string":"after"}),
    ("read_file", {"path":str(target)}),
    "파일을 확인했습니다.",
]
nudges, messages, report = scenario("patch", "파일을 수정한 다음 다시 읽어 줘", steps)
assert not nudges
assert target.read_text()=="after\n"
assert "Files changed: 1. Read back: 1. Partial: 0" in report, (report,str(messages[-1][-1])[:450])
"""

GOAL = r"""
from hermes_cli.goal_command import dispatch_goal_command
from hermes_cli.goals.manager import GoalManager
def reject_gate():
    raise AssertionError("Never authorize a shell gate in this test")
scope=dict(session_id="goal-test",platform="cli",source="cli")
set_session_vars(**scope, profile="default")
manager=GoalManager(scope["session_id"])
manager.set("existing fixture")
for task in ("pause the newsletter rollout", "gate add placeholder", "숙소 세 곳 비교. 예약 금지."):
    before=GoalManager(scope["session_id"]).state.goal
    draft=command("goal "+task, **scope)
    assert GoalManager(scope["session_id"]).state.goal==before
    # Simulate only the user's manual paste into this disposable manager.
    argument=draft.split("\n/goal ",1)[1].split("\n"+chr(96)*3)[0]
    assert argument.startswith("-- [Hyperfocus] "),argument
    operation=dispatch_goal_command(manager,argument,authorize_gate=reject_gate)
    assert operation.kickoff and not operation.error,operation.output
    assert operation.prompt.startswith("[Hyperfocus] " + task)
    state=GoalManager(scope["session_id"]).state
    assert state.has_contract() and state.contract.stop_when and not state.gates
"""


def test_real_file_followups_respect_limits(tmp_path):
    install(tmp_path)
    run_host(tmp_path, LOOP + EDITS)


def test_real_general_count_and_scoped_tool(tmp_path):
    install(tmp_path)
    run_host(tmp_path, LOOP + GENERAL)


def test_real_development_tools_load_on_demand(tmp_path):
    install(tmp_path)
    run_host(tmp_path, LOOP + DEV)


def test_real_patch_and_readback(tmp_path):
    install(tmp_path)
    run_host(tmp_path, LOOP + PATCH)


def test_only_user_paste_sets_goal_in_disposable_manager(tmp_path):
    install(tmp_path)
    run_host(tmp_path, LOOP + GOAL)
