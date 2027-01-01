"""Drive disposable local commands through the installed Hermes terminal tool."""

import shlex
import sys
from pathlib import Path

import pytest

from .hermes_host import install, run_host
from .test_hermes_loop import LOOP

CHECKS = r"""
import os

project = Path.cwd()
target = project / "search.py"
test = project / "test_search.py"
target.write_text("def find(q):\n    return q.strip()[0].lower()\n")
test.write_text("from search import find\n\ndef test_empty():\n    assert find(' ') == ''\n\ndef test_normal():\n    assert find(' Coffee') == 'c'\n")
os.environ.update(
    TERMINAL_CWD=str(project), TERMINAL_ENV="local", SHELL="/bin/sh",
    PATH=str(project / "bin")+os.pathsep+os.environ["PATH"]
)
run = ("terminal", {"command":"pytest -q test_search.py", "workdir": str(project)})
read = ("read_file", {"path":str(target)})
patch1 = ("patch", {"path":str(target),"old_string":"strip()[0]","new_string":"strip()[:1]"})
steps = [
    ("skill_view", {"name":"hyperfocus:dev"}),read,run,patch1,run,
    ("hyperfocus_check",{}),"Empty and normal searches checked."
]
n, observed, status = scenario("local-test","Fix empty searches and verify normal queries.",steps,
                                toolsets=["terminal"], iterations=10)
assert n==0
assert "1 failed" in str(observed[3][-1]), str(observed[3][-1])[-850:]
assert "2 passed" in str(observed[5][-1]), str(observed[5][-1])[-850:]
assert "pytest exit 0" in str(observed[6][-1]), str(observed[6][-1])[-800:]
assert "pytest exit 0" in status, status
assert target.read_text()=="def find(q):\n    return q.strip()[:1].lower()\n"
steps = [read, ("patch",{"path":str(target),"old_string":"[:1]","new_string":"[0]"}),
         run, ("hyperfocus_check",{}), "Test failed."]
n, observed, status = scenario("local-failed","Try this index change and report test results.",steps,
                               toolsets=["terminal"])
assert "1 failed" in str(observed[3][-1]), str(observed[3][-1])[-800:]
assert "pytest exit 1" in status and "pytest exit 0" not in status, status
"""


def test_hermes_runs_real_red_green_and_regression(tmp_path):
    install(tmp_path)
    # Use the same interpreter and installed pytest as the outer tests. No
    # PATH changes outside the disposable host, no dependency installation.
    (tmp_path / "bin").mkdir()
    runner = tmp_path / "run_suite.py"
    runner.write_text(
        "import sys, os\n"
        f"sys.path.insert(0, {str(Path(pytest.__file__).parent.parent)!r})\n"
        "os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'\n"
        "import pytest\n"
        "raise SystemExit(pytest.main(['-p','no:cacheprovider',*sys.argv[1:]]))\n"
    )
    tool = tmp_path / "bin/pytest"
    command = shlex.join([sys.executable, "-I", "-B", str(runner)])
    tool.write_text(f'#!/bin/sh\nexec {command} "$@"\n')
    tool.chmod(0o700)
    run_host(tmp_path, LOOP + CHECKS)
