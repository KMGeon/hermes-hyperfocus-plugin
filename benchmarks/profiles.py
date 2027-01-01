"""Build pinned source revisions and load them only inside disposable Hermes homes."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
REVISIONS = {
    "core": "21a851cfba02b7607c5382b473c4a8a6cda277c3",
    "previous": "2c0b6dd202b49fec6fec500741a4ba117c91c668",
}
COMPETITORS = {
    "translation": "Translate text between languages. 번역",
    "writing": "Draft letters, friendly greetings and invitations. 글쓰기",
    "research": "Research general questions with named sources. 자료 조사",
    "table": "Prepare spreadsheets and reconcile numbers. 표 계산",
    "calendar": "Plan time and prepare meeting agendas. 일정 관리",
    "notes": "Summarize notes, memos and documents. 문서 요약",
}
HERMES = os.environ.get("HERMES_PYTHON", sys.executable)


def clean_env(work):
    return {
        "HOME": str(work),
        "HERMES_HOME": str(work / "profile"),
        "TMPDIR": str(work),
        "PATH": os.defpath,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "file",
        "GIT_TERMINAL_PROMPT": "0",
        "HERMES_DISABLE_LAZY_INSTALLS": "1",
    }


def unpack(variant, work):
    """The input is either this checkout or a fixed local commit, never a supplied ZIP."""
    source = ROOT
    if variant in REVISIONS:
        source = work / "source"
        source.mkdir()
        data = subprocess.check_output(
            ["git", "archive", "--format=zip", REVISIONS[variant]], cwd=ROOT
        )
        archive = work / "source.zip"
        archive.write_bytes(data)
        with zipfile.ZipFile(archive) as src:
            src.extractall(source)
    elif variant != "candidate":
        raise ValueError(variant)
    subprocess.run(
        [HERMES, "-I", "-B", str(source / "scripts/bundle.py"), str(work)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        cwd=work,
        check=True,
        env=clean_env(work),
        timeout=30,
    )
    [package] = work.glob("hyperfocus-*.zip")
    with zipfile.ZipFile(package) as z:
        if z.testzip() is not None:
            raise ValueError("Damaged package")
        z.extractall(work / "profile/plugins")
    return hashlib.sha256(package.read_bytes()).hexdigest()


# Only synthetic skills are installed. No model output is interpreted as a
# command, path, URL, tool call or arbitrary skill name by the host.
WORKER = """
import json, sys
from pathlib import Path
def offline(event, args):
    if event.startswith('socket.') and event != 'socket.__new__':
        raise OSError('Network disabled during benchmark')
sys.addaudithook(offline)
from hermes_cli import plugins
from gateway.session_context import set_session_vars
from agent.prompt_builder import build_skills_system_prompt
from agent.turn_context import compose_user_api_content
from tools.skills_tool import SKILL_VIEW_SCHEMA, skill_view
plugins.discover_plugins()
plugin = Path('profile/plugins/hyperfocus')
for line in sys.stdin:
    msg = json.loads(line)
    sid = msg['session']
    set_session_vars(session_id=sid, platform='cli', source='cli', profile='default')
    if msg['action'] == 'prompt':
        info = dict(platform='cli', session_id=sid, profile_name='default')
        system = plugins.format_system_prompt_sections(plugins.render_system_prompt_sections(info))
        index = build_skills_system_prompt()
        if "Follow through" not in system or "# Hyperfocus development" in index:
            raise RuntimeError("Unexpected profile")
        request = msg.get("query", "")
        context = ""
        if request:
            notes = plugins.invoke_hook(
                "pre_llm_call", session_id=sid, task_id=sid, turn_id=sid+"-turn",
                platform="cli", conversation_history=[], user_message=request,
                is_first_turn=True, model="local-benchmark",
            )
            context = "\\n\\n".join(
                note["context"] for note in notes if isinstance(note, dict) and note.get("context")
            )
        wire = compose_user_api_content(request, "", context) or request
        out = dict(system=system, index=index, tool=SKILL_VIEW_SCHEMA, wire=wire)
    else:
        name = msg['action']
        if name not in ('hyperfocus:dev', 'translation', 'writing', 'research', 'table', 'calendar', 'notes'):
            raise ValueError("Only use fixture skills")
        doc = json.loads(skill_view(name))
        if not doc.get('success') or doc['name']!=name:
            raise RuntimeError("Selected skill unavailable")
        if name=='hyperfocus:dev' and (plugin / 'skills/dev/SKILL.md').read_text() not in doc["content"]:
            raise RuntimeError("Host did not deliver the packaged skill")
        out = dict(body=doc['content'])
    print('RESULT '+json.dumps(out,ensure_ascii=False),flush=True)
"""


@contextmanager
def profile(variant, *, competition=False):
    with TemporaryDirectory(prefix="hf-host-") as home:
        work = Path(home)
        digest = unpack(variant, work)
        root = work / "profile"
        (root / "config.yaml").write_text("plugins:\n  enabled: [hyperfocus]\n")
        if competition:
            for key, desc in COMPETITORS.items():
                dest = root / "skills" / key
                dest.mkdir(parents=True)
                (dest / "SKILL.md").write_text(
                    f"---\nname: {key}\ndescription: {desc}\n---\n\n{desc}\n"
                )
        with subprocess.Popen(
            [HERMES, "-I", "-B", "-c", WORKER],
            cwd=work,
            env=clean_env(work),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as process:

            def call(session, action="prompt", query=""):
                if action not in {"prompt", "hyperfocus:dev", *COMPETITORS}:
                    raise ValueError("Only use fixture skills")
                print(
                    json.dumps({"session": session, "action": action, "query": query}),
                    file=process.stdin,
                    flush=True,
                )
                for line in process.stdout:
                    if line.startswith("RESULT "):
                        return json.loads(line[len("RESULT ") :])
                raise RuntimeError("Host stopped during trial")

            try:
                yield call, digest
            finally:
                process.stdin.close()
                try:
                    process.wait(15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                if process.returncode:
                    raise RuntimeError(f"Host exited with {process.returncode}")
