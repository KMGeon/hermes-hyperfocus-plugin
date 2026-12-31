"""Run against the actual Hermes SDK with disposable profile state."""

import pytest
from hermes_sdk.surface import PromptSession, SystemPromptSection
from hermes_sdk.testing import FakeServices, TestHost


def section(plugin, services, platform="cli"):
    [prompt] = [s for s in plugin.surfaces if isinstance(s, SystemPromptSection)]
    assert prompt.id == "hyperfocus"
    return prompt.content(PromptSession(platform=platform), services=services.to_services())


@pytest.mark.parametrize(
    "platform", ["cli", "tui", "local", "telegram", "subagent", "webhook", "cron", ""]
)
def test_prompt(plugin, platform):
    with TestHost(plugin) as host:
        text = section(plugin, host.services, platform)
        assert text.count("### Follow through") == 1
        assert "### Check before reporting" in text
        assert ("### Scheduled run" in text) == (platform == "cron")
        assert "[blocked]" in text
        assert "approval" in text
        assert len(text) < (3700 if platform == "cron" else 2400)
        assert [t.name for t in plugin.tools] == ["hyperfocus_check"]


def test_switch(plugin):
    with TestHost(plugin, services=FakeServices(surface="cli")) as a, TestHost(plugin) as b:
        assert a.run_command("hyperfocus", "").startswith("hyperfocus: on")
        assert a.run_command("hyperfocus", "off").startswith("hyperfocus: off")
        assert not section(plugin, a.services)
        assert section(plugin, b.services)
        assert a.services.state.get("enabled") is False
        assert "Usage" in a.run_command("hyperfocus", "on now")
        assert not section(plugin, a.services)
        assert a.run_command("hyperfocus", "on").startswith("hyperfocus: on")
        assert section(plugin, a.services)


@pytest.mark.parametrize("value", [False, None, 1, "false", {}])
def test_disabled_or_malformed_state(plugin, value):
    with TestHost(plugin, services=FakeServices(state={"enabled": value})) as host:
        assert not section(plugin, host.services)


def test_remote_cannot_change_profile(plugin):
    with TestHost(plugin, services=FakeServices(surface="telegram")) as host:
        assert "local" in host.run_command("hyperfocus", "off")
        assert section(plugin, host.services)


def test_read_error_stays_quiet(plugin, monkeypatch):
    def fail(*args):
        raise RuntimeError("secret-placeholder")

    with TestHost(plugin) as host:
        monkeypatch.setattr(host.services.state, "get", fail)
        assert not section(plugin, host.services)
        status = host.run_command("hyperfocus", "status")
        assert "unknown" in status and "secret-placeholder" not in status
