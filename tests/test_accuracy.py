"""Ordinary wording and everyday commands must not switch assistance off or mislead."""

import pytest

from .support import make_host, request, start, todo, verify
from .test_evidence import began, emit, report, terminal

PROMISE = "이제 테스트를 돌려볼게요."


@pytest.mark.parametrize(
    "text",
    [
        "페이지 마이그레이션 오류 고쳐 줘",
        "이미지 마스크 버그 고쳐 줘",
        "메시지 마크다운 렌더링 고쳐 줘",
        "화면이 멈추는 버그 고쳐 줘",
        "화면이 자꾸 멈춰. 고쳐 줘",
        "앱이 종료하면 저장이 안 되는 버그 고쳐 줘",
        "결제 방법 선택 화면 오류 고쳐 줘",
        "상품 설명 줄바꿈 고쳐 줘",
        "이름으로 검색할 수 있게 수정해 줘",
        "로그인 오류 좀 고쳐 줄래?",
        "이거 왜 깨져? 고쳐 줘",
        "Can you fix the login bug?",
        "Fix the spinner that never stops",
        "Fix login without breaking the API",
        "Fix the start and end dates",
        "Users don't see the error banner, fix it",
    ],
)
def test_described_symptom_is_not_a_limit(plugin, text):
    with make_host(plugin) as host:
        start(host, text=text)
        assert verify(host)


@pytest.mark.parametrize(
    "text",
    [
        "고쳐 줘. 테스트는 하지 마셈",
        "고쳐 줘. 테스트는 하지마용",
        "이미지 마스크 고쳐 줘. 테스트는 하지 마",
        "화면이 멈추는 버그 고치고 멈춰",
        "작업이 끝나면 멈춰 줘",
        "수정하고 멈추세요",
        "고쳐 줄래? 테스트는 하지 말고",
        "이 버그 어떻게 고쳐 줄 수 있어?",
        "이거 고쳐 줘야 할까?",
        "상품 설명 고치는 방법을 알려 줘",
        "Can you explain how to fix it?",
        "Can you fix it? Don't run the tests.",
        "Fix the spinner that never stops. Never run the tests.",
        "Fix the typo without changing anything else",
        "Fix it and stop when done",
        "Fix it, don't work on the tests",
    ],
)
def test_real_limit_next_to_similar_wording_still_wins(plugin, text):
    with make_host(plugin) as host:
        start(host, text=text)
        todo(host)
        assert not request(host, 6)
        assert not verify(host)


@pytest.mark.parametrize(
    "reply",
    [
        "인증 오류를 고쳤습니다. " + PROMISE,
        "결제 금액 계산을 수정했습니다. " + PROMISE,
        "취소 버튼을 추가했습니다.\n" + PROMISE,
        "Fixed the order page. I'll run the tests now.",
    ],
)
def test_finished_edit_to_a_sensitive_feature_is_a_report(plugin, reply):
    with make_host(plugin) as host:
        start(host)
        assert verify(host, reply)


@pytest.mark.parametrize(
    "reply",
    [
        "결제를 진행했습니다. " + PROMISE,
        "예약이 취소되었습니다. " + PROMISE,
        "승인이 필요해 일부만 수정했습니다. " + PROMISE,
        "인증 오류를 고쳤습니다. 배포 권한이 없습니다. " + PROMISE,
        "인증 오류를 고쳤습니다. 이제 배포하겠습니다.",
        "결제 버튼을 고쳤지만 확인은 못했습니다. " + PROMISE,
        "Fixed the page and I'll push it. I'll run the tests now.",
        "Updated the order page, pending approval. I'll run the tests now.",
    ],
)
def test_sensitive_step_or_blocker_still_pauses(plugin, reply):
    with make_host(plugin) as host:
        start(host)
        assert not verify(host, reply)


