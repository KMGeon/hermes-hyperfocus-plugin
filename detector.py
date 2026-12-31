"""Rules that tell whether a final reply ends by announcing its next step.

``is_announced_step`` looks only at the last sentence of a reply. It answers ``True`` when that
sentence says what the agent is about to do ("I'll fix the failing test.", "이제 테스트를
실행하겠습니다.") instead of reporting something done. No model is called: the answer comes from the
fixed English and Korean patterns below, applied in this order.

1. Empty text, or text that ends with a code fence: no.
2. Take the last sentence, without the list marker, emphasis marks, quotes, brackets, pictographs
   or colon around it. If it is longer than 200 characters: no.
3. A question, or a sentence that directly follows a question: no. Empty lines and rule lines
   ("---") between the two are passed over, a bracketed remark that closes the question ("(y/n)")
   belongs to it, and a sentence under a list follows the line the list hangs under as well.
4. A condition or an offer, above all one that hangs on the user or on an approval, and a sentence
   that says the agent will ask or consult the user or go by what the user says: no.
5. Work put off to another time: no.
6. A statement that the agent stops, waits, will not do something or leaves it as it is: no.
7. An English sentence that opens with "I'll", "I will", "I'm going to", "I am going to" or
   "Let me": yes. Up to two lead-in words may come first ("Now I'll", "Okay, now I'll").
8. A Korean sentence that ends with 겠습니다, 겠어요 or 겠다, or with 게요 after a syllable whose
   final consonant is ㄹ (할게요, 볼게요): yes. A 겠 ending on a stem that states a condition
   instead of an action (알겠습니다, 모르겠습니다) is a no.
9. Anything else: no.

A "yes" makes the plugin tell the model to carry the step out now. A sentence that waits for the
user's approval, confirmation or answer, or that says what the agent will leave undone, must
therefore never be a "yes". So steps 3 to 6 are broad, and a doubtful sentence is a "no".

The function is called from a hook that has to answer at once. Only the end of the reply is read
(``TAIL_CHARS``), the way up from the last sentence past rule lines and list items stays inside that
part, the patterns of steps 3 to 8 run on at most ``MAX_SENTENCE_CHARS`` characters, and no pattern
rescans a long run of the same characters.

This module uses the standard library only and does not depend on Hermes.
"""

from __future__ import annotations

import re

# Step 2: a last sentence longer than this is not judged.
MAX_SENTENCE_CHARS = 200

# Only this much of the end of a reply is read. A sentence that can be judged, the end of the
# sentence in front of it and the markup around both fit in it many times over. When they do not,
# for instance after thousands of empty lines, the answer is "no". A list above the last sentence
# may reach further up than this: it is then judged by its last line alone.
TAIL_CHARS = 2000


def _any(*alternatives: str) -> str:
    return "(?:" + "|".join(alternatives) + ")"


# --- step 1 ------------------------------------------------------------------------------------

_CODE_FENCE = "```"

# --- step 2 ------------------------------------------------------------------------------------

# What may open the last line of a reply in front of the sentence: bullets, quote marks, numbering
# and task boxes, each followed by whitespace.
_LIST_MARKERS = re.compile(r"(?:\s*(?:[-*+•·▪◦>]|\d{1,3}[.)]|\[[ xX]?\])\s+)*")

# A sentence ends at a run of end marks that is followed by whitespace or by the end of the line, so
# the dot in "README.md" or "1.0.8" does not end one. Closing quotes, brackets and emphasis marks may
# sit between the end mark and that whitespace. The ideographic full stop is written without a space
# after it, so it always ends a sentence.
#
# The lookbehind lets a run of end marks be tried once, from its first mark. Without it a long run
# that is not followed by whitespace is tried again from every mark in it, which takes time that
# grows with the square of the run's length.
_CLOSERS = r"[\"'”’)\]}*_`~」』》）]*"
_SENTENCE_BREAK = re.compile(r"(?<![.!?…])[.!?…]+" + _CLOSERS + r"(?=\s|$)|。+" + _CLOSERS)

# The typographic apostrophe is read as the plain one, so "I’ll" and "I'll" are the same word.
_CURLY_APOSTROPHE = "’"

