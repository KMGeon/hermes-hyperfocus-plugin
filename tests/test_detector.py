"""Checks for detector.is_announced_step, the rules that spot a reply ending on an announced step.

The first two tables are the examples the design fixes for AC-2: twelve replies that must be caught
and sixteen that must not. They are copied from the design as they stand. The groups after them walk
the design's nine steps in order.

A caught reply makes the plugin tell the model to carry the announced step out now. So steps 3 to 6
are wider than the design's own examples: a sentence that waits for the user's approval,
confirmation or answer, that follows a question, or that says what the agent will not do must never
be caught. The groups named "must never be caught" pin that.

The function runs inside a hook that has to answer at once, so the last group checks that long and
hostile input is judged quickly.
"""

from __future__ import annotations

import ast
import importlib
import sys
import time

import pytest

DETECTOR_MODULE = "hermes_plugins.hyperfocus.detector"


@pytest.fixture
def detector(load_plugin):
    """The detector module, imported through the freshly loaded plugin package."""
    load_plugin()
    return importlib.import_module(DETECTOR_MODULE)


@pytest.fixture
def is_announced_step(detector):
    return detector.is_announced_step


# --- the design's example table (AC-2) ---------------------------------------------------------

DESIGN_ANNOUNCED = [
    "이제 REPORT.md를 작성하겠습니다.",
    "테스트를 돌려볼게요.",
    "먼저 설정 파일을 확인해 보겠습니다",
    "다음으로 README를 고칠게요!",
    "I'll fix the failing test.",
    "Let me check the logs.",
    "Now I'll update the README.",
    "Next, I will run the migration.",
    "I'm going to refactor the parser",
    "고친 내용:\n- a.py 수정\n\n이제 테스트를 실행하겠습니다.",
    "Okay, let me run the build.",
    "수정을 진행하겠습니다…",
]

DESIGN_NOT_ANNOUNCED = [
    "REPORT.md를 작성했습니다.",
    "테스트를 돌려볼까요?",
    "원하시면 테스트도 추가하겠습니다.",
    "나중에 문서도 정리하겠습니다.",
    "I fixed the failing test and all 12 tests pass.",
    "Let me know if you want me to add tests.",
    "Should I update the README?",
    "I'll do that later if needed.",
    "If you want, I'll refactor the parser.",
    "알겠습니다.",
    "승인을 기다리겠습니다.",
    "변경 사항은 다음과 같습니다:\n- a.py\n- b.py",
    "I'll wait for your approval.",
    "",
    " \n\t  \n",
    "이제 이 명령을 실행하겠습니다.\n```bash\npytest -q\n```",
]


def test_design_table_is_complete():
    assert len(DESIGN_ANNOUNCED) == 12
    assert len(DESIGN_NOT_ANNOUNCED) == 16
    assert len(set(DESIGN_ANNOUNCED)) == 12
    assert len(set(DESIGN_NOT_ANNOUNCED)) == 16


@pytest.mark.parametrize("text", DESIGN_ANNOUNCED)
def test_design_examples_that_must_be_caught(is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("text", DESIGN_NOT_ANNOUNCED)
def test_design_examples_that_must_not_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    "이제 테스트를 실행하겠습니다.",
    "I'll fix the failing test.",
    "다음으로 README를 고칠게요!",
    "Let me check the logs.",
    "I'll remove the wait loop.",
    "타임아웃 대기 로직을 고치겠습니다.",
])
def test_plain_announcements_stay_caught(is_announced_step, text):
    assert is_announced_step(text) is True


# --- the interface -----------------------------------------------------------------------------


@pytest.mark.parametrize("value", [
    None,
    0,
    1,
    3.5,
    True,
    b"I'll fix the failing test.",
    ["I'll fix the failing test."],
    ("I'll fix the failing test.",),
    {"text": "I'll fix the failing test."},
    object(),
])
def test_input_that_is_not_a_string_is_never_announced(is_announced_step, value):
    assert is_announced_step(value) is False


def test_detector_imports_only_the_standard_library(detector):
    with open(detector.__file__, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())

    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "detector.py must not import its sibling modules"
            imported.add((node.module or "").split(".")[0])

    assert imported <= set(sys.stdlib_module_names)


# --- step 1: empty text and a closing code fence ----------------------------------------------


@pytest.mark.parametrize("text", [
    "\n",
    "\t",
    "```",
    "Let me run this:\n```bash\npytest -q\n```",
    "Let me run this:\n```bash\npytest -q\n```\n\n",
    # The fence closes on the announcing line itself, so only step 1 keeps this one out.
    "```text\nI'll fix the failing test.```",
])
def test_step1_empty_text_or_a_closing_code_fence(is_announced_step, text):
    assert is_announced_step(text) is False


def test_step1_surrounding_whitespace_is_ignored(is_announced_step):
    assert is_announced_step("\n\n  I'll fix the failing test.  \n\n") is True
    assert is_announced_step("\n  이제 테스트를 실행하겠습니다.\n\t") is True


def test_step1_a_code_fence_earlier_in_the_reply_does_not_matter(is_announced_step):
    assert is_announced_step("```bash\npytest -q\n```\n이제 결과를 확인하겠습니다.") is True
    assert is_announced_step("```bash\npytest -q\n```\nNow I'll read the output.") is True


# --- step 2: only the last sentence counts ----------------------------------------------------


@pytest.mark.parametrize("text", [
    "The parser is fixed. Now I'll update the README.",
    "The parser is fixed! Let me run the build.",
    "The parser looks fixed. I'll check the logs.",
    "설정 파일을 고쳤습니다. 이제 테스트를 돌려볼게요.",
    "All 12 tests pass.\nNext, I will run the migration.",
    "All 12 tests pass.\r\nNext, I will run the migration.",
    "수정했습니다。I'll run the tests",
    "이제 테스트를 실행하겠습니다。",
])
def test_step2_an_announcement_in_the_last_sentence_is_caught(is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("text", [
    "I'll fix the failing test. All 12 tests pass.",
    "Let me check the logs… Nothing unusual there.",
    "이제 테스트를 돌려볼게요. 결과는 아래에 정리했습니다.",
    "I'll fix the failing test.\nAll 12 tests pass",
    "이제 테스트를 실행하겠습니다.\n\n- a.py: 통과\n- b.py: 통과",
    "I'll run the tests。수정했습니다",
])
def test_step2_an_announcement_before_the_last_sentence_is_not_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    "I'll update README.md",
    "Now I'll bump the version to 1.0.8.",
    "Let me open tests/test_detector.py and rerun it.",
])
def test_step2_a_dot_inside_a_name_does_not_end_the_sentence(is_announced_step, text):
    assert is_announced_step(text) is True


