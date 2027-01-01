"""A reused session ID alone is not proof that a caller owns an observation."""

from dataclasses import replace

import pytest
from hermes_sdk import turn
from hermes_sdk.services import SessionOrigin
from hermes_sdk.testing import FakeServices, FakeSession, TestHost

from .support import SESSION, make_host, request, start, todo, verify, write

DM = SessionOrigin("telegram", "fixture-room", chat_type="dm", user_id="owner")
THREAD = replace(DM, chat_type="thread", thread_id="private-thread")


def peer(host, **kwargs):
    session = FakeSession("demo", **kwargs)
    return TestHost(
        host.plugin,
        services=FakeServices(
            session=session, profile_home=host.services.to_services().profile_home
        ),
        plugin_id="hyperfocus",
    )


def hidden(other):
    assert "open" not in other.run_command("hyperfocus", "report")
    assert "open" not in other.run_command("hyperfocus", "status")
    assert "open" not in other.call_tool("hyperfocus_check")


@pytest.mark.parametrize(
    "identity",
    [
        {"surface": "cli", "key": "other"},
        {"surface": "cli", "key": "local", "fork_origin": "review"},
        {"surface": "cli", "key": "local", "delegated_child": True},
        {"surface": "cli", "key": "local", "turn_origin": "notification"},
        {"surface": "cli", "key": "local", "kanban_task_id": "example"},
        {"surface": "telegram", "key": "local"},
        {"surface": "telegram", "key": "local", "origin": DM},
        {
            "surface": "telegram",
            "key": "local",
            "origin": replace(DM, chat_type="group"),
        },
    ],
)
def test_same_session_cannot_share_local_evidence_or_budget(plugin, identity):
    with make_host(plugin, key="local") as host:
        start(host)
        todo(host)
        assert "1 open" in host.run_command("hyperfocus", "report")
        with peer(host, **identity) as other:
            hidden(other)
            assert not verify(other)
            assert not request(other, 7)
        assert verify(host)


@pytest.mark.parametrize(
    "origin",
    [
        None,
        replace(DM, user_id=""),
        replace(DM, chat_id=""),
        replace(DM, chat_type="channel"),
        replace(DM, chat_type="group"),
        replace(DM, chat_type="thread"),
        replace(DM, chat_type=""),
        replace(DM, platform="discord"),
    ],
)
def test_ambiguous_messaging_scope_keeps_only_standing_guidance(plugin, origin):
    with make_host(plugin, origin=origin, key="gateway") as host:
        assert start(host, platform="telegram", text="Compare three hotels") == [None]
        todo(host)
        hidden(host)
        assert not host.fire_hook(
            turn.before_verify,
            dict(
                SESSION,
                platform="telegram",
                attempt=0,
                changed_paths=["report.md"],
                coding=False,
                final_response="I'll run the tests.",
            ),
        )[0]


@pytest.mark.parametrize("origin", [DM, THREAD])
def test_match_all_available_messaging_identifiers(plugin, origin):
    with make_host(plugin, key="gateway", origin=origin) as host:
        start(host, platform="telegram")
        todo(host)
        assert "1 open" in host.call_tool("hyperfocus_check")
        assert "local" in host.run_command("hyperfocus", "off")
        for other in (
            replace(origin, user_id="another"),
            replace(origin, chat_id="another"),
            replace(origin, thread_id="another"),
            replace(origin, platform="discord"),
            replace(origin, chat_type="group"),
            None,
        ):
            with peer(host, surface="telegram", key="gateway", origin=other) as foreign:
                hidden(foreign)
        with peer(host, surface="telegram", key="another", origin=origin) as foreign:
            hidden(foreign)
        with peer(host, surface="telegram", key="gateway", origin=origin) as same:
            assert "1 open" in same.run_command("hyperfocus", "report")


def test_conflicting_sender_is_ineligible(plugin):
    with make_host(plugin, key="gateway", origin=DM) as host:
        host.fire_hook(
            turn.before_start,
            dict(
                SESSION,
                sender_id="different",
                platform="telegram",
                turn_id="turn1",
                user_message="Write a report",
                is_first_turn=True,
                conversation_history=[],
            ),
        )
        write(host, "turn1")
        todo(host)
        hidden(host)


@pytest.mark.parametrize("value", [False, 1, "on"])
def test_profile_disabled_outside_current_instance_stops_midturn(plugin, value):
    with make_host(plugin) as host:
        start(host)
        todo(host)
        host.services.state.set("enabled", value)
        assert not request(host, 7)
        assert not verify(host)
        assert "off" in host.call_tool("hyperfocus_check")
        host.services.state.set("enabled", True)
        assert not verify(host)
        hidden(host)


@pytest.mark.parametrize("kind", ["cron", "delegate", "fork", "automated"])
def test_automated_context_cannot_flip_switch_as_cli(plugin, kind):
    facts = {
        "cron": {"platform": "cron"},
        "delegate": {"delegated_child": True},
        "fork": {"fork_origin": "review"},
        "automated": {"turn_origin": "loop"},
    }
    with make_host(plugin, **facts[kind]) as host:
        assert "local" in host.run_command("hyperfocus", "off")
        assert host.services.state.get("enabled") is None
