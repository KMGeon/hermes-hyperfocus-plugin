"""Build a reproducible plugin ZIP from an explicit file list."""

import argparse
import re
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "plugin.yaml",
    "__init__.py",
    "sections.py",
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
    "README.md",
    "docs/assets/hyperfocus.webp",
    "docs/assets/test-followup.webp",
    "docs/assets/dev-workflow.webp",
)


def bundle(directory: Path) -> Path:
    files = {}
    for name in FILES:
        path = ROOT / name
        # Reject links in parent directories as well as the file itself.
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"Expected a regular file: {name}")
        files[name] = path.read_bytes()
    version = re.search(rb'^version: "(\d+\.\d+\.\d+)"$', files["plugin.yaml"], re.MULTILINE)
    if not version:
        raise ValueError("Missing release version in plugin.yaml")
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / f"hyperfocus-{version[1].decode('ascii')}.zip"
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        archive = Path(temp) / output.name
        with zipfile.ZipFile(archive, "w") as package:
            for name, data in files.items():
                info = zipfile.ZipInfo(f"hyperfocus/{name}")
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                package.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
        archive.replace(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=ROOT / "dist")
    print(bundle(parser.parse_args().directory))