# --- step 3 ------------------------------------------------------------------------------------

_QUESTION_MARKS = ("?", "？")
_KOREAN_QUESTION_ENDINGS = ("까요", "나요", "가요", "습니까", "을까")
_KOREAN_QUESTION_AFTER_RIEUL = "까"

# A bracketed remark may close a question: "Deploy now? (y/n)", "배포할까요? (예/아니오)".
_BRACKETS = {")": "(", "]": "[", "）": "（"}

# Above the last line a line ends at either of these.
_LINE_BREAK = re.compile(r"[\r\n]")

# --- steps 4 to 7: English ---------------------------------------------------------------------
# Steps 4 to 6 look for their phrases anywhere in the last sentence, English in any letter case and
# starting at a word boundary.

_ENGLISH_OPENING = _any(r"i'll", r"i\s+will", r"i'm\s+going\s+to", r"i\s+am\s+going\s+to", r"let\s+me")

# "see if that works" asks whether something works. It is not a condition put to the user.
_NOT_AFTER_A_CHECKING_VERB = r"(?<!see\s)(?<!check\s)(?<!test\s)(?<!verify\s)(?<!confirm\s)"

# "address your feedback" acts on feedback that was already given. It does not wait for any.
_NOT_AFTER_AN_ACTING_VERB = r"(?<!address\s)(?<!apply\s)(?<!incorporate\s)"

_ENGLISH_CONDITIONS = (
    # What the user does or decides, as a condition: "if you want", "once you approve", "when your
    # review is in", "unless you object", "whichever you prefer", "whichever option you choose",
    # "however you'd like".
    r"(?:if|once|when|whenever|after|until|unless|as\s+soon\s+as)\s+you(?:r|'re|'ve|'d|'ll)?\b",
    r"(?:whichever|whatever|however)\s+you\b",
    r"whichever\s+(?:option|one|approach|way|route|path|plan)\s+you\b",
    r"let\s+me\s+know\b",
    r"would\s+you\s+like\b",
    r"hear\s+(?:back|from\s+you)\b",
    r"unless\s+i\s+hear\b",
    r"no\s+objections?\b",
    # Asking the user: "I'll ask you first", "I'll ask before I delete", "I'll check with you",
    # "I'll check in with you", "I'll touch base with you", "I'll run this by you".
    r"ask\s+(?:you|for|first|before)\b",
    r"(?:check|check\s+in|check\s+back|confirm)\s+with\s+you\b",
    r"touch\s+base\b",
    r"run\s+(?:this|that|it|these|them)\s+by\s+you\b",
    # Something only the user can give, decide or do: "I'll need your API key", "I'll need a
    # decision", "I'll get your sign-off", "I'll let you decide", "I'll let you take it from here",
    # "I'll leave the decision open", "I'll go with your preference", "I'll follow your lead".
    r"need\s+your?\b",
    r"need\s+(?:a\s+decision|confirmation|to\s+know)\b",
    r"get\s+your\b",
    r"let\s+you\s+(?:decide|make|choose|pick|confirm|review|take|handle)\b",
    r"leave\s+the\s+decision\b",
    r"your\s+(?:answer|decision|input|choice|pick|signal|call|preference|lead)\b",
    _NOT_AFTER_AN_ACTING_VERB + r"your\s+feedback\b",
    # An agreement that is still to come: "after we agree on the approach", "once we've agreed".
    r"(?:once|when|after|until|if)\s+(?:we|we've|we\s+have)\s+agreed?\b",
    # The user's agreement as a condition: "if that's ok", "if that works", "if this looks good".
    _NOT_AFTER_A_CHECKING_VERB + r"if\s+(?:that|this|it)(?:'s|\s+is)?\s+"
    r"(?:ok|okay|fine|alright|all\s+right|acceptable|good|works|sounds|looks|seems)\b",
    r"if\s+(?:ok|okay)\b",
    # An offer that closes a clause: "if needed.", "if necessary,".
    r"if\s+(?:needed|necessary|desired|preferred|required|wanted)(?=\s*(?:[.,;:!)]|$))",
    # Approval, confirmation or permission that is still to come, in any wording.
    r"approv\w*",
    r"(?:once|when|after|until|if)\s+(?:confirmed|cleared|authori[sz]ed|signed\s+off|agreed)\b",
    (r"(?:once|when|after|until|as\s+soon\s+as)\s+(?:it|that|this|everything)"
    r"(?:'s|\s+is|\s+gets|\s+has\s+been)\s+(?:confirmed|cleared|reviewed|signed\s+off|agreed)\b"),
    (r"(?:after|upon|pending|awaiting|subject\s+to)\s+(?:\w+\s+)?"
    r"(?:confirmation|permission|consent|sign-?off)\b"),
    r"(?:pending|awaiting|await|upon)\s+your\b",
    r"your\s+(?:confirmation|permission|consent|sign-?off|say-so|blessing|ok|okay)\b",
    r"(?:your|the|a)\s+(?:go-ahead|go\s+ahead|green\s+light)\b",
)

