"""Verify consumer-visible skill discovery, namespace and package boundaries."""

import shutil
import subprocess
import sys

import pytest

from .hermes_host import ROOT, install, run_host

HOST = r"""
import json,sys,os
from pathlib import Path
from hermes_cli import plugins
from agent.prompt_builder import build_skills_system_prompt
from tools.skills_tool import skill_view,skills_list
from gateway.session_context import set_session_vars
sid="skills-check"
set_session_vars(session_id=sid,platform="cli",source="cli",profile="default")
name="hyperfocus:dev"
mode=sys.argv[1]
plugins.discover_plugins()
m=plugins.get_plugin_manager()
def view(file=None):
    return json.loads(skill_view(name,file_path=file))
command=plugins.get_plugin_command_handler("hyperfocus")
assert json.loads(skill_view("dev"))["content"].endswith("USER COPY\n")
index=build_skills_system_prompt()
rows=[line for line in index.splitlines() if name in line]
if mode=="enabled":
    assert len(rows)==1 and all(word in rows[0] for word in ("bugs","testing","review","개발")),rows
    assert "# Hyperfocus development" not in index
    for _ in range(2):
        assert m.list_plugin_skills("hyperfocus")==["dev"],m.list_plugin_skills("hyperfocus")
        skill=view()
        assert skill.get("success") and skill["name"]==name,skill.get("error")
        assert name in skills_list()
        root=Path(os.environ["HERMES_HOME"])/"plugins/hyperfocus/skills/dev"
        assert (root/"SKILL.md").read_text() in skill["content"]
        paths=sorted("references/"+key+".md" for key in ("change","checks","review","long-work"))
        assert sorted(skill["linked_files"]["references"])==paths,skill["linked_files"]
        for file in paths:
            res=view(file)
            assert res.get("success") and res["content"]==(root/file).read_text() and res["content"].strip()
        assert not view("../plugin.yaml").get("success")
        assert not view("references/missing.md").get("success")
        plugins.discover_plugins(force=True)
    command=plugins.get_plugin_command_handler("hyperfocus")
    assert command("off",source="cli",session_id=sid,platform="cli").startswith("hyperfocus: off")
    assert view()["success"]
    command("on",source="cli",session_id=sid,platform="cli")
elif mode=="skill-off":
    assert not rows,rows
    assert command and command("status",source="cli",session_id=sid,platform="cli").startswith("hyperfocus: on")
    assert not view().get("success") and not view("references/change.md").get("success")
else:
    assert not rows,rows
    assert command is None
    assert not view().get("success")
"""


def test_archived_instructions_match_the_installation(tmp_path):
    home = install(tmp_path)
    [archive] = tmp_path.glob("hyperfocus-*.zip")
    docs = (home / "plugins/hyperfocus/README.md").read_text(encoding="utf-8")
    assert archive.name in docs
    for command in (
        "hyperfocus:dev",
        "/hyperfocus report",
        "/hyperfocus goal",
        "skills.disabled",
    ):
        assert command in docs


def test_skill_lifecycle_in_installed_hermes(tmp_path):
    home = install(tmp_path)
    local = home / "skills/dev/SKILL.md"
    local.parent.mkdir(parents=True)
    original = "---\nname: dev\ndescription: Local skill\n---\nUSER COPY\n"
    local.write_text(original)
    run_host(tmp_path, HOST, "enabled")
    config = home / "config.yaml"
    config.write_text(
        'plugins:\n  enabled: [hyperfocus]\nskills:\n  disabled: ["hyperfocus:dev"]\n'
    )
    run_host(tmp_path, HOST, "skill-off")
    config.write_text("plugins:\n  disabled: [hyperfocus]\n")
    run_host(tmp_path, HOST, "plugin-off")
    shutil.rmtree(home / "plugins/hyperfocus")
    run_host(tmp_path, HOST, "removed")
    assert local.read_text() == original


@pytest.mark.parametrize("change", ["missing", "file-link", "directory-link"])
def test_bad_package_fails_before_replacing_archive(tmp_path, change):
    home = install(tmp_path)
    [archive] = tmp_path.glob("hyperfocus-*.zip")
    original = archive.read_bytes()
    package = home / "plugins/hyperfocus"
    scripts = package / "scripts"
    scripts.mkdir()
    shutil.copyfile(ROOT / "scripts/bundle.py", scripts / "bundle.py")
    refs = package / "skills/dev/references"
    assert refs.is_dir()
    target = refs if change == "directory-link" else refs / "checks.md"
    external = tmp_path / "outside"
    target.rename(external)
    if change != "missing":
        target.symlink_to(external, target_is_directory=external.is_dir())
    proc = subprocess.run(
        [sys.executable, "-B", str(scripts / "bundle.py"), str(tmp_path)],
        check=False,  # Packaging must fail without replacing the old archive.
        capture_output=True,
    )
    assert proc.returncode != 0 and b"Expected a regular file" in proc.stderr
    assert archive.read_bytes() == original
