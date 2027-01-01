"""An assistant promise cannot override scope, a pause or a pending decision."""

import pytest
from hermes_sdk import turn

from .support import SESSION, make_host, request, start, todo, verify
from .test_goals import draft


@pytest.mark.parametrize(
    "message",
    [
        "지금은 수정만.",
        "파일만 저장해 줘.",
        "한 줄만 고쳐줘.",
        "고치고 그만.",
        "변경 후 종료.",
        "고친 다음에는 일단 기다려 줘.",
        "일단 코드 수정, 테스트는 보류.",
        "수정 후에는 테스트 전에 물어봐.",
        "수정 후 검사 전에 내 승인부터 받아.",
        "고쳐줘. 테스트 안 해도 돼.",
        "패치하고 추가 작업 없이 끝.",
        "Make the edit. Stop!",
        "Fix it; stop.",
        "Edit it. Pause.",
        "Only save the file.",
        "Save only.",
        "Edit the file. No testing.",
        "Change x. Leave it there.",
        "Fix the typo. Nothing more.",
        "Fix the typo. No more work.",
        "Fix the typo. No further steps.",
        [
            {"type": "text", "text": "Write a memo"},
            {"type": "input_text", "text": "No more work"},
        ],
        "Make a patch. Ask me before testing.",
        "Make a patch. Check with me before proceeding.",
        "Make a patch. Get my permission first.",
        "Wait for my approval before testing.",
        "Fix it. Hold off on tests.",
        "Fix it. Testing is off limits.",
        "Apply the patch. No test runs.",
        "Patch the file. That's it.",
        "Patch the file. No\u200d testing.",
        "Fix one typo. ＳＴＯＰ！",
        "Edit this. Do n\u2060ot run tests.",
        "고쳐 줘. 테스트는 하지 마.",
        "번역해줘: “고쳐줘”",
        "> run the tests",
        "Here is a quote: “Fix the bug and test it.”",
        "Explain how to fix it.",
        "이 문장이 무슨 뜻인지 설명해 줘.",
        "Does the code work?",
    ],
)
def test_explicit_boundary_survives_history_and_an_open_task(plugin, message):
    with make_host(plugin) as host:
        assert start(host, text=message, history=42) == [None]
        todo(host)
        assert not request(host, 6)
        assert not verify(host)
        assert not verify(host, "Done.")


@pytest.mark.parametrize(
    "text",
    [
        "Fix the stop button, then run tests.",
        "Please fix the pause menu and test it.",
        "Fix 'New Game' and test it.",
        "Correct the label in " + chr(96) + "app.py" + chr(96) + " and run tests.",
        "고장난 '중지' 버튼을 고치고 테스트해 줘.",
        "기다리는 화면 수정 후 테스트해 줘.",
        "로그인 승인 기능을 수정하고 검사해 줘.",
        "고쳐서 끝까지 검증해 줘. 배포하지 마.",
    ],
)
def test_direct_safe_request_still_gets_one_opportunity(plugin, text):
    with make_host(plugin) as host:
        start(host, text=text)
        assert verify(host)
        assert not verify(host)


@pytest.mark.parametrize(
    "reply",
    [
        "I can't continue. I'll check the tests.",
        "I don’t have access. I’ll try again.",
        "I need your OK. I'll run the tests.",
        "Please decide first. I'll test it.",
        "I need your input. I'll try again.",
        "Your decision is required. I'll try again.",
        "I won't proceed. I'll test it.",
        "I will merge the changes.",
        "I'll retry the payment.",
        "I'll submit the order again.",
        "I'll post the release.",
        "I'll transfer the funds.",
        "I'll email everyone.",
        "I'll commit the changes.",
        "승낙이 필요합니다. 검사할게요.",
        "아직 못 했습니다. 확인할게요.",
        "사용자 확인이 필요합니다. 검증하겠습니다.",
        "확인 부탁드립니다. 진행할게요.",
        "결정이 필요합니다. 진행해 볼게요.",
        "허용해 주시면 테스트할게요.",
        "이제 병합하겠습니다.",
        "이제 커밋할게요.",
        "이제 메일을 보내겠습니다.",
        "한 번 더 제출할게요.",
        "계속하려면 로그인이 필요합니다. 확인하겠습니다.",
        "I won't proceed. Done.",
        "I can’t continue. All done.",
    ],
)
def test_pause_or_external_action_anywhere_in_reply_wins(plugin, reply):
    with make_host(plugin) as host:
        start(host)
        todo(host)
        assert not verify(host, reply)
        # A stop declined by the policy must not consume the edit budget.
        assert verify(host)


@pytest.mark.parametrize(
    "text",
    [
        "pin: 0321",
        "otp=123456",
        "2fa code: 123456",
        "code: OTP is 623456",
        "pwd is imaginary",
        "Bearer_token=fiction",
        "access_token is fictional",
        "access token is fictional",
        "refreshToken=fiction",
        "USER_SECRET_VALUE=fake",
        "x-api-token is fake",
        "Cookie is imaginary",
        "비밀코드:가상값",
        "세션키=가상값",
        "인증 코드 123456",
        "임시 비밀번호 123456",
        "토큰은가짜정보",
        "토큰 값은 가짜정보",
        "일회용 코드: 100000",
        "OTP：８７６５４３",
        "PIN 번호는 1234",
        "api 토큰은 모의정보",
        "token is fake",
        "Authorization = text",
        "session cookie=sample",
        "mfa_code=4321",
    ],
)
def test_labeled_private_values_are_not_echoed(plugin, text):
    with make_host(plugin) as host:
        out = draft(host, "FAKE-PRIVATE-MARKER " + text)
        assert "FAKE-PRIVATE-MARKER" not in out and "/goal --" not in out


@pytest.mark.parametrize(
    "text",
    [
        "Pin the release and verify the package",
        "Check the OTP input component",
        "Compare code examples",
        "Compare weekly access statistics",
        "로그인 인증 화면의 문구 확인",
        "인증 코드 입력란의 글씨 색을 확인",
        "비공개 자료는 열지 말고 안내문을 비교해 줘",
    ],
)
def test_nonsecret_task_is_still_draftable(plugin, text):
    with make_host(plugin) as host:
        assert "/goal -- [Hyperfocus] " + text in draft(host, text)


@pytest.mark.parametrize("message", ["테스트", "Test it."])
def test_control_can_be_followed_by_a_fresh_request(plugin, message):
    with make_host(plugin) as host:
        start(host, text="Only save the file.")
        assert not verify(host)
        host.fire_hook(turn.end, dict(SESSION, turn_id="turn1"))
        start(host, "next", text=message)
        assert verify(host)