_ENGLISH_POSTPONED = (
    r"later\b",
    r"tomorrow\b",
    r"next\s+(?:time|week|month|sprint|release)\b",
    r"(?:another|some\s+other)\s+time\b",
    r"in\s+a\s+follow-?up\b",
    r"in\s+the\s+future\b",
    r"eventually\b",
)

_ENGLISH_HOLDING = (
    # An announcing opening followed by a verb of stopping, waiting or declining: "I'll wait",
    # "I will stop here", "I'm going to hold off", "Let me pause here", "I'll leave it there",
    # "I will not deploy", "I'll skip the deploy", "I'll leave deployment to you", "I'll leave the
    # database untouched", "I'll wrap this up here", "I'll keep it as is", "I'll make no changes",
    # "I'll do nothing further".
    _ENGLISH_OPENING + r"\s+(?:(?:just|now|simply|then|also|still|go\s+ahead\s+and)\s+)?" + _any(
        r"stop",
        r"wait",
        r"pause",
        r"await",
        r"hold",
        r"stand\s+by",
        r"defer",
        r"postpone",
        r"put\s+off",
        r"leave\s+(?:it|this|that|things|the\s+rest)",
        r"leave\s+(?:\S+\s+){0,4}?(?:up\s+)?to\s+your?",
        r"leave\s[^.!?;\n]{0,40}?\b(?:untouched|as\s+is|as\s+it\s+is|as\s+they\s+are|for\s+you\s+to)",
        r"(?:end|finish|wrap\s+up|conclude)\s+here",
        r"(?:finish|wrap)\s+(?:up|(?:it|this|that|things)\s+up)\s+here",
        r"keep\s+(?:it|this|that|things|everything)\s+as\s+(?:is|it\s+is|they\s+are)",
        r"make\s+no\s+(?:changes?|(?:further|more|other|additional)\s+changes?)",
        r"do\s+nothing(?!\s+(?:but|except))",
        r"(?:be|keep|remain)\s+(?:waiting|standing\s+by|on\s+hold)",
        r"not",
        r"never",
        r"skip",
        r"refrain",
        r"avoid",
    ) + r"\b",
    r"wait(?:ing)?\s+(?:for|on)\s+your?\b",
)

# Step 7 is matched at the start of the last sentence. Up to two lead-in words may open it.
_ENGLISH_LEAD_IN = _any("now", "next", "okay", "ok", "alright", "great", "first", "then")
_ENGLISH_ANNOUNCEMENT = re.compile(
    r"(?:" + _ENGLISH_LEAD_IN + r"[,\s]+){0,2}" + _ENGLISH_OPENING + r"\b",
    re.IGNORECASE,
)

# --- steps 4 to 6 and 8: Korean ----------------------------------------------------------------

# What comes back from the user's side of the work.
_KOREAN_REPLY_WORDS = r"(?:확인|답변|답장|회신|피드백|의견|결정|검토|리뷰)"