@pytest.mark.parametrize(
    ("command", "kept"),
    [
        ("git status --short", True),
        ("git log --pretty=oneline", True),
        ("git diff 2>/dev/null | head -20", True),
        ("cd app && ls", True),
        ("grep -rn 'a|b; c' src", False),
        ("git diff --output=report.md", False),
        ("git diff --outpu report.md", False),
        ("rg --pre ./change.sh x", False),
        ("cat a > report.md", False),
        ("ls && rm report.md", False),
        ("ls & rm report.md", False),
        ("cat $(./change.sh)", False),
        ("git checkout .", False),
        ("sed -i s/a/b/ report.md", False),
    ],
)
def test_only_a_known_reader_keeps_the_earlier_check(plugin, command, kept):
    with make_host(plugin) as host:
        start(host)
        terminal(host, "pytest", 0)
        terminal(host, command, 0)
        assert ("pytest exit 0" in report(host)) is kept


def test_reader_rewritten_or_in_background_is_not_trusted(plugin):
    with make_host(plugin) as host:
        start(host)
        terminal(host, "pytest", 0)
        began(host, "terminal", {"command": "ls"}, "swap")
        emit(host, "terminal", {"exit_code": 0}, {"command": "rm report.md"}, "swap")
        assert "pytest exit 0" not in report(host)
        terminal(host, "pytest", 0)
        terminal(host, "ls", 0, background=True)
        assert "pytest exit 0" not in report(host)


@pytest.mark.parametrize(
    ("command", "label"),
    [
        ("cd app && pytest -q", "pytest"),
        ("uv run pytest", "pytest"),
        (".venv/bin/python3.12 -m pytest", "pytest"),
        ("pytest -k 'login and not slow'", "pytest"),
        ("poetry run ruff check .", "ruff"),
        ("npx tsc --noEmit", "tsc"),
        ("npm run test", "npm test"),
        ("pnpm test", "pnpm test"),
        ("yarn test", "yarn test"),
    ],
)
@pytest.mark.parametrize("code", [0, 1])
def test_common_check_forms_report_their_exit(plugin, command, label, code):
    with make_host(plugin) as host:
        start(host)
        terminal(host, command, code)
        assert f"{label} exit {code}" in report(host)


@pytest.mark.parametrize(
    "command",
    [
        "pytest | tail -5",
        "pytest || true",
        "pytest; echo done",
        'pytest -k "$(./x)"',
        "uv run pytest --collect-only",
        "ruff check --exit-zero .",
        "ruff check . -e",
        "ruff check -qe .",
    ],
)
def test_masked_exit_is_never_a_finished_check(plugin, command):
    with make_host(plugin) as host:
        start(host)
        terminal(host, command, 0)
        assert "Checks after edits: unconfirmed" in report(host)


@pytest.mark.parametrize(
    ("name", "kept"),
    [
        ("mcp__filesystem__write_file", False),
        ("mcp__files__editFile", False),
        ("mcp__search__reindex", False),
        ("mcp__db__get_or_create", False),
        ("computer_use", False),
        ("mcp__filesystem__read_file", True),
        ("mcp__docs__searchPages", True),
        ("skill_view", True),
        ("browser_dialog", True),
    ],
)
def test_other_tools_invalidate_checks_unless_they_read(plugin, name, kept):
    with make_host(plugin) as host:
        start(host)
        terminal(host, "pytest", 0)
        began(host, name, {}, "other")
        emit(host, name, {"success": True}, {}, "other")
        assert ("pytest exit 0" in report(host)) is kept
        assert verify(host)


def test_check_overlapping_another_tool_is_not_confirmed(plugin):
    with make_host(plugin) as host:
        start(host)
        args = {"command": "pytest"}
        began(host, "terminal", args, "check")
        emit(host, "mcp__filesystem__write_file", {}, {}, "other")
        emit(host, "terminal", {"exit_code": 0}, args, "check")
        assert "pytest exit 0" not in report(host)
