"""Exercise real Hermes goal state and local gates. Never start a production goal."""

from .hermes_host import install, run_host

FLOW = r"""
from pathlib import Path
from unittest.mock import patch
from hermes_cli import plugins
from hermes_cli.goal_command import dispatch_goal_command
from hermes_cli.goals.manager import GoalManager
from gateway.session_context import set_session_vars

plugins.discover_plugins()
command = plugins.get_plugin_command_handler("hyperfocus")
scope = dict(session_id="isolated-goal", platform="cli", source="cli")
set_session_vars(**scope, profile="default")
def manager():
    return GoalManager(scope["session_id"])
def reject_gate():
    raise AssertionError("A draft must never set a gate")
def send(value):
    result = dispatch_goal_command(manager(), value, authorize_gate=reject_gate)
    assert not result.error, result.output
    return result

task = "Prepare a concise local report. No sending or publishing."
assert manager().state is None
output = command("goal " + task, **scope)
assert manager().state is None
arg = output.split("\n/goal ", 1)[1].split("\n" + chr(96)*3, 1)[0]
assert send(arg).kickoff
state = manager().state
assert state.status == "active" and task in state.goal
assert state.has_contract() and not state.gates
title = state.goal
send("pause")
assert manager().state.status == "paused"
command("goal Compare two products", **scope)
command("goal secret=FAKE", **scope)
command("report", **scope)
assert manager().state.status == "paused" and manager().state.goal == title
send("resume")
assert manager().state.status == "active" and manager().state.goal == title

# The test operator installs a fixed, harmless local check separately.
target = Path("checked-report")
manager().add_gate("test -s checked-report", max_retries=1, timeout_seconds=5)
with patch("hermes_cli.goals.manager.judge_goal",
           return_value=("done", "file verified", False, None, False)) as judge:
    first = manager().evaluate_after_turn("Looks finished")
    assert first["verdict"]=="gate_failed" and first["should_continue"], first
    assert manager().state.gates[0].last_exit_code != 0
    exhausted = manager().evaluate_after_turn("Finished")
    assert exhausted["verdict"]=="gate_failed" and not exhausted["should_continue"]
    assert manager().state.status == "paused" and not judge.called
    target.write_text("Final report\n")
    send("resume")
    done = manager().evaluate_after_turn("Re-read the local file")
    assert done["status"] == "done" and not done["should_continue"], done
    assert manager().state.status == "done"
    assert manager().state.gates[0].last_exit_code == 0
    assert judge.call_count == 1 and judge.call_args.kwargs["contract"].boundaries

# A waiting goal must not be resumed by a plugin command or change in profile switch.
assert send(arg).kickoff
with patch("hermes_cli.goals.manager.judge_goal",
           return_value=("needs_user", "needs a decision", False, None, False)):
    blocked = manager().evaluate_after_turn("Needs a decision")
    assert blocked["status"] == "paused" and not blocked["should_continue"], blocked
for value in ("off", "on", "status", "report", "goal resume"):
    command(value, **scope)
    assert manager().state.status == "paused" and manager().state.goal == title
send("resume")
with patch("hermes_cli.goals.manager.judge_goal",
           return_value=("continue", "more evidence needed", False, None, False)):
    decision = manager().evaluate_after_turn("Partial")
    assert decision["should_continue"] and decision["status"] == "active", decision
    msg = decision["continuation_prompt"]
    target = Path("other")
    plugins.invoke_hook(
        "pre_llm_call", session_id=scope["session_id"], platform="cli",
        turn_id="goal-automatic", user_message=msg, conversation_history=[], is_first_turn=False,
    )
    plugins.invoke_hook("post_tool_call",session_id=scope["session_id"], turn_id="goal-automatic",
        tool_name="write_file", tool_call_id="fake", args={"path":str(target)},
        status="ok", result={"bytes_written":3})
    assert not plugins.get_pre_verify_continue_message(
        session_id=scope["session_id"], platform="cli", coding=False, attempt=0,
        changed_paths=[str(target)], final_response="I'll check the results.")
    assert "No request" in command("report", **scope)
send("pause")
assert manager().state.status=="paused"
"""


def test_user_started_goal_handles_pauses_real_gate_failure_and_completion(tmp_path):
    install(tmp_path)
    run_host(tmp_path, FLOW)