_KOREAN_CONDITIONS = (
    # A condition in the honorific form has the user as its subject: 주시면, 원하시면, 괜찮으시면,
    # 승인하시면. (시면서 is "while", not "if".)
    r"(?:시|신다|시다|셨으|셨다)면(?!서)",
    # The same as a point in time: 주시는 대로, 확인해 주신 뒤, 검토하신 후. (후속 is "follow-up".)
    r"시는\s*대로",
    r"[주하]신\s*(?:뒤|후|다음|이후)(?:에는?|엔)?(?![가-힣])",
    # 겠 on an honorific stem speaks of what the user will do: 확인해 주시겠어요, 선택하시겠습니까.
    r"시겠",
    # What the user is still to choose: 선택하시는 쪽으로, 결정에 따르겠습니다.
    r"(?:선택|결정|지정)하시는|고르시는|정하시는|택하시는",
    r"(?:결정|판단|선택|의견)(?:에|을|를|대로)?\s*(?:따르겠|따를게요)",
    # The plain forms of the common conditions.
    r"(?:주|준다|원하|원한다|필요하|필요하다|괜찮으|괜찮다)면(?!서)",
    # No objection as a condition: 문제없으면, 이의 없으면.
    r"(?:문제|이의|이견|반대|다른\s*의견|별말씀?)(?:가|이|은|는|만|도)?\s*없(?:으|다)면",
    # Asking the user: 여쭤보겠습니다, 묻겠습니다, 물어볼게요, 확인 부탁드리겠습니다, 확인을
    # 요청하겠습니다, 먼저 확인드리겠습니다, 의견을 구하겠습니다. (확인해 드리겠습니다 is the agent's
    # own check.)
    r"여쭤|여쭙|묻겠|물을게요|물어[보볼봐]",
    r"(?:부탁|요청)\s*(?:드리겠|드릴게요|하겠|할게요)",
    r"확인\s*(?:드리겠|드릴게요)",
    r"(?:확인|허락|의견|양해|조언|피드백|답변|결정|도움)(?:을|를)?\s*(?:구하겠|구할게요)",
    # Talking it over first: 상의하겠습니다, 상의한 뒤, 상의 후. (이상의 is "or more".)
    r"(?<![가-힣])상의\s*(?:하|한|할|해|드|뒤|후)",
    # Approval in any wording. (동의어 is "synonym".)
    r"승인|허락|허가|컨펌|결재|동의(?!어)",
    r"사인[이만]?\s*(?:떨어지|나면|오면)",
    r"권한(?:이|을)?\s*(?:생기면|주어지면|받으면|부여되면|얻으면)",
    r"(?:오케이|오케|ok|okay)\s*(?:하면|나면|떨어지면|받으면|사인)",
    # Confirmation, an answer or a decision as a condition: 확인되면, 확인이 끝나면, 답변이 오면.
    # The 면 must end its word and must not be the 면 of 화면, 측면 and the like.
    _KOREAN_REPLY_WORDS + r"[^.!?,\n]{0,7}(?<![화측장표방단평])면(?![가-힣])",
    # The same as a point in time: 결정되는 대로, 리뷰가 끝나는 대로. (빌드가 끝나는 대로 names work
    # the agent does itself and is left to step 8.)
    _KOREAN_REPLY_WORDS + r"[^.!?,\n]{0,7}?(?:되|끝나)는\s*대로",
    # A direction that is still to be settled: 방향이 정해지면, 정해지는 대로.
    r"정해지(?:면|는\s*대로)",
    # Feedback, an opinion or an instruction that is still to come: 피드백을 받은 뒤, 지시를 받으면,
    # 의견을 듣고. (피드백 주신 내용 is feedback already given, and 의견들은 is "the opinions".)
    r"(?:피드백|의견|지시)(?:을|를)?\s*받(?:은\s*(?:뒤|후|다음|이후)|으면|고|는\s*대로)",
    r"의견(?:을\s*|도\s*|\s+)(?:듣|들어|들은|들으)",
    # Confirmation that someone else gives: 확인되는 대로, 확인받고, 민수님 확인 후.
    r"확인(?:이\s*)?(?:되면|되는\s*대로|되고\s*나면|되어야|돼야|된\s*(?:뒤|후|다음|이후))",
    r"확인을?\s*받",
    r"(?:사용자|고객|요청자|담당자|관리자|님)[가-힣]{0,2}\s*(?:최종\s*)?확인",
    # 확인 후 with nothing named to check reads as the user's confirmation. With an object in front
    # (로그 확인 후) it is the agent's own check and is left to step 8.
    (r"(?:^|[,;]\s*|(?:먼저|우선|일단|그럼|그러면|다시|최종|한\s*번)\s+)"
    r"확인\s*(?:뒤|후|이후)(?:에는?|엔)?(?![가-힣])"),
    # An answer or a decision that is still to come: 답변 후, 회신을 받고, 답을 들은 뒤, 응답을 받으면.
    r"(?:답변|답장|회신|결정)(?:을|이)?\s*(?:뒤|후|이후)(?![가-힣])",
    r"(?:답변|답장|회신|(?<![가-힣])답)(?:을|이)?\s*(?:받|듣|들으|들은|오면)",
    r"응답(?:을|이)?\s*(?:받으면|오면)",
)

