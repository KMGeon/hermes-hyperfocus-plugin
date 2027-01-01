"""Exercise interrupted, out-of-order and inconsistent Hermes observations."""

import pytest

from .support import make_host, request, start, todo, verify
from .test_evidence import began, emit, report, terminal

PYTEST = {"command": "pytest"}
FILE = {"path": "report.md"}
BODY = {"content": "1|sample", "total_lines": 1, "truncated": False}


@pytest.mark.parametrize(
    "result",
    [
        {"exit_code": 1},
        {"exit_code": 0},
        {"error": "unknown"},
        {"exit_code": 0, "timed_out": True},
    ],
)
def test_missing_start_cannot_leave_an_older_success_visible(plugin, result):
    with make_host(plugin) as host:
        start(host)
        terminal(host, "pytest", 0)
        emit(host, "terminal", result, PYTEST, "orphan")
        summary = report(host)
        assert "pytest exit 0" not in summary
        assert "Terminal exit 0" not in summary
        assert "incomplete" in summary or "No request" in summary


@pytest.mark.parametrize("changed", ["command", "workdir", "background"])
def test_completion_must_match_the_work_that_started(plugin, changed):
    with make_host(plugin) as host:
        start(host)
        began(host, "terminal", {"command": "pytest", "workdir": "/first"})
        args = {"command": "pytest", "workdir": "/first"}
        args[changed] = {
            "command": "pytest tests/b",
            "workdir": "/other",
            "background": True,
        }[changed]
        emit(host, "terminal", {"exit_code": 0}, args)
        assert "pytest exit 0" not in report(host)
        assert "Terminal exit 0" not in report(host)


def test_read_started_for_another_file_is_unverified(plugin):
    with make_host(plugin) as host:
        start(host)
        began(host, "read_file", {"path": "other"})
        emit(host, "read_file", BODY, FILE)
        assert "Read back: 0" in report(host)


@pytest.mark.parametrize("untrusted", ["true", "false", 0, 1, [], {}])
def test_verified_field_is_strict(plugin, untrusted):
    with make_host(plugin) as host:
        start(host, edited=False)
        emit(host, "write_file", {"bytes_written": 1, "verified": untrusted}, FILE)
        assert not verify(host)
        assert "Files changed:" not in report(host)


@pytest.mark.parametrize(
    "extra",
    [
        {"verified": False},
        {"cancelled": True},
        {"blocked": True},
        {"timed_out": True},
        {"running": True},
        {"no_change": True},
        {"success": 0},
        {"success": "false"},
        {"bytes_written": False},
        {"files_modified": [None, "report.md"]},
        {"files_modified": ["report.md", ""]},
        {"files_modified": ["report.md"] * 129},
        {"files_modified": "report.md"},
    ],
)
def test_uncertain_write_cannot_supply_a_followup(plugin, extra):
    with make_host(plugin) as host:
        start(host, edited=False)
        emit(host, "write_file", {"bytes_written": 5, **extra}, FILE)
        assert "Files changed:" not in report(host)
        assert not verify(host)


@pytest.mark.parametrize(
    "tool", ["write_file", "patch", "execute_code", "delegate_task"]
)
def test_started_mutation_invalidates_older_terminal_and_prevents_new_success(
    plugin, tool
):
    with make_host(plugin) as host:
        start(host)
        terminal(host, "pytest", 0)
        began(host, tool, FILE, "pending")
        assert "Terminal exit 0" not in report(host)
        terminal(host, "pytest", 0)
        assert "pytest exit 0" not in report(host)
        assert not verify(host)
        emit(host, tool, {"success": True, "bytes_written": 2}, FILE, cid="pending")
        terminal(host, "pytest", 0)
        assert "pytest exit 0" in report(host)


@pytest.mark.parametrize(
    "command",
    [
        "pytest --setup-plan",
        "pytest --fixtures",
        "pytest --fixtures-per-test",
        "pytest --markers",
        "pytest --collectonly",
        "pytest --trace-config",
        "pytest --showfixtures",
        "pytest --help",
        "npm test --dry-run=true",
        "npm test --ignore-scripts --dry-run",
        "ruff check --show-files",
        "ruff check --show-settings",
        "ruff check --add-noqa",
        "ruff check --fix-only",
        "tsc --noEmit false",
        "tsc --noEmit --listFilesOnly",
        "npm run build --help",
        "python3 -m pytest --collect-only",
        "pytest --version --quiet",
        "npm test --version",
    ],
)
def test_listing_dry_run_or_mutating_commands_do_not_count_as_checks(plugin, command):
    with make_host(plugin) as host:
        start(host)
        terminal(host, command, 0)
        assert "Checks after edits: unconfirmed" in report(host)


@pytest.mark.parametrize("status", ["canceled", "timeout", "timed_out", "interrupted"])
def test_cancelled_or_timed_out_action_never_invites_retry(plugin, status):
    with make_host(plugin) as host:
        start(host)
        todo(host)
        emit(host, "custom_tool", {"error": "interrupted"}, status=status)
        assert not request(host, 8) and not verify(host)


@pytest.mark.parametrize(
    "flag", ["timed_out", "timeout", "cancelled", "running", "background"]
)
def test_uncertain_terminal_does_not_invite_retry(plugin, flag):
    with make_host(plugin) as host:
        start(host)
        began(host, "terminal", PYTEST)
        emit(host, "terminal", {"exit_code": 0, flag: True}, PYTEST)
        assert "pytest exit 0" not in report(host)
        assert not verify(host)


def test_unmatched_start_and_fresh_result_cannot_mask_pending_checks(plugin):
    with make_host(plugin) as host:
        start(host)
        began(host, "terminal", PYTEST, "still-running")
        terminal(host, "pytest", 0)
        assert "Final result not observed" in report(host)
        assert not verify(host, "I'll run the tests.")
        emit(
            host, "terminal", {"exit_code": 4}, PYTEST, "still-running", status="error"
        )
        assert "pytest exit 4" in report(host)


@pytest.mark.parametrize("name", ["terminal", "read_file"])
def test_unbounded_parallelism_does_not_create_evidence(plugin, name):
    with make_host(plugin) as host:
        start(host)
        args = PYTEST if name == "terminal" else FILE
        for i in range(34):
            began(host, name, args, str(i))
        emit(host, name, {"exit_code": 0} if name == "terminal" else BODY, args, "33")
        summary = report(host)
        assert "incomplete" in summary
        assert "pytest exit 0" not in summary and "Read back: 1" not in summary


@pytest.mark.parametrize(
    "name, result, phrase",
    [
        ("web_search", {"success": True, "data": {"web": False}}, "Search results"),
        (
            "web_extract",
            {"results": [{"success": 0, "content": "not a page"}]},
            "Page text",
        ),
        ("web_extract", {"results": True}, "Page text"),
        ("browser_exec", {"success": True, "exit_code": False}, "Browser exit"),
        (
            "browser_exec",
            {"success": True, "exit_code": 0, "cancelled": True},
            "Browser exit",
        ),
    ],
)
def test_malformed_payload_is_not_observed_as_success(plugin, name, result, phrase):
    with make_host(plugin) as host:
        start(host, edited=False)
        emit(host, name, result)
        assert phrase not in report(host)
