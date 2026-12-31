"""Run Hermes' real plugin loader and dispatchers in a disposable, offline profile."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP_PYTHON = (
    "/Applications/Hermes Agent.app/Contents/Resources/agent-payload/venv/bin/python"
)
PACKAGE = (
    "plugin.yaml",
    "__init__.py",
    "sections.py",
    "turns.py",
    "detector.py",
    "reminders.py",
    "policy.py",
    "goals.py",
    "evidence.py",
)

# Run in Hermes' interpreter. Render the actual plugin prompt block without starting
# a model client. A socket operation cannot reach a provider even during discovery.
CHECK = r"""
import sys

def offline(event, args):
    if event.startswith("socket.") and event != "socket.__new__":
        raise OSError("Network disabled during Hyperfocus tests")

sys.addaudithook(offline)
from hermes_cli import plugins

plugins.discover_plugins()

def prompt(platform):
    info = dict(platform=platform, session_id="test-" + platform, profile_name="default")
    return plugins.format_system_prompt_sections(plugins.render_system_prompt_sections(info))

heading = "## Plugin Context: hyperfocus"
for platform in ("cli", "subagent", "cron"):
    lines = prompt(platform).splitlines()
    assert lines.count(heading) == 1, platform
    assert lines.count("### Scheduled run") == int(platform == "cron"), platform

from gateway.session_context import set_session_vars
from hermes_cli.middleware import apply_llm_request_middleware
from pathlib import Path
from tools.builtin.files.tool import write_file_tool
from tools.calls import _emit_post_tool_call_hook
from tools.todo_tool import TodoStore, todo_tool

session = dict(session_id="test-cli", platform="cli")
set_session_vars(**session, source="cli", profile="default")

def start(turn_id):
    plugins.invoke_hook("pre_llm_call", **session, turn_id=turn_id, is_first_turn=False, conversation_history=[],
                        user_message="파서를 수정하고 테스트를 돌려 주세요.")

target = Path.cwd() / "report.txt"
def write(turn_id):
    output = write_file_tool(str(target), turn_id, session_id="test-cli")
    assert target.read_text() == turn_id, output
    _emit_post_tool_call_hook(session_id="test-cli", turn_id=turn_id, function_name="write_file",
                              tool_call_id="file-"+turn_id, function_args={"path":str(target)},
                              result=output)

def verify(attempt):
    return plugins.get_pre_verify_continue_message(
        **session, coding=False, changed_paths=[str(target)], attempt=attempt,
        final_response="테스트를 돌려볼게요.")

def request(turn_id, count):
    body = {"messages": [{"role":"system", "content":"Rules"}, {"role":"user","content":"compare"}]}
    result = apply_llm_request_middleware(
        body, **session, turn_id=turn_id, api_request_id="m"+str(count), api_call_count=count,
        api_mode="chat_completions", provider="openai", model="offline-test")
    assert result.payload["messages"][1:] == body["messages"][1:]
    return result.payload["messages"][0]["content"]

start("research")
assert request("research", 1) == "Rules"
result = todo_tool([{"id":"a","content":"PRIVATE-TODO","status":"pending"}],store=TodoStore())
plugins.invoke_hook("post_tool_call", **session, turn_id="research", tool_name="todo_list",
                    tool_call_id="t1", status="ok", args={}, result=result)
text = request("research", 2)
assert "open work" in text and "PRIVATE-TODO" not in text, text
assert request("research", 3) == "Rules"
plugins.invoke_hook("on_session_end", **session, turn_id="research", completed=True)
command = plugins.get_plugin_command_handler("hyperfocus")
assert "1 open" in command("status", source="cli", **session)

start("first")
write("first")
assert verify(0), "Expected the first verification to request a continuation"
assert verify(1) is None, "Default limit exceeded"
plugins.invoke_hook("on_session_end", **session, turn_id="first", completed=True)

# Interrupt a fresh turn before it has spent its one continuation.
start("second")
write("second")
assert plugins.plugin_command_runs_mid_turn("hyperfocus")
assert command("off", source="cli", **session).startswith("hyperfocus: off")
assert verify(0) is None, "Turning off must stop an in-flight continuation"
assert heading not in prompt("cli"), "Newly rendered prompts must respect off"
"""


def test_hermes_loader_prompt_and_continuation(tmp_path):
    python = Path(os.environ.get("HERMES_PYTHON") or APP_PYTHON).expanduser().absolute()
    if not python.is_file() or not os.access(python, os.X_OK):
        pytest.skip("Set HERMES_PYTHON to the Python interpreter bundled with Hermes")

    home = tmp_path / ".hermes"
    plugin = home / "plugins" / "hyperfocus"
    plugin.mkdir(parents=True)
    for name in PACKAGE:
        shutil.copyfile(ROOT / name, plugin / name)
    (home / "config.yaml").write_text(
        "plugins:\n  enabled: [hyperfocus]\n", encoding="utf-8"
    )

    result = subprocess.run(
        [str(python), "-I", "-B", "-c", CHECK],
        cwd=tmp_path,
        env={
            "HOME": str(tmp_path),
            "HERMES_HOME": str(home),
            "HERMES_DISABLE_LAZY_INSTALLS": "1",
            "TMPDIR": str(tmp_path),
            "PATH": os.defpath,
        },
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        timeout=90,
    )
    assert result.returncode == 0, (result.stderr or result.stdout)[-3000:]