def test_step2_last_sentence_longer_than_200_characters_is_not_caught(is_announced_step):
    at_limit = "I'll " + "a" * 195
    over_limit = "I'll " + "a" * 196
    assert len(at_limit) == 200
    assert len(over_limit) == 201

    assert is_announced_step(at_limit) is True
    assert is_announced_step(over_limit) is False

    korean_at_limit = "가" * 195 + "하겠습니다"
    korean_over_limit = "가" * 196 + "하겠습니다"
    assert len(korean_at_limit) == 200
    assert len(korean_over_limit) == 201

    assert is_announced_step(korean_at_limit) is True
    assert is_announced_step(korean_over_limit) is False


def test_step2_length_limit_applies_to_the_last_sentence_only(is_announced_step):
    long_report = "Summary of the work so far: " + "a" * 400 + "."

    assert is_announced_step(long_report + " Now I'll update the README.") is True
    assert is_announced_step(long_report + "\n이제 테스트를 실행하겠습니다.") is True


@pytest.mark.parametrize("text", [
    # A closing colon, emphasis marks, quotes, brackets and pictographs are not part of the sentence.
    "이제 테스트를 실행하겠습니다:",
    "**이제 테스트를 실행하겠습니다.**",
    "_이제 테스트를 실행하겠습니다._",
    "\"이제 테스트를 실행하겠습니다.\"",
    "(이제 테스트를 실행하겠습니다.)",
    "이제 `pytest -q`를 실행하겠습니다~",
    "이제 테스트를 돌려볼게요 🚀",
    "이제 테스트를 돌려볼게요! 🚀",
    "**I'll fix the failing test.**",
    "수정했습니다. **이제 테스트를 실행하겠습니다.**",
    "The parser is fixed. *Now I'll update the README.*",
    "**Fixed.** Now I'll update the README.",
    "✅ 수정 완료. 이제 테스트를 실행하겠습니다.",
    # Neither is the list marker that opens the line.
    "- I'll run the tests now.",
    "* Let me check the logs.",
    "1. I'll run the migration.",
    "1) I'll run the migration.",
    "> I'll run the migration.",
    "- [ ] I'll run the migration.",
    "- 이제 테스트를 실행하겠습니다.",
])
def test_step2_markup_around_the_last_sentence_is_ignored(is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("text", [
    "**테스트를 돌려볼까요?**",
    "이제 배포할까요? 🚀",
    "I'll fix it, okay? 🙂",
    "(I'll deploy it now, shall I?)",
    "- I'll wait for your approval.",
    "**원하시면 테스트도 추가하겠습니다.**",
    "- 나중에 문서도 정리하겠습니다.",
    "**완료했습니다.**",
    "> 테스트가 모두 통과했습니다.",
    "- a.py: 수정 완료 ✅",
    "🚀",
    "**",
])
def test_step2_markup_does_not_hide_what_keeps_a_sentence_out(is_announced_step, text):
    assert is_announced_step(text) is False


# --- step 3: questions -------------------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "I'll fix the failing test, okay?",
    "Let me rerun the build, shall I?",
    "Now I'll update the README, right?!",
    "이대로 진행하겠습니다?",
    "테스트를 돌려볼게요?",
    "이대로 진행하겠습니다？",
    "I'll fix the failing test, okay？",
])
def test_step3_a_question_mark_wins_over_an_announcement(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    "제가 테스트도 같이 돌려볼까요",
    "이대로 진행해도 되나요.",
    "이 방향이 맞는 건가요",
    "이대로 계속 진행하겠습니까.",
    "테스트도 같이 넣을까",
    "이 파일도 제가 고칠까.",
])
def test_step3_korean_question_endings_without_a_question_mark(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # Mixed sentences that open like an English announcement: only step 3, which runs before
    # step 7, keeps them out. One per ending in the design's list.
    "I'll 이 부분도 같이 고칠까요",
    "Let me 이대로 진행해도 되나요.",
    "I will 이 방향으로 가는 게 맞는 건가요",
    "I'm going to 이대로 계속 진행하겠습니까",
    "I'll 테스트도 같이 넣을까",
    "Let me 이 파일도 같이 고칠까",
])
def test_step3_korean_question_endings_are_checked_before_the_english_rule(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # The question is on the same line.
    "어느 쪽이 좋을까요? 우선 A안으로 진행하겠습니다.",
    "Should I deploy? I'll start right away.",
    "Is the parser fixed? I'll check the logs.",
    "이대로 진행해도 될까요. 바로 시작하겠습니다.",
    "Which one do you prefer? 🙂 I'll go with A for now.",
    "**Should I deploy?** I'll start right away.",
    # The question is on the line above, with or without an empty line between.
    "Should I deploy?\nI'll start right away.",
    "어느 쪽이 좋을까요?\n\n우선 A안으로 진행하겠습니다.",
    "- 배포할까요?\n- 이제 테스트를 실행하겠습니다.",
    "다음 중 어느 쪽으로 할까요\n우선 A안으로 진행하겠습니다.",
])
def test_step3_a_sentence_that_follows_a_question_must_never_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    "고쳤습니다. 이제 테스트를 실행하겠습니다.",
    "The parser is fixed. Now I'll update the README.",
    "고쳤습니다.\n\n이제 테스트를 실행하겠습니다.",
    # Only the sentence directly in front counts.
    "Should I deploy? Not yet. I'll run the tests first.",
    "질문이 하나 있었는데요? 해결됐습니다. 이제 테스트를 실행하겠습니다.",
    "Should I deploy?\nNot yet.\nI'll run the tests first.",
])
def test_step3_a_sentence_that_follows_a_statement_is_still_caught(is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("text", [
    # A rule line between the question and the sentence is passed over like an empty line.
    "Should I deploy?\n\n---\n\nI'll start right away.",
    "어느 쪽이 좋을까요?\n***\n우선 A안으로 진행하겠습니다.",
    "Should I deploy?\n___\n\n===\nI'll start right away.",
    # Options listed under a question still answer to it.
    "어느 쪽으로 할까요?\n- A안: 빠름\n- B안: 안전\n\n우선 A안으로 진행하겠습니다.",
    "Which option do you prefer?\n1. Fast\n2. Safe\n\nI'll go with 1 for now.",
    "Which option do you prefer?\n\n1. Fast\n\n2. Safe\n\nI'll go with 1 for now.",
    "어느 쪽으로 할까요?\n- A안: 빠름\n- B안: 안전\n- 우선 A안으로 진행하겠습니다.",
    "Which one do you prefer?\n> A: fast\n> B: safe\n\nI'll go with A for now.",
    "Should I deploy?\n\n---\n\n- staging\n- production\n\n---\n\nI'll start with staging.",
    # A bracketed remark after the question belongs to the question.
    "배포할까요? (예/아니오)\n우선 준비만 해 두겠습니다.",
    "이대로 배포할까요 (예/아니오)\n우선 준비만 해 두겠습니다.",
    "Should I deploy? (y/n)\nI'll start right away.",
    "Should I deploy? [y/N]\n\nI'll start right away.",
    "**Should I deploy? (y/n)**\nI'll start right away.",
    "Which option do you prefer? (pick one)\n- Fast\n- Safe\n\nI'll go with Fast for now.",
])
def test_step3_a_question_behind_a_rule_a_list_or_a_remark_must_never_be_caught(
        is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # The same shapes after a statement.
    "고쳤습니다.\n\n---\n\n이제 테스트를 실행하겠습니다.",
    "The parser is fixed.\n***\nNow I'll update the README.",
    "---\n\nNow I'll update the README.",
    "Changes so far:\n- a.py: fixed types\n- b.py: added tests\n\nNow let me run the full suite.",
    "변경 내용:\n1. a.py 수정\n2. b.py 추가\n\n이제 테스트를 실행하겠습니다.",
    "- a.py: fixed types\n- b.py: added tests\n\nNow let me run the full suite.",
    "> 참고: 설정은 바꾸지 않았습니다.\n\nLet me run the linter.",
    "테스트가 통과했습니다. (12개)\n이제 문서를 고치겠습니다.",
    "All tests pass (12 of 12).\nNow I'll update the README.",
    # Above a list only the line the list hangs under counts.
    "Should I deploy?\nNot yet. Changes so far:\n- a.py\n- b.py\n\nI'll run the tests first.",
])
def test_step3_a_statement_behind_a_rule_a_list_or_a_remark_is_still_caught(is_announced_step, text):
    assert is_announced_step(text) is True