_KOREAN_POSTPONED = (
    r"나중에|나중으로",
    r"다음에",
    r"추후|차후|조만간|언젠가",
    r"내일",
    # 다음 번에, 다음 기회에, 다음 PR에서. (다음 단계 is the next step of the work at hand, and
    # 다음 주석 is the next comment.)
    r"다음\s*(?:번|기회|주|달|턴|세션|버전|릴리스|스프린트|PR)\s*(?:에|때)",
    # Putting it off outright: 미루겠습니다, 미뤄 두겠습니다, 연기할게요.
    r"미루겠|미룰게요|미뤄\s*(?:두겠|둘게요)|연기하겠|연기할게요",
)

# 그 다음에, 그다음에, 그런 다음에 and 이 다음에 give the order of the steps. They do not put work off.
# (이다음에, written as one word, does.)
_KOREAN_NEXT_IN_ORDER = re.compile(r"(?<![가-힣])(?:그런?\s*|이\s+)다음에")

_KOREAN_HOLDING = (
    # 기다리다 in any form: 기다리겠습니다, 기다릴게요, 기다려 보겠습니다, 기다리고 있을게요.
    r"기다[리려릴렸]",
    r"(?:멈추|대기하|중단하|중지하|보류하)겠",
    r"(?:멈출|대기할|중단할|중지할|보류할)게요",
    r"(?:멈춰|대기해|보류해)\s*(?:두겠|둘게요|놓겠|놓을게요)",
    r"대기하고",
    r"지켜보겠|지켜볼게요",
    r"그만(?:두|하)겠|그만(?:둘|할)게요",
    # Handing the decision over: 판단은 맡기겠습니다.
    r"맡기겠|맡길게요",
    # Ending the work here: 여기서 마치겠습니다, 여기서 종료하겠습니다, 여기까지 하겠습니다, 이만
    # 마칠게요.
    r"(?:여기서|이쯤에서)(?:\s+\S+){0,2}?\s*(?:마치|마무리하|끝내|종료하)겠",
    r"(?:여기서|이쯤에서)(?:\s+\S+){0,2}?\s*(?:마칠|마무리할|끝낼|종료할)게요",
    r"(?:여기까지만?|이만)\s*(?:하|마치|마무리하|끝내)겠",
    r"(?:여기까지만?|이만)\s*(?:할|마칠|마무리할|끝낼)게요",
    # Declining: 하지 않겠습니다, 하지 않기로 하겠습니다, 하지 않고 두겠습니다, 구현하지 않고
    # 넘어가겠습니다, 안 하겠습니다, 못 하겠습니다, 건너뛰겠습니다, 제외하겠습니다, 피하겠습니다,
    # 손대지 않고. (하지 않고 테스트만 돌리겠습니다 leaves one thing out and still does the other.
    # 안내 is "guidance" and A안 is "option A", so 안 must stand alone in front of the verb.)
    r"않겠|않을게요",
    r"않기로\s*(?:하겠|할게요)",
    r"않고\s*(?:두겠|둘게요|넘어가겠|넘어갈게요)",
    r"(?<![가-힣A-Za-z0-9])[안못]\s+[가-힣]{1,5}(?:겠|게요)",
    r"안하겠|안할게요",
    r"건너뛰겠|건너뛸게요|생략하겠|생략할게요|손대지",
    r"제외하겠|제외할게요|피하겠|피할게요",
    # Leaving something as it is: 남겨 두겠습니다, 그대로 두겠습니다, 이 파일은 두겠습니다.
    # (해 두겠습니다 after a verb is "I'll have it done" and is left to step 8.)
    r"남겨\s*(?:두겠|둘게요|놓겠|놓을게요)",
    r"(?:그대로|이대로|그냥)\s*(?:두겠|둘게요|놔두겠|놔둘게요|남기겠|남길게요)",
    r"[은는]\s*(?:두겠|둘게요)",
    r"놔두겠|놔둘게요|내버려\s*두",
)

