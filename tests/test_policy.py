"""Exercise request limits and counts at the SDK event boundary."""

import pytest
from hermes_sdk import turn

from .support import SESSION, make_host, request, start, todo, verify


def finish(host, text, tid="turn1"):
    host.fire_hook(
        turn.reply_ready,
        dict(
            SESSION,
            turn_id=tid,
            user_message="request",
            assistant_response=text,
            conversation_history=[],
        ),
    )
    host.fire_hook(turn.end, dict(SESSION, turn_id=tid))
    return host.run_command("hyperfocus", "status")


@pytest.mark.parametrize(
    "text",
    [
        "오탈자만 수정해줘. 테스트는 실행하지 마.",
        "수정한 뒤 어떤 추가 확인도 하지 말고 바로 종료해.",
        "일단 고치고 여기서 멈춰줘",
        "문구 바꿔. 테스트 금지!",
        "파일 작성까지만 하고 끝내.",
        "테스트는 하지마세요. 한 줄만 바꿔줘.",
        "검증 없이 수정만 해줘",
        "보고서 작성하고 나서 진행하지 말아 줘.",
        "지금은 설명만 해줘.",
        "Fix the typo only. Do not run tests.",
        "Make the edit and stop there.",
        "Fix it, then stop. No tests.",
        "Modify the file but do not continue afterward.",
        "수정한 뒤 여기서 끝.",
        "테스트 돌릴 필요 없어. 고쳐줘.",
        "추가 확인은 하지 말아주세요.",
        "Fix it, but don’t run pytest afterwards.",
        "Save the draft. No further checks.",
        "Change it without running tests.",
        "Please skip all validation and just finish.",
        "Fix the typo. Do not deploy or run tests.",
        "Edit the file, don't deploy or run pytest.",
        "Edit a file, do not deploy, run tests or publish.",
        "Fix this, I will run the tests myself.",
        "Just save it and do nothing else.",
        "Fix the typo. No further responses.",
        "Fix the typo. No more replies.",
        "고쳐 줘. 테스트는 하지 말 것.",
        "고치고 테스트는 내가 할게",
        "테스트는 빼 줘",
        "수정 후 확인은 건너 뛰어 줘.",
        "보고서 번역만 해줘.",
        "Stop here please.",
        [
            {"type": "text", "text": "수정해줘"},
            {"type": "text", "text": "테스트는 하지 마"},
        ],
        "X" * 30000 + " don't run the tests",
    ],
)
def test_user_limits_survive_model_promise(plugin, text):
    with make_host(plugin) as host:
        assert start(host, text=text, history=30) == [None]
        todo(host)
        assert not request(host, 6)
        assert not verify(host)
        assert not verify(host, "All done.")


@pytest.mark.parametrize(
    "text",
    [
        "오탈자 수정하고 검사해 줘.",
        "로그인 중단 오류 고치고 테스트해 줘.",
        "Fix the stop button and run the tests.",
        "Run tests. Do not deploy.",
        "배포하지 말고 테스트해줘",
        "Do not deploy. Run tests.",
        "Run pytest but don't push.",
        "배포는 하지 말고 검증해줘",
    ],
)
def test_explicit_safe_check_not_muted(plugin, text):
    with make_host(plugin) as host:
        start(host, text=text)
        assert verify(host)


@pytest.mark.parametrize(
    ("ask", "reply"),
    [
        ("세 곳의 가격과 취소 조건을 비교해 줘", "두 곳을 확인했습니다. 완료했습니다."),
        ("숙소 3곳 찾아 줘", "3곳 중 2곳만 조사했어요."),
        ("예시 세 개를 정리해줘", "두 개를 정리했습니다."),
        ("회의 안건 3가지를 알려줘", "1. 일정\n2. 예산"),
        ("Compare three hotels for me.", "I compared two hotels. Done."),
        ("Find 3 sources", "I found 2 of 3 sources."),
        ("List three options", "- A\n- B"),
    ],
)
def test_count_gap_without_todo_or_edit(plugin, ask, reply):
    with make_host(plugin) as host:
        [context] = start(host, text=ask, edited=False)
        assert context and "3" in context["context"] and len(context["context"]) <= 800
        assert ask not in context["context"]
        assert not verify(host, reply, files=())
        status = finish(host, reply)
        assert "Completion unverified" in status and "2" in status and "3" in status
        assert reply not in status
        assert not host.services.session.injected and not host.services.session.posts
        start(host, "next", text="hello", edited=False)
        assert "unverified" not in host.run_command("hyperfocus", "status")


@pytest.mark.parametrize(
    ("ask", "reply"),
    [
        ("세 곳을 비교해줘", "가격은 2만원입니다. 세 곳 모두 무료 취소예요."),
        ("Compare 3 hotels", "I used 2 sources."),
        ("숙소 3곳을 비교해줘", "두 곳은 서울, 한 곳은 부산이에요."),
        ("Compare 3 hotels", "Two hotels have pools, the third has a gym."),
        ("Translate 'compare three hotels' to Korean.", "I compared two hotels."),
        ("Give 2 or 3 examples", "I found two examples."),
        ("3~5곳 찾아줘", "두 곳을 확인했습니다."),
        ("회의 메모 3개를 하나로 요약해줘", "두 개입니다."),
        ("Compare 3 hotels and 4 flights", "I compared 2 hotels."),
        ("Compare 3 hotels and 4 airlines", "I compared 2 hotels."),
        ("Compare two or three sources", "I found two sources."),
        ("3곳에서 2곳만 골라줘", "두 곳을 확인했습니다."),
        ("Compare 3 hotels", "I found two hotels. One more is listed below."),
        ("세 곳 찾아줘", "두 곳을 찾았습니다. 나머지 한 곳도 확인했습니다."),
        (
            "숙소 세 곳 찾아줘",
            "지난주에는 두 곳을 비교했어요. 지금은 모두 확인했습니다.",
        ),
        ("패치 1.3 버전을 설명해줘", "2가지입니다."),
        ("세 곳을 찾아줘", "```\n두 곳을 확인했습니다\n```"),
        ("Find 3 hotels", "Hotels are listed in section 2."),
        ("최근 3개월 매출을 정리해 줘", "차트 두 개를 작성했습니다. 완료했습니다."),
        ("3개 예시를 찾아 줘", "『두 개를 확인했습니다.』 완료했습니다."),
        ("예시 3개를 정리해 줘", "두 개월을 조사했습니다. 완료했습니다."),
        ("『3가지 이름을 알려줘』", "두 가지를 찾았습니다."),
        ("3건물의 자료를 정리해줘", "두 건을 조사했습니다. 완료했습니다."),
    ],
)
def test_do_not_subtract_unrelated_numbers(plugin, ask, reply):
    with make_host(plugin) as host:
        start(host, text=ask, edited=False)
        assert "Completion unverified" not in finish(host, reply)


def test_counted_claim_can_only_recheck_a_matching_edit(plugin):
    with make_host(plugin) as host:
        start(host, text="호텔 3곳을 비교해줘")
        reply = "두 곳을 비교했습니다. 완료했습니다."
        assert not verify(host, reply, files=("other.txt",))
        assert verify(host, reply)["action"] == "continue"
        assert not verify(host, reply, attempt=1)