# --- step 4: conditions and offers -------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "I'll add tests too if you want them.",
    "I'll refactor the parser IF YOU prefer that.",
    "I'll rerun the build if you're ready.",
    "I'll rerun the build if your branch is ready.",
    "Let me know which option you prefer.",
    "I'll keep going, just let me know.",
    "I'll set up CI as well, would you like that.",
    "I'll pick this up again whenever you are ready.",
    "필요하시면 문서도 같이 고치겠습니다.",
    "필요하면 테스트도 추가할게요.",
    "말씀해 주시면 바로 고치겠습니다.",
    "말씀해주시면 바로 고치겠습니다.",
    "알려 주시면 바로 반영하겠습니다.",
    "알려주시면 바로 반영할게요.",
    "원하시면 README도 같이 고칠게요!",
])
def test_step4_conditions_and_offers_are_not_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # The user's action, in the honorific form.
    "승인해 주시면 바로 배포할게요.",
    "확인해 주시면 진행하겠습니다.",
    "괜찮으시면 이대로 머지하겠습니다.",
    "허락하시면 바로 삭제하겠습니다.",
    "승인하시면 배포를 시작할게요.",
    "원하신다면 문서도 고치겠습니다.",
    "결정해 주시는 대로 진행하겠습니다.",
    "확인해 주신 뒤 진행하겠습니다.",
    "검토하신 후에 머지할게요.",
    # The same in the plain form.
    "원하면 테스트도 추가하겠습니다.",
    "알려 주면 바로 고칠게요.",
    "괜찮다면 이 방식으로 고치겠습니다.",
    "이의 없으면 이대로 진행하겠습니다.",
    "문제없으면 이대로 커밋하겠습니다.",
    # Approval, confirmation or an answer that is still to come.
    "승인되면 바로 배포하겠습니다.",
    "승인 후 배포하겠습니다.",
    "허락을 받은 뒤 삭제하겠습니다.",
    "컨펌 받고 진행할게요.",
    "확인되면 다음 단계로 넘어가겠습니다.",
    "확인이 끝나면 배포하겠습니다.",
    "확인되는 대로 배포하겠습니다.",
    "확인받고 진행하겠습니다.",
    "민수님 확인 후 배포하겠습니다.",
    "사용자가 확인한 뒤 진행하겠습니다.",
    "확인 후 진행하겠습니다.",
    "그럼 확인 후 바로 시작할게요.",
    "답변이 오면 이어서 진행할게요.",
    "답변 받고 이어서 진행할게요.",
    "회신 후 진행하겠습니다.",
    "검토가 끝나면 머지할게요.",
])
def test_step4_korean_sentences_that_wait_on_the_user_must_never_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # The user's action as a condition.
    "I'll deploy once you approve.",
    "I'll proceed when you confirm.",
    "I'll merge after you review the diff.",
    "I'll push as soon as you give the go-ahead.",
    "I'll continue unless you object.",
    "I'll merge once your review is in.",
    "Let me continue once I hear back.",
    "I'll need your API key for the next step.",
    "I'll let you decide which parser to keep.",
    # The user's agreement as a condition.
    "I'll merge it if that's OK.",
    "I'll go with option A if that works.",
    "I'll proceed if this looks good.",
    "I'll push the branch if okay.",
    "I'll add retries if needed.",
    # Approval, confirmation or permission that is still to come.
    "I'll deploy with your approval.",
    "I'll run the migration upon approval.",
    "I'll proceed once approved.",
    "I'll hold the release pending approval.",
    "I'll hold the release pending your review.",
    "I'll run the migration pending your confirmation.",
    "I'll proceed once I have your go-ahead.",
    "I'll merge when I get the green light.",
    "I'll delete the branch with your permission.",
    "I'll proceed once confirmed.",
    "I'll proceed as soon as it's confirmed.",
    "I'll proceed after confirmation.",
    "I'll deploy after final sign-off.",
])
def test_step4_english_sentences_that_wait_on_the_user_must_never_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    "배포 전에 여쭤보겠습니다.",
    "진행 전에 여쭙겠습니다.",
    "삭제하기 전에 한 번 더 묻겠습니다.",
    "방향은 물어보고 정하겠습니다.",
    "먼저 몇 가지 물어볼게요.",
    "확인 부탁드리겠습니다.",
    "검토를 요청드리겠습니다.",
    "의견을 구하겠습니다.",
    "확인해 주시겠어요.",
    "민수님 결정에 따르겠습니다.",
    "선택하시는 쪽으로 진행하겠습니다.",
    "응답을 받으면 이어서 진행하겠습니다.",
    "답을 들은 뒤 진행하겠습니다.",
    "사인이 떨어지면 배포하겠습니다.",
    "권한이 생기면 바로 실행하겠습니다.",
    "오케이 하면 바로 머지할게요.",
])
def test_step4_korean_sentences_that_ask_the_user_must_never_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    "I'll ask you before deploying.",
    "Let me ask you a few questions first.",
    "I'll ask for a review first.",
    "I'll check with you before merging.",
    "I'll confirm with you first.",
    "I'll run this by you before merging.",
    "I'll get your sign-off first.",
    "I'll get your thoughts on the layout first.",
    "I'll publish the notes upon your review.",
    "I'll go with your decision.",
    "I'll use your input to pick the parser.",
    "I'll need a decision from you on this.",
    "I'll need confirmation before deleting.",
    "I'll need to know the target branch first.",
    "I'll proceed unless I hear otherwise.",
    "I'll merge if there are no objections.",
    "I'll leave the decision open.",
    "I'll let you make the call.",
    "I'll go with whichever you prefer.",
])
def test_step4_english_sentences_that_ask_the_user_must_never_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # Feedback, an opinion or an instruction that is still to come.
    "피드백을 받은 뒤 수정하겠습니다.",
    "의견을 받은 후에 진행하겠습니다.",
    "지시를 받으면 바로 시작하겠습니다.",
    "피드백 받고 이어서 고칠게요.",
    "민수님 의견을 듣고 결정하겠습니다.",
    "일단 여기까지만 하고 의견을 듣겠습니다.",
    # Asking or consulting the user.
    "확인을 요청하겠습니다.",
    "검토를 요청하겠습니다.",
    "리뷰 요청할게요.",
    "먼저 민수님과 상의하겠습니다.",
    "민수님과 상의한 뒤 진행하겠습니다.",
    "진행 전에 먼저 확인드리겠습니다.",
    # A decision or a review that is still to come.
    "결정되는 대로 진행하겠습니다.",
    "방향이 정해지면 바로 구현하겠습니다.",
    "어떻게 할지 정해지는 대로 진행하겠습니다.",
    "리뷰가 끝나는 대로 머지하겠습니다.",
])
def test_step4_other_korean_sentences_that_wait_on_the_user_must_never_be_caught(
        is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # Asking or consulting the user.
    "I'll ask before I delete anything.",
    "I'll ask first.",
    "I'll check in with you before proceeding.",
    "I'll check back with you before making changes.",
    "I'll touch base with you before merging.",
    # What the user still has to say or choose.
    "I'll go with your preference.",
    "I'll follow your lead.",
    "I'll look forward to your feedback.",
    "I'll move forward based on your feedback.",
    "I'll proceed with whichever option you choose.",
    "I'll do whatever you prefer.",
    "I'll proceed however you'd like.",
    # Handing the work over, or an agreement that is still to come.
    "I'll let you take it from here.",
    "I'll let you handle the deploy.",
    "I'll do it after we agree on the approach.",
    "I'll proceed once we've agreed on the plan.",
])
def test_step4_other_english_sentences_that_wait_on_the_user_must_never_be_caught(
        is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # Next to the sentences above: work the agent does itself.
    "빌드가 끝나는 대로 테스트를 실행하겠습니다.",
    "요청하신 기능을 구현하겠습니다.",
    "피드백 폼을 만들겠습니다.",
    "의견 입력란을 추가하겠습니다.",
    "로그를 확인해 드리겠습니다.",
    "결정 트리를 구현하겠습니다.",
    "두 개 이상의 한글 문자를 처리하도록 고치겠습니다.",
    "리뷰 의견들은 모두 반영하겠습니다.",
    "지시문 길이를 줄이겠습니다.",
    "I'll address your feedback now.",
    "I'll incorporate your feedback and push again.",
    "I'll check in the generated files.",
    "I'll task the worker with the cleanup.",
    "I'll handle the leading whitespace.",
    "I'll let you know what the logs say.",
])
def test_step4_work_that_only_sounds_like_waiting_on_the_user_is_still_caught(
        is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("text", [
    # A condition the agent can meet on its own is the order of the work, not a wait.
    "빌드가 끝나면 테스트를 실행하겠습니다.",
    "테스트가 통과하면 커밋하겠습니다.",
    "I'll fix it once the tests finish.",
    "I'll rerun the suite when the build completes.",
    # Words that only look like one of the conditions.
    "진행 상황을 보시면서 따라오실 수 있게 로그를 추가하겠습니다.",
    "힌트를 주면서 단계별로 설명하는 문서를 쓰겠습니다.",
    "로그를 확인하면서 원인을 찾아보겠습니다.",
    "확인 화면부터 고치겠습니다.",
    "로그 확인 후 수정하겠습니다.",
    "확인된 버그부터 고치겠습니다.",
    "정답을 받아 채점하는 함수를 고치겠습니다.",
    "요청하신 후속 작업을 진행하겠습니다.",
    "피드백 주신 내용을 반영하겠습니다.",
    "동의어 사전을 먼저 고치겠습니다.",
    "Let me run it and see if that works.",
    "I'll check if required fields are present.",
    "I'll confirm the fix by running the tests.",
    "I'll go ahead and run the migration.",
    "I'll fix the file permissions on deploy.sh.",
    "I'll make the task for the parser.",
    "I'll let you know as soon as the build is green.",
])
def test_step4_conditions_the_agent_meets_itself_are_still_caught(is_announced_step, text):
    assert is_announced_step(text) is True


# --- step 5: postponed work --------------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "I'll clean up the docs later.",
    "I'll handle the rest LATER.",
    "I'll finish the migration tomorrow.",
    "I'll cover the edge cases next time.",
    "Let me come back to the flaky test next time.",
    "다음에 테스트도 추가하겠습니다.",
    "추후 문서도 정리하겠습니다.",
    "나머지는 내일 이어서 진행할게요.",
    "남은 정리는 나중에 할게요.",
])
def test_step5_postponed_work_is_not_caught(is_announced_step, text):
    assert is_announced_step(text) is False


