"""Give ordinary requests a small, bounded set of relevant checks."""

import pytest

from .support import make_host, request, start


@pytest.mark.parametrize(
    ("ask", "hint"),
    [
        ("숙소별 취소 규정과 가격을 비교해 줘", "source"),
        ("Research the available train fares.", "source"),
        ("회의록에서 보고서를 작성해 줘", "audience"),
        ("Write a report for the team", "audience"),
        ("지난달 매출 합계와 누락을 계산해 줘", "units"),
        ("Calculate the totals in the CSV file.", "units"),
        ("브라우저에서 신청 상태를 확인해 줘", "resubmit"),
        ("Check my order status in the browser.", "resubmit"),
    ],
)
def test_relevant_check_is_available_without_todos_or_edits(plugin, ask, hint):
    with make_host(plugin) as host:
        [note] = start(host, text=ask, edited=False)
        assert note and hint in note["context"]
        assert len(note["context"]) <= 800
        assert ask not in note["context"] and "skill_view" not in note["context"]
        assert hint in host.run_command("hyperfocus", "report")
        assert not request(host, 2)


@pytest.mark.parametrize(
    "ask",
    [
        "Translate this report into English.",
        "브라우저 사용법이 뭐야?",
        "회의록을 보고서로 작성할 수 있어?",
        "조사 방법을 설명해 줘.",
        "Please explain how to compare fares.",
        "This email says “calculate the total”.",
        "> Write a report\nWhat did this person request?",
        "총액 계산해줘. 추가 확인은 하지 마.",
        "보고서 한 줄만 번역해 줘.",
        "서류 보관함 위치 알려줘",
    ],
)
def test_simple_answers_quotes_questions_and_prohibitions_stay_quiet(plugin, ask):
    with make_host(plugin) as host:
        assert start(host, text=ask, edited=False) == [None]


def test_mixed_request_has_fixed_bounded_guidance_only(plugin):
    with make_host(plugin) as host:
        text = "PRIVATE_NAME 세 곳의 비용을 비교하고 합계를 계산해 보고서를 작성하고 브라우저에서 주문 상태를 확인해 줘"
        [note] = start(host, text=text, edited=False)
        assert note
        instructions = note["context"]
        assert all(
            hint in instructions
            for hint in ("source", "units", "audience", "resubmit", "3 items")
        )
        assert "PRIVATE_NAME" not in instructions and len(instructions) <= 800
        assert "PRIVATE_NAME" not in host.call_tool("hyperfocus_check")
        assert len(host.run_command("hyperfocus", "report")) <= 1200
        start(host, "other", text="안녕", edited=False)
        assert "resubmit" not in host.run_command("hyperfocus", "report")