_KOREAN_FUTURE_ENDINGS = ("겠습니다", "겠어요", "겠다")
_NON_ANNOUNCING_STEMS = ("알", "모르", "좋", "되", "있", "없", "감사하", "같")
_KOREAN_PROMISE_ENDING = "게요"

# A precomposed Hangul syllable is 0xAC00 + (initial * 21 + vowel) * 28 + final, and ㄹ is final 8.
_HANGUL_FIRST = 0xAC00
_HANGUL_LAST = 0xD7A3
_HANGUL_FINALS = 28
_RIEUL_FINAL = 8

# --- steps 4 to 6, compiled --------------------------------------------------------------------


def _phrases(english, korean) -> re.Pattern:
    return re.compile(r"\b" + _any(*english) + "|" + _any(*korean), re.IGNORECASE)


_OFFER = _phrases(_ENGLISH_CONDITIONS, _KOREAN_CONDITIONS)
_POSTPONED = _phrases(_ENGLISH_POSTPONED, _KOREAN_POSTPONED)
_HOLDING = _phrases(_ENGLISH_HOLDING, _KOREAN_HOLDING)


def is_announced_step(text: str) -> bool:
    """True when the last sentence of ``text`` only announces what the agent will do next.

    ``text`` is the final reply shown to the user. Anything that is not a ``str`` gives ``False``.
    """
    if not isinstance(text, str):
        return False

    # Step 1.
    stripped = text.strip()
    if not stripped or stripped.endswith(_CODE_FENCE):
        return False

    # Step 2. ``body`` is the sentence without what closes it: end marks, closing quotes and
    # brackets, emphasis marks, pictographs, a colon.
    in_front, sentence = _last_sentence(stripped[-TAIL_CHARS:], len(stripped) > TAIL_CHARS)
    if in_front is None or len(sentence) > MAX_SENTENCE_CHARS:
        return False
    sentence = sentence.replace(_CURLY_APOSTROPHE, "'")
    body = sentence[:_word_end(sentence)]
    if not body:
        return False

    # Steps 3 to 6: reasons not to continue, checked before either announcement rule.
    if _is_question(sentence[len(body):], body) or any(map(_ends_as_question, in_front)):
        return False
    if _OFFER.search(sentence):
        return False
    if _POSTPONED.search(_KOREAN_NEXT_IN_ORDER.sub(" ", sentence)):
        return False
    if _HOLDING.search(sentence):
        return False

    # Step 7.
    if _ENGLISH_ANNOUNCEMENT.match(sentence):
        return True

    # Steps 8 and 9.
    return _is_korean_announcement(body)


def _last_sentence(text: str, cut: bool):
    """``(in_front, sentence)``: the last sentence of ``text`` and what it follows.

    ``text`` is the stripped end of the reply, and ``cut`` says that the reply has more text above
    it. ``sentence`` runs from its first letter or digit to the end of the last line: a line break
    always ends a sentence. The list marker of that line and whatever stands in front of the
    sentence's first letter or digit (emphasis marks, an opening quote or bracket, a pictograph) are
    left out. What follows the sentence is kept, its end marks included, so the caller can see how
    it closes. Pieces without a letter or digit, such as a pictograph after the full stop, are not
    sentences; they stay attached to the sentence in front of them.

    ``in_front`` holds the pieces of text the sentence follows, and step 3 asks of each whether it
    ends in a question. It is the rest of the last line up to the sentence, or, when the sentence
    is the first one on its line, what ``_lines_in_front`` finds above that line. It is empty when
    the reply starts with the sentence. It is ``None`` when ``text`` holds nothing readable in front
    of the sentence although the reply goes on above: what the sentence follows is then unknown.
    """
    line_start = max(text.rfind("\n"), text.rfind("\r")) + 1
    line = text[line_start:]
    line = line[_LIST_MARKERS.match(line).end():]

    sentence_start = 0
    piece_start = 0
    for match in _SENTENCE_BREAK.finditer(line):
        if _word_start(line[piece_start:match.end()]) is not None:
            sentence_start = piece_start
        piece_start = match.end()
    if _word_start(line[piece_start:]) is not None:
        sentence_start = piece_start

    same_line = line[:sentence_start]
    if _word_start(same_line) is None:
        in_front = _lines_in_front(text[:line_start], cut)
    else:
        in_front = (same_line,)

    sentence = line[sentence_start:]
    return in_front, sentence[_word_start(sentence) or 0:].strip()