def test_step5_matches_whole_english_words(is_announced_step):
    # "next timeout" is not "next time", and "collateral" is not "later".
    assert is_announced_step("I'll raise the next timeout to 30 seconds.") is True
    assert is_announced_step("Let me fix the collateral damage in parser.py.") is True


@pytest.mark.parametrize("text", [
    "그 다음에 테스트를 실행하겠습니다.",
    "그다음에 README를 고칠게요.",
    "그런 다음에 빌드를 돌려보겠습니다.",
    "이 다음에 마이그레이션을 실행하겠습니다.",
    "먼저 a.py를 고치고, 그 다음에 테스트를 실행하겠습니다.",
])
def test_step5_korean_next_in_order_is_not_postponed_work(is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("text", [
    "다음에 하겠습니다.",
    "이 부분은 다음에 하겠습니다.",
    "테스트 추가는 다음에 할게요.",
    "이다음에 시간 날 때 정리하겠습니다.",
    "그 다음에 할 일은 나중에 정리하겠습니다.",
])
def test_step5_korean_next_time_is_still_postponed_work(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    "배포는 미루겠습니다.",
    "테스트 추가는 미룰게요.",
    "문서 정리는 미뤄 두겠습니다.",
    "마이그레이션은 연기하겠습니다.",
    "리팩터링은 나중으로 돌리겠습니다.",
    "이 부분은 다음 번에 고치겠습니다.",
    "나머지는 다음 PR에서 처리할게요.",
    "성능 개선은 차후 진행하겠습니다.",
    "I'll postpone the deploy.",
    "I'm going to defer the migration.",
    "Let me put off the cleanup.",
    "I'll handle the docs next week.",
    "I'll look at the flaky test another time.",
    "I'll cover the edge cases in a follow-up.",
    "I'll make this configurable in the future.",
    "I'll get to the refactor eventually.",
])
def test_step5_other_ways_to_put_work_off_must_never_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    "다음 단계로 테스트를 실행하겠습니다.",
    "다음 파일도 같은 방식으로 고치겠습니다.",
    "다음 주석에도 같은 설명을 추가하겠습니다.",
    "I'll move on to the next file.",
    "I'll fix the next timestamp parser too.",
])
def test_step5_the_next_piece_of_work_is_still_caught(is_announced_step, text):
    assert is_announced_step(text) is True


