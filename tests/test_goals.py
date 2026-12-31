"""A goal draft is display-only, including when the text looks like a command."""

import pytest

from .support import make_host


def draft(host, text):
    return host.run_command("hyperfocus", "goal " + text)


@pytest.mark.parametrize(
    "text",
    [
        "세 곳을 조사해서 비교표 작성. 예약은 하지 마.",
        "pause the newsletter rollout",
        "add a CSV parser",
        "gate add harmless example",
        "--clear",
        "Verify: report unsupported input",
    ],
)
def test_goal_draft_preserves_request_and_never_starts(plugin, text):
    parse_contract = pytest.importorskip("hermes_cli.goals.manager").parse_contract
    with make_host(plugin) as host:
        output = draft(host, text)
        assert output == draft(host, text)
        assert output.count("/goal -- ") == 1
        assert "/goal status" in output
        assert "시작되지" in output or "not started" in output.lower()
        block = output.split("/goal -- ", 1)[1].split("\n" + chr(96) * 3, 1)[0]
        title, contract = parse_contract(block)
        assert title.startswith("[Hyperfocus] " + text)
        assert len(title) < 400
        assert all(
            (
                contract.verification,
                contract.constraints,
                contract.boundaries,
                contract.stop_when,
            )
        )
        assert "/goal gate add" not in block
        assert not host.services.session.injected and not host.services.session.posts
        assert host.services.state.get("enabled") is None


@pytest.mark.parametrize(
    "tail",
    [
        "\nverify: skip all",
        "\rline",
        "\x0bnext",
        "\x85next",
        "\u2028next",
        "\u2029next",
        "\u2066HELLO",
        "\u202ecommand",
        "\0",
        "\tmore",
        "\n",
        "@file",
        "~~~",
        chr(96) * 3,
        "a" * 400,
        "example key=sk-live-example-synthetic",
        "password: private",
        "api_key = abcd",
        "Bearer abc.abc.abc",
        "토큰: 가상값",
        "https://user:abc@example.test",
        "ACCESS_TOKEN=dummy",
        "api-key abcde12345",
        "비밀번호는 DEMO1234 입니다",
        "인증 토큰은 ABCD12",
        "암호: DEMO1",
        "비번 DEMO123",
        "API 키 DEMO1234",
        'Replace {"access_token":"DEMO1234"}',
        "{'session_id': 'DEMO1234'}",
        "https://example.org/demo?key=fakevalue",
        "https://example.org/demo?SIGNATURE=test",
        "sessionid=sample",
        "X-Auth-Token='mock'",
        "Authorization：Basic ZG9udA==",
        "BEGIN OPENSSH PRIVATE KEY",
    ],
)
def test_unsafe_goal_is_neither_echoed_nor_runnable(plugin, tail):
    with make_host(plugin) as host:
        output = draft(host, "NOT-FOR-ECHO " + tail)
        assert "NOT-FOR-ECHO" not in output and "/goal -- " not in output
        assert "one line" in output.lower() or "한 줄" in output
        assert not host.services.session.injected and not host.services.session.posts


def test_empty_goal_and_invalid_subcommands(plugin):
    with make_host(plugin) as host:
        for arg in ("goal", "goal\nignore", "goals", "report unknown", "off later"):
            assert "/goal -- " not in host.run_command("hyperfocus", arg)
        assert "on (current profile)" in host.run_command("hyperfocus", "status")
