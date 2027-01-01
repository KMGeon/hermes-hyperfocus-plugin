"""Actual Hermes storage, isolated restart, upgrade and competing-controller behavior."""

import json
import zipfile

from .hermes_host import install, run_host

PREFIX = r"""
from hermes_cli import plugins
from gateway.session_context import set_session_vars
import json, os, sys
from pathlib import Path
scope = dict(platform="cli",session_id="hf-lifecycle",source="cli")
set_session_vars(**scope, profile="default")
plugins.discover_plugins()
command=plugins.get_plugin_command_handler("hyperfocus")
def status():
    return command("status",**scope)
def prompt():
    return plugins.format_system_prompt_sections(plugins.render_system_prompt_sections(
        dict(platform="cli",session_id="hf-lifecycle",profile_name="default")
    ))
"""
HELLO = r"""
assert "Follow through" in prompt()
assert command("off",**scope).startswith("hyperfocus: off")
assert "Follow through" not in prompt()
"""
RESTART = r"""
assert status().startswith("hyperfocus: off")
assert "Follow through" not in prompt()
assert "off" in command("report",**scope)
assert command("on",**scope).startswith("hyperfocus: on")
assert "Follow through" in prompt()
"""
BROKEN = r"""
assert "unknown" in status(), status()
assert "PRIVATE" not in status() and "Follow through" not in prompt()
assert "off" in command("report",**scope)
assert "unable to save" in command("on",**scope)
assert "unknown" in status()
"""
CONFIG = r"""
from tools.calls import _emit_post_tool_call_hook
expected = int(sys.argv[1])
assert f"File-edit follow-ups: {expected}." in status(), status()
assert ("Checkpoints: off" in status()) == (sys.argv[2]=="off")
plugins.invoke_hook("pre_llm_call", platform="cli", session_id="hf-lifecycle",
    turn_id="local", user_message="Fix and test the parser", conversation_history=[], is_first_turn=True)
_emit_post_tool_call_hook(function_name="write_file", function_args={"path":"parser.txt"},
    result=json.dumps({"bytes_written":1}), session_id="hf-lifecycle",
    turn_id="local",tool_call_id="write-1")
for attempt in range(4):
    nudge = plugins.get_pre_verify_continue_message(platform="cli",session_id="hf-lifecycle",
        coding=False, attempt=attempt, changed_paths=["parser.txt"], final_response="I'll run the tests.")
    # Other controllers, if present in the host, may supply their own instructions.
    assert ("[Hyperfocus]" in str(nudge)) == (attempt < expected), (attempt, nudge)
"""


def test_restart_reinstall_disabled_and_malformed_profile_state(tmp_path):
    home = install(tmp_path)
    run_host(tmp_path, PREFIX + HELLO)
    [state] = (home / "plugin-data").glob("*/state.json")
    assert json.loads(state.read_text()) == {"enabled": False}
    pkg = home / "plugins/hyperfocus"
    pkg.rename(tmp_path / "backup")
    run_host(
        tmp_path, PREFIX + 'assert not command and "Follow through" not in prompt()'
    )
    [archive] = tmp_path.glob("hyperfocus-*.zip")
    with zipfile.ZipFile(archive) as f:
        f.extractall(home / "plugins")
    run_host(tmp_path, PREFIX + RESTART)
    assert json.loads(state.read_text()) == {"enabled": True}
    state.write_text('{"enabled":false,"PRIVATE":')
    run_host(tmp_path, PREFIX + BROKEN)
    assert state.read_text() == '{"enabled":false,"PRIVATE":'


def test_real_overrides_and_disabled_versus_enabled_controller(tmp_path):
    home = install(tmp_path)
    # A stub exercises inventory. Full OMH is tested separately when a local copy is available.
    stub = home / "plugins/omh"
    stub.mkdir()
    (stub / "plugin.yaml").write_text(
        'name: omh\nversion: "0.1.0"\nkind: standalone\nmanifest_version: 1\n'
        'description: "Offline inventory fixture"\n'
    )
    (stub / "__init__.py").write_text(
        "from hermes_sdk import Plugin\nplugin = Plugin()\n"
    )
    for limit, enabled in ((0, False), (1, False), (2, False), (3, False), (3, True)):
        (home / "config.yaml").write_text(
            "plugins:\n  enabled: [hyperfocus" + (", omh" if enabled else "") + "]\n"
            "  entries:\n    hyperfocus:\n      settings:\n"
            f"        max_continues_per_message: {limit}\n"
            "        mid_turn_reminders: false\n"
        )
        run_host(tmp_path, PREFIX + CONFIG, str(0 if enabled else limit), "off")
