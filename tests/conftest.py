"""Load the package by its installed name without editing a Hermes home."""
import importlib.util
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "hermes_plugins.hyperfocus"


@pytest.fixture(scope="session")
def load_plugin():
    def load():
        if NAME not in sys.modules:
            namespace = sys.modules.setdefault("hermes_plugins", types.ModuleType("hermes_plugins"))
            namespace.__path__ = []
            spec = importlib.util.spec_from_file_location(NAME, ROOT / "__init__.py",
                                                          submodule_search_locations=[str(ROOT)])
            module = importlib.util.module_from_spec(spec)
            sys.modules[NAME] = module
            try:
                spec.loader.exec_module(module)
            except Exception:
                sys.modules.pop(NAME, None)
                raise
        return sys.modules[NAME]
    return load


@pytest.fixture
def plugin(load_plugin):
    return load_plugin().plugin