def _lines_in_front(above: str, cut: bool):
    """The lines of ``above`` that a sentence on the line below it follows, the nearest one first.

    ``above`` is the read part of the reply up to that line, and ``cut`` says that the reply has
    more text above it. Lines without a letter or digit are passed over: empty lines, and rule
    lines such as "---". The first line that is left is the one the sentence follows. When it is a
    list item, the sentence also follows the line the list hangs under, which is the first line
    further up that is not a list item: options listed under a question still belong to that
    question. A list that reaches the top of ``above`` has no such line, or has it out of reach, and
    is judged by its last line alone.

    The answer is empty when ``above`` holds no line with a letter or digit, and ``None`` when the
    reply goes on above it all the same.
    """
    nearest = None
    for line in reversed(_LINE_BREAK.split(above)):
        if _word_start(line) is None:
            continue
        if not _LIST_MARKERS.match(line).end():
            return (line,) if nearest is None else (nearest, line)
        if nearest is None:
            nearest = line
    if nearest is not None:
        return (nearest,)
    return None if cut else ()


def _word_start(text: str):
    """The index of the first letter or digit in ``text``, or ``None`` when it has none."""
    for index, char in enumerate(text):
        if char.isalnum():
            return index
    return None


def _word_end(text: str) -> int:
    """The index just past the last letter or digit in ``text``, or 0 when it has none."""
    for index in range(len(text), 0, -1):
        if text[index - 1].isalnum():
            return index
    return 0


def _is_question(closing: str, body: str) -> bool:
    """Step 3. ``closing`` is what follows ``body`` in a sentence."""
    if any(mark in closing for mark in _QUESTION_MARKS):
        return True
    if body.endswith(_KOREAN_QUESTION_ENDINGS):
        return True
    return body.endswith(_KOREAN_QUESTION_AFTER_RIEUL) and _has_final_rieul(body[-2:-1])


def _ends_as_question(text: str) -> bool:
    """Step 3 for what stands in front of the last sentence: True when ``text`` ends in a question.

    A bracketed remark that closes ``text`` is read as part of what closes the question in front
    of it, so "Deploy now? (y/n)" ends in a question.
    """
    for candidate in (text, _without_closing_remark(text)):
        body = candidate[:_word_end(candidate)]
        if body and _is_question(candidate[len(body):], body):
            return True
    return False


def _without_closing_remark(text: str) -> str:
    """``text`` up to the bracketed remark that closes it, or all of ``text`` when it has none."""
    end = _word_end(text)
    opening = _BRACKETS.get(text[end:].lstrip()[:1])
    start = text.rfind(opening, 0, end) if opening else -1
    return text if start < 0 else text[:start]


def _is_korean_announcement(body: str) -> bool:
    """Step 8. ``body`` is the last sentence without what closes it."""
    for ending in _KOREAN_FUTURE_ENDINGS:
        if body.endswith(ending):
            stem = body[:-len(ending)]
            return not stem.endswith(_NON_ANNOUNCING_STEMS)
    if body.endswith(_KOREAN_PROMISE_ENDING):
        return _has_final_rieul(body[-3:-2])
    return False


def _has_final_rieul(syllable: str) -> bool:
    """True when ``syllable`` is one Hangul syllable whose final consonant is ㄹ."""
    if len(syllable) != 1:
        return False
    code = ord(syllable)
    if not _HANGUL_FIRST <= code <= _HANGUL_LAST:
        return False
    return (code - _HANGUL_FIRST) % _HANGUL_FINALS == _RIEUL_FINAL