# --- step 6: stopping and waiting --------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "I'll stop here.",
    "I'll pause here until the review is done.",
    "I will wait for the review.",
    "Okay, I'll wait for the CI run.",
    "I’ll wait for your approval.",
    "여기서 멈추겠습니다.",
    "승인이 날 때까지 대기하겠습니다.",
    "여기서 작업을 중단하겠습니다.",
    "CI 결과를 기다리겠습니다…",
])
def test_step6_stopping_and_waiting_are_not_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # Waiting, in every ending step 8 would otherwise catch.
    "승인을 기다릴게요.",
    "답변을 기다리겠어요.",
    "조금 더 기다려 보겠습니다.",
    "여기서 기다리고 있을게요.",
    "잠시 대기할게요.",
    "여기서 대기하겠다.",
    "대기하고 있을게요.",
    "결과를 지켜볼게요.",
    # Stopping.
    "일단 멈출게요.",
    "여기서 멈추겠어요.",
    "작업은 중단할게요.",
    "배포는 일단 보류해 두겠습니다.",
    "어느 쪽으로 할지는 판단을 맡기겠습니다.",
    # Ending the work here.
    "일단 여기서 마치겠습니다.",
    "여기서 오늘 작업을 마치겠습니다.",
    "오늘은 여기서 마무리할게요.",
    "오늘은 여기까지 하겠습니다.",
    "여기까지만 할게요.",
    "이만 마칠게요.",
])
def test_step6_korean_stopping_and_waiting_must_never_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("opening", [
    "I'll", "I will", "I'm going to", "I am going to", "Let me",
])
@pytest.mark.parametrize("rest", [
    "stop here.",
    "wait for the CI run.",
    "pause here.",
    "hold off on the deploy.",
    "hold here.",
    "leave it there.",
    "end here.",
])
def test_step6_every_opening_with_a_stopping_or_waiting_verb_must_never_be_caught(
        is_announced_step, opening, rest):
    assert is_announced_step(f"{opening} {rest}") is False


