"""Only allow-listed runtime files and the instructions ship."""

import subprocess
import sys
import zipfile
from pathlib import Path


def test_package_is_reproducible_and_complete(tmp_path):
    root = Path(__file__).resolve().parents[1]
    build = [sys.executable, str(root / "scripts" / "bundle.py"), str(tmp_path)]
    subprocess.run(build, check=True)
    [bundle] = tmp_path.glob("hyperfocus-*.zip")
    first = bundle.read_bytes()
    with zipfile.ZipFile(bundle) as archive:
        expected = {
            "plugin.yaml",
            "__init__.py",
            "detector.py",
            "turns.py",
            "policy.py",
            "goals.py",
            "evidence.py",
            "skills/dev/SKILL.md",
            "skills/dev/references/change.md",
            "skills/dev/references/checks.md",
            "skills/dev/references/review.md",
            "skills/dev/references/long-work.md",
            "reminders.py",
            "sections.py",
            "README.md",
        }
        assert sorted(archive.namelist()) == sorted("hyperfocus/" + name for name in expected)
        for name in expected:
            assert archive.read("hyperfocus/" + name) == (root / name).read_bytes()
    subprocess.run(build, check=True)
    assert first == bundle.read_bytes()
