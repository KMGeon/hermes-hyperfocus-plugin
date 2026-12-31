"""Install the actual archive and exercise it against an offline Hermes runtime."""

import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# Hermes guards HOME/.hermes from tests even when HOME itself is disposable.
PROFILE = "test-profile"
APP_PYTHON = (
    "/Applications/Hermes Agent.app/Contents/Resources/agent-payload/venv/bin/python"
)
OFFLINE = """
import sys
def offline(event, args):
    if event.startswith('socket.') and event != 'socket.__new__':
        raise OSError('Network disabled during Hyperfocus tests')
sys.addaudithook(offline)
"""


def install(tmp):
    home = tmp / PROFILE
    subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/bundle.py"), str(tmp)], check=True
    )
    [package] = tmp.glob("hyperfocus-*.zip")
    with zipfile.ZipFile(package) as archive:
        assert archive.testzip() is None
        archive.extractall(home / "plugins")
    (home / "config.yaml").write_text(
        "plugins:\n  enabled: [hyperfocus]\n", encoding="utf-8"
    )
    return home


def run_host(tmp, script, *args):
    python = Path(os.environ.get("HERMES_PYTHON") or APP_PYTHON).expanduser().absolute()
    if not python.is_file() or not os.access(python, os.X_OK):
        if os.environ.get("HERMES_PYTHON"):
            pytest.fail("HERMES_PYTHON does not point to an interpreter")
        pytest.skip("Set HERMES_PYTHON to the Python interpreter bundled with Hermes")
    result = subprocess.run(
        [str(python), "-I", "-B", "-c", OFFLINE + script, *args],
        cwd=tmp,
        env={
            "HOME": str(tmp),
            "HERMES_HOME": str(tmp / PROFILE),
            "HERMES_DISABLE_LAZY_INSTALLS": "1",
            "TMPDIR": str(tmp),
            "PATH": os.defpath,
        },
        stdin=subprocess.DEVNULL,
        check=False,  # Report the bounded stderr tail on failure below.
        capture_output=True,
        encoding="utf-8",
        timeout=100,
    )
    assert result.returncode == 0, (result.stderr + "\n" + result.stdout)[-3000:]
    return result.stdout