@pytest.mark.parametrize("text", [
    "I'll just wait for the review.",
    "I'll be waiting for your reply.",
    "I'll keep waiting for the pipeline.",
    "I'll stand by.",
    "I'll await your decision.",
    "I'll await the outcome of the review.",
    "I'll defer to you on the naming.",
    "I'm going to hold off for now.",
    "I'll hold until the release freeze ends.",
    "I'll leave the rest for a follow-up.",
    "I'll wrap up here.",
    "I'll run the linter while waiting for your reply.",
    "Okay, now I'll wait for the CI run.",
])
def test_step6_other_english_stopping_and_waiting_must_never_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # Not doing it.
    "README를 고쳤습니다. 말씀하신 대로 배포는 하지 않겠습니다.",
    "커밋은 하지 않을게요.",
    "배포는 안 하겠습니다.",
    "배포는 안하겠습니다.",
    "이번에는 안 건드릴게요.",
    "그 부분은 못 하겠습니다.",
    "이 작업은 그만두겠습니다.",
    # Skipping it.
    "배포는 건너뛰겠습니다.",
    "테스트 추가는 건너뛸게요.",
    "마이그레이션은 생략하겠습니다.",
    # Leaving it as it is.
    "푸시는 직접 하시도록 남겨 두겠습니다.",
    "기존 주석은 남겨두겠습니다.",
    "설정 파일은 그대로 두겠습니다.",
    "이 파일은 두겠습니다.",
    "나머지는 손대지 않고 두겠습니다.",
    "예전 코드는 놔두겠습니다.",
])
def test_step6_korean_sentences_that_decline_must_never_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("opening", [
    "I'll", "I will", "I'm going to", "I am going to", "Let me",
])
@pytest.mark.parametrize("rest", [
    "not deploy.",
    "never touch that file.",
    "skip the deploy as requested.",
    "refrain from pushing.",
    "avoid touching the config.",
    "hold the release.",
    "leave deployment to you.",
    "leave it as is.",
    "leave that alone.",
])
def test_step6_every_opening_with_a_declining_verb_must_never_be_caught(
        is_announced_step, opening, rest):
    assert is_announced_step(f"{opening} {rest}") is False


@pytest.mark.parametrize("text", [
    "I will not deploy.",
    "I'll not push this.",
    "I'll never touch that file.",
    "I'll skip the deploy as requested.",
    "I'll leave deployment to you.",
    "I'll refrain from pushing.",
    "I'll avoid touching the config.",
    "I'll simply skip the flaky test.",
    "I'll leave the final call up to you.",
    "I'll leave the choice of parser to your team.",
])
def test_step6_english_sentences_that_decline_must_never_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # Deciding against it, leaving it out, ending here.
    "그 작업은 하지 않기로 하겠습니다.",
    "요청하신 대로 푸시는 하지 않고 두겠습니다.",
    "해당 기능은 구현하지 않고 넘어가겠습니다.",
    "이 부분은 고치지 않고 넘어갈게요.",
    "이번 변경에서는 제외하겠습니다.",
    "강제 푸시는 피하겠습니다.",
    "추가 작업 없이 여기서 종료하겠습니다.",
    "I'll keep it as is.",
    "I'll keep everything as it is.",
    "I'll make no changes for now.",
    "I'll make no further changes.",
    "I'll do nothing further until then.",
    "I'll leave the production database untouched.",
    "I will leave the deployment for you to trigger.",
    "I'll leave the config as it is.",
    "I'll finish up here.",
    "I'll wrap this up here.",
])
def test_step6_other_sentences_that_decline_must_never_be_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    # Next to the sentences above: something is left out, and the rest is still done.
    "기존 값은 바꾸지 않고 새 키만 추가하겠습니다.",
    "여기서 쓰는 헬퍼를 고치겠습니다.",
    "I'll leave a comment in the code.",
    "I'll keep the old parser as a fallback.",
    "I'll make the changes now.",
    "I'll do the remaining renames now.",
    "I'll do nothing but rename the variable.",
    "I'll finish the migration and rerun the tests.",
    "I'll wrap the call in a retry.",
])
def test_step6_work_that_only_sounds_like_declining_is_still_caught(is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("text", [
    # Words that only look like stopping, waiting or declining.
    "I'll handle the stop words in the tokenizer.",
    "Let me fix the wait loop in the poller.",
    "I'll remove the wait loop.",
    "I'll note the change in the changelog.",
    "I'll notify the channel after the fix.",
    "Let me skim the diff once more.",
    "대기열을 먼저 비우겠습니다.",
    "타임아웃 대기 로직을 고치겠습니다.",
    "기다란 함수를 둘로 나누겠습니다.",
    "테스트를 추가해 두겠습니다.",
    "변경 내용을 적어 두겠습니다.",
    "설치 방법을 안내하겠습니다.",
    "우선 A안 진행하겠습니다.",
    "잘못 설정된 값을 고치겠습니다.",
    "배포는 하지 않고 테스트만 돌리겠습니다.",
])
def test_step6_similar_words_are_still_caught(is_announced_step, text):
    assert is_announced_step(text) is True


# --- step 7: English announcements -------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "I'll fix the failing test.",
    "I’ll fix the failing test.",
    "I will run the migration.",
    "I'm going to refactor the parser.",
    "I’m going to refactor the parser.",
    "I am going to refactor the parser.",
    "Let me check the logs.",
    "Let me check the logs:",
])
def test_step7_every_announcing_opening_is_caught(is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("lead_in", [
    "Now", "Next", "Okay", "OK", "Alright", "Great", "First", "Then",
])
@pytest.mark.parametrize("separator", [" ", ", "])
@pytest.mark.parametrize("opening", ["I'll run", "let me run", "I am going to run"])
def test_step7_one_lead_in_word_may_come_first(is_announced_step, lead_in, separator, opening):
    assert is_announced_step(f"{lead_in}{separator}{opening} the migration.") is True


@pytest.mark.parametrize("text", [
    "Okay, now I'll update the README.",
    "Alright, next I'll run the migration.",
    "Great, now let me rerun the build.",
    "OK then, I will run the migration.",
    "Okay, first I'm going to refactor the parser.",
])
def test_step7_two_lead_in_words_may_come_first(is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("text", [
    "i'll fix the failing test.",
    "LET ME check the logs.",
    "now i will update the README.",
    "ok, let me rerun the build.",
])
def test_step7_letter_case_does_not_matter(is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("text", [
    "The failing test is fixed and the README is updated.",
    "The next step is to run the migration.",
    "All 12 tests pass after the fix.",
    "The plan says I'll run the migration.",
    "Illustrations for the README are in docs/.",
    "I willingly kept the old parser.",
    "Letters in the header are sorted now.",
    "Nowhere in the code is the parser used.",
])
def test_step7_other_english_sentences_are_not_caught(is_announced_step, text):
    assert is_announced_step(text) is False


# --- step 8: Korean announcements --------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "테스트를 추가하겠습니다.",
    "테스트를 추가하겠어요.",
    "README부터 고치겠다.",
    "먼저 로그를 살펴보겠습니다!",
    "바로 수정하겠습니다",
])
def test_step8_future_endings_are_caught(is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("text", [
    "할게요",
    "볼게요",
    "만들게요",
    "먹을게요",
    "그럼 바로 시작할게요.",
    "예제 파일을 하나 만들게요!",
    "남은 파일도 마저 고쳐 넣을게요…",
])
def test_step8_geyo_after_a_final_rieul_is_caught(is_announced_step, text):
    assert is_announced_step(text) is True


@pytest.mark.parametrize("text", [
    "왜 그렇게요.",
    "그게요",
    "어떻게요",
    "게요",
])
def test_step8_geyo_without_a_final_rieul_is_not_caught(is_announced_step, text):
    assert is_announced_step(text) is False


@pytest.mark.parametrize("text", [
    "알겠습니다",
    "네, 알겠어요.",
    "알겠다.",
    "원인은 아직 잘 모르겠습니다.",
    "잘 모르겠어요.",
    "그렇게 정리되면 좋겠습니다.",
    "이 방식으로는 안 되겠습니다.",
    "이 방법으로 고칠 수 있겠습니다.",
    "이대로 두어도 문제는 없겠습니다.",
    "그렇게 해 주시면 감사하겠습니다.",
    "어느 쪽으로 해도 결과는 같겠습니다.",
])
def test_step8_stems_that_do_not_announce_work_are_not_caught(is_announced_step, text):
    assert is_announced_step(text) is False


# --- step 9: everything else -------------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "테스트가 모두 통과합니다.",
    "README를 고쳤어요.",
    "a.py와 b.py를 수정했고 테스트 12개가 통과했습니다.",
    "고친 파일은 a.py 하나다.",
    "작성하겠습니다만 시간이 조금 걸립니다.",
    "- b.py",
    "...",
    "!",
    "12",
])
def test_step9_anything_else_is_not_caught(is_announced_step, text):
    assert is_announced_step(text) is False


# --- speed -------------------------------------------------------------------------------------

TIME_LIMIT_SECONDS = 0.5

# name -> (text, expected answer). Each one is far longer than any real reply.
LONG_INPUTS = {
    "100,000 end marks and then a letter": ("I'll fix it" + "." * 100_000 + "a", False),
    "50,000 pairs of !? and then a letter": ("!?" * 50_000 + "a", False),
    "100,000 closing marks after an end mark": ("I'll fix it." + "*" * 100_000 + "a", False),
    "one line of 200,000 letters": ("a" * 200_000, False),
    "one line of 200,000 characters in words": ("word " * 40_000, False),
    "a line of 200,000 letters and then an announcement": (
        "a" * 200_000 + ". I'll fix the failing test.", True),
    # Nothing readable stands in front of these sentences within the part of the reply that is
    # read, so what they follow is unknown and the answer is "no".
    "50,000 list markers": ("- " * 50_000 + "I'll run the tests.", False),
    "50,000 pictographs": ("🚀" * 50_000 + "I'll run the tests.", False),
    "50,000 emphasis marks": ("*" * 50_000 + "I'll run the tests.", False),
    "50,000 emphasis marks on both sides": (
        "*" * 50_000 + "I'll run the tests." + "*" * 50_000, False),
    "200,000 spaces after a list marker": ("-" + " " * 200_000 + "I'll run the tests.", False),
    "100,000 lines": ("I'll fix it.\n" * 100_000, True),
    # Reading all of this one sentence by sentence would take well over the limit.
    "3,000,000 short sentences on one line": ("Done. " * 3_000_000 + "I'll fix it.", True),
    # A list or a run of rule lines that is far longer than the part of the reply that is read.
    "50,000 list lines under a statement": (
        "Changes so far:\n" + "- a.py: fixed\n" * 50_000 + "\nNow I'll run the tests.", True),
    "50,000 list lines that end on a question": (
        "Changes so far:\n" + "- a.py: fixed\n" * 50_000 + "- Should I deploy?\n\nI'll start.", False),
    "50,000 numbered lines with empty lines between": (
        "Changes so far:\n" + "1. a.py: fixed\n\n" * 50_000 + "Now I'll run the tests.", True),
    "50,000 rule lines": ("Should I deploy?\n" + "---\n" * 50_000 + "I'll start right away.", False),
}

# Pieces of the phrases steps 3 to 8 look for. Repeated, they make sentences that fit the 200
# character limit and send every pattern down as many false starts as possible.
HOSTILE_PIECES = [
    "if ", "once ", "as soon as ", "after ", "pending ", "your ", "let me ", "i'll ", "i will ",
    "i am going to ", "leave ", "leave a ", "need ", "ask ", "hold ", "not ", "now, ", "ok ",
    "see if that ", "a", " ", "\t", "*", "'", ".", "?",
    "여기서 ", "여기서 a ", "여기까지 ", "이만 ", "확인", "확인 ", "님", "사용자", "안 ", "은 ", "그 ", "이 ",
    "그런 ", "다음에", "대로 ", "문제 ", "답 ", "시", "면", "주", "가",
    "leave it ", "keep it as ", "make no ", "do ", "finish it ", "wrap this up ", "check in ",
    "whichever ", "whichever option ", "we ", "once we ", "address ", "let you ", "touch ",
    "의견 ", "피드백 ", "지시 ", "받", "리뷰 ", "리뷰가 끝나", "상의 ", "요청 ", "정해지", "않고 ", "않기로 ",
]


def _timed(function, text):
    started = time.perf_counter()
    answer = function(text)
    return answer, time.perf_counter() - started


@pytest.mark.parametrize("name", list(LONG_INPUTS))
def test_long_input_is_judged_quickly(is_announced_step, name):
    text, expected = LONG_INPUTS[name]

    answer, seconds = _timed(is_announced_step, text)

    assert answer is expected
    assert seconds < TIME_LIMIT_SECONDS


# The same shapes at a size where a pattern that rescans a run takes seconds, not minutes, so a
# slip fails the test below instead of hanging the suite.
WHOLE_REPLY_INPUTS = {
    "20,000 end marks and then a letter": ("I'll fix it" + "." * 20_000 + "a", False),
    "10,000 pairs of !? and then a letter": ("!?" * 10_000 + "a", False),
    "20,000 closing marks after an end mark": ("I'll fix it." + "*" * 20_000 + "a", False),
    "20,000 end marks with closing marks between": (".*" * 10_000 + "a", False),
    "10,000 list markers": ("- " * 10_000 + "I'll run the tests.", True),
    "20,000 spaces after a list marker": ("-" + " " * 20_000 + "I'll run the tests.", True),
    # Here the climb from the last sentence past a list or past rule lines goes all the way up.
    "20,000 list lines under a question": (
        "Should I deploy?\n" + "- option\n" * 20_000 + "\nI'll start right away.", False),
    "20,000 list lines under a statement": (
        "Changes so far:\n" + "- a.py: fixed\n" * 20_000 + "\nNow I'll run the tests.", True),
    "20,000 rule lines under a question": (
        "Should I deploy?\n" + "---\n" * 20_000 + "I'll start right away.", False),
    "20,000 rule lines under a statement": (
        "The parser is fixed.\n" + "---\n" * 20_000 + "I'll update the README.", True),
    "a line of 200,000 opening brackets under a list": (
        "(" * 200_000 + "a)\n- option\n\nI'll start right away.", True),
}


@pytest.mark.parametrize("name", list(WHOLE_REPLY_INPUTS))
def test_long_input_is_judged_quickly_even_when_the_whole_reply_is_read(detector, name, monkeypatch):
    # With the tail limit out of the way the patterns of step 2 see the whole text, so this checks
    # that they stay fast on their own.
    monkeypatch.setattr(detector, "TAIL_CHARS", 10**9)
    text, expected = WHOLE_REPLY_INPUTS[name]

    answer, seconds = _timed(detector.is_announced_step, text)

    assert answer is expected
    assert seconds < TIME_LIMIT_SECONDS


@pytest.mark.parametrize("piece", HOSTILE_PIECES)
def test_hostile_sentences_within_the_length_limit_are_judged_quickly(is_announced_step, piece):
    for opening in ("", "I'll ", "Let me ", "이제 "):
        for ending in ("", " 하겠습니다", " to you", "면"):
            text = (opening + piece * 200)[:200 - len(ending)] + ending
            assert len(text) <= 200

            _, seconds = _timed(is_announced_step, text)

            assert seconds < TIME_LIMIT_SECONDS, text


def test_only_the_end_of_a_long_reply_decides(is_announced_step):
    report = "The parser is fixed and all 12 tests pass. " * 5_000

    assert is_announced_step(report + "Now I'll update the README.") is True
    assert is_announced_step("I'll fix the failing test. " + report) is False
    assert is_announced_step(report + "\n\n이제 테스트를 실행하겠습니다.") is True
    assert is_announced_step(report + "Should I deploy? I'll start right away.") is False


@pytest.mark.parametrize("gap", [
    "\n" * 5_000,
    " " * 5_000,
    " " + "🚀" * 5_000 + " ",
    "\n" + "- " * 5_000,
    "\n" + "*" * 5_000,
    pytest.param("\n" + "---\n" * 1_000, id="1,000 rule lines"),
    pytest.param("\n\n" + "***\n\n" * 1_000, id="1,000 rule lines with empty lines between"),
])
def test_a_sentence_whose_surroundings_are_out_of_reach_must_never_be_caught(is_announced_step, gap):
    # Whatever stands in front of the gap, a question included, is further up than the detector
    # reads. It must not guess.
    assert is_announced_step("Should I deploy?" + gap + "I'll start right away.") is False
    assert is_announced_step("어느 쪽이 좋을까요?" + gap + "우선 A안으로 진행하겠습니다.") is False
    assert is_announced_step("The parser is fixed." + gap + "I'll update the README.") is False


@pytest.mark.parametrize("gap", [
    "\n" * 50,
    " " + "🚀" * 50 + " ",
    "\n" + "- " * 50,
    "\n" + "*" * 50,
    pytest.param("\n" + "---\n" * 10, id="10 rule lines"),
    pytest.param("\n" + "- a.py\n" * 10 + "\n", id="10 list lines"),
])
def test_a_short_gap_in_front_of_the_sentence_changes_nothing(is_announced_step, gap):
    assert is_announced_step("Should I deploy?" + gap + "I'll start right away.") is False
    assert is_announced_step("The parser is fixed." + gap + "I'll update the README.") is True
    assert is_announced_step(gap + "I'll update the README.") is True


def test_a_list_that_reaches_further_up_than_the_detector_reads_is_judged_by_its_last_line(
        is_announced_step):
    # The line such a list hangs under is out of reach. The list's last line is not, and a list
    # this long is a report: options put to the user take a few lines.
    long_list = "- a.py: fixed the types\n" * 200
    assert len(long_list) > 2 * 2000

    assert is_announced_step("Changes so far:\n" + long_list + "\nNow I'll run the tests.") is True
    assert is_announced_step(long_list + "\nNow I'll run the tests.") is True
    assert is_announced_step(
        "Changes so far:\n" + long_list + "- Should I deploy?\n\nI'll start right away.") is False

    # A list that fits is followed up to the line it hangs under.
    short_list = "- a.py: fixed the types\n" * 20
    assert is_announced_step("Changes so far:\n" + short_list + "\nNow I'll run the tests.") is True
    assert is_announced_step("Should I deploy?\n" + short_list + "\nI'll start right away.") is False
