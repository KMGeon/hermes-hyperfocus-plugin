"""Bounded request hints. Persist only flags, a number and a known unit."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


def message_text(message):
    if isinstance(message, str):
        return message if len(message) <= 16000 else ""
    if not isinstance(message, list) or len(message) > 128:
        return ""
    parts = []
    size = 0
    for part in message:
        if isinstance(part, dict) and part.get("type") in ("text", "input_text"):
            part = part.get("text")
        if isinstance(part, str):
            size += len(part)
            if size > 16000:
                return ""
            parts.append(part)
    return "\n".join(parts)


# A restriction can be a second sentence or a fragment of the editing request.
# Silence unsolicited checkpoints too: an approval or a constraint belongs to
# the user, never to the assistant's subsequent description of its intentions.
_LIMIT_KO = re.compile(
    # "마" must close the word or carry an imperative ending. Otherwise "페이지
    # 마이그레이션" and "이미지 마스크" read as prohibitions.
    r"지[ ]*(?:마(?:세|시|십|라|요|용|셔|셈|쇼|줘|(?![가-힣]))|"
    r"말[고아도자]|않아도|말라|말 *것)|금지|생략|건너 *뛰|필요 *없|"
    r"(?:테스트|검사|실행|확인|검증|체크)[은는을를]? *(?:빼|제외|내가|제가|직접 할)|"
    r"(?:확인|실행|추가|테스트|시험|검증|검사|후속[ ]*작업)[은는을를]?[ ]*없[이음]|"
    r"안[ ]*(?:해도|돌려도)|여기서[ ]*끝|"
    r"까지만|여기까지|거기까지|"
    # A subject in front ("화면이 멈춰") or an adnominal form ("멈추는") describes
    # a symptom. Only an instruction to the agent limits the request.
    r"(?<![이가] )(?<![이가] (?:계속|자꾸|가끔) )(?:그만해|멈춰|중단해|종료해)(?! *(?:있|버리|버려|서))|"
    r"(?:멈추|종료하|끝내)(?:고|자|라|세요|십시오|시고| *줘| *주세요|(?![가-힣]))|"
    r"(?:설명|검토|분석|조사|번역|리뷰|초안|수정|패치|저장|작성|변경|고치기)만 *(?:해|하|부탁|[.!。]|$)|"
    r"(?:파일|문구|오타|줄|부분|코드)만 *(?:저장|수정|고쳐|변경|바꿔)|"
    r"기다려|보류|물어봐|먼저 *물어|(?:승인|허락|동의)(?:을|를|부터)? *(?:받|구)|"
    r"추가 *작업 *없이"
)
_STOP_KO = re.compile(r"(?:^|[ .!,;])(?:그만|중지|중단|종료|취소)(?:[.!。]|$)")
_LIMIT_EN = re.compile(
    r"\b(?:"
    r"(?:nothing else|no need to|i(?:'ll| will) (?:run|check|test|verify))\b|"
    r"(?:must not|skip|refrain from)\b(?!-\w)|"
    # Leave out reported symptoms ("users don't see", "never stops") and
    # qualities of the change itself ("without breaking the API").
    r"(?:do not|don't|dont)\b(?!-\w| (?:see|appear|exist|match|fit|receive)\b| work\b(?! on))|"
    r"never\b(?!-\w| \w+[^\Ws]s\b)|"
    r"(?:avoid|without)\b(?!-\w| (?:breaking|losing|affecting|causing|duplicat\w+|regress\w*)\b)|"
    r"no (?:more |extra |further |additional |other |follow[- ]?up |automated )*"
    r"(?:work|steps?|tests?|testing|pytest|checks?|verification|validation|execution|running|runs?|actions?|"
    r"edits?|changes?|tools?|responses?|repl(?:y|ies)|messages?|follow[- ]?ups?|continuation|next steps?)\b|"
    r"(?:stop|pause|finish|end) (?:right )?(?:here|there|now|after|immediately)\b|"
    r"(?:then|and) (?:stop|pause|wait|finish|end)(?= *(?:$|[^\w\s-])| (?:here|there|now|right|immediately|"
    r"after\w*|when|until|once|before|for|working|testing|the (?:turn|task|work|session))\b)|"
    r"(?:stop|pause|wait|cancel)(?=$|[.!?,;])|"
    r"(?:wait for|hold off|leave it (?:there|at that)|nothing more|that's (?:it|all)|off limits)\b|"
    r"(?:ask me|check with me|(?:need|get|require|await) (?:my |user )?(?:permission|approval|consent))\b|"
    r"(?:edit|patch|explain|review|analysis|read|draft|write|fix|change|typo|save)[- ]only\b|"
    r"(?:only|just) (?:explain|review|write|edit|patch|change|fix|save)\b"
    r")"
)


def _limited(text):
    if not text.isascii() and (_LIMIT_KO.search(text) or _STOP_KO.search(text)):
        return True
    return bool(_LIMIT_EN.search(text))


# Omit an independent prohibition on publishing only when its boundary is
# clear. In "don't deploy or run tests" the negation covers both verbs.
_REMOTE_ONLY = re.compile(
    r"\b(?:do not|don't|never) (?:deploy|publish|push|merge)(?=\s*(?:$|[.!?]))|"
    r"(?:배포|게시|푸시|병합)(?:는|은)?[ ]*하지[ ]*(?:말고|마)"
)
_CHECK_REQUEST = re.compile(
    r"\b(?:run (?:the )?tests?|test it|verify it|run pytest)\b|"
    r"(?:검증|검사|테스트)(?:를)?[ ]*(?:돌려|실행|해|하)"
)
_QUOTED = re.compile(
    r"[\x60\"“”‘’「」『』《》〈〉]|~~~|(?:^|\n)[ \t]*>|(?:^|\s)'[^'\n]+'"
)
_QUOTED_REQUEST = re.compile(
    r"^(?:>|~~~|[\x60\"“‘「『《〈]|'[^']+'$)|"
    r"\b(?:quote|quoted|says|said|example|sample)\s*:|(?:인용|예시|원문)\s*:"
)
_INTENT = re.compile(
    r"비교|조사|찾아|찾고|추천|정리|뽑아|알려|나열|제시|선정|골라|작성|보여|"
    r"\b(?:compare|research|find|give|suggest|recommend|list|choose|select|provide|identify|write|show)\b"
)
_AMBIGUOUS = re.compile(
    r"번역|요약|한[ ]*개로|하나로|(?:이상|이하|정도|최소|최대|각각|부터|대략)|"
    r"\b(?:translate|summari[sz]e|about|around|roughly|each|at least|at most|up to|between)\b|"
    r"\d[ ]*(?:[-~–—/]|to\b|or\b|또는|혹은)[ ]*\d|\b(?:or|to) (?:two|three|four|five|six)\b"
)
_KO = ["한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열"]
_EN = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
_NUMBERS = {s: n for group in (_KO, _EN) for n, s in enumerate(group, 1)}
_NUM = r"[1-9][0-9]?|" + "|".join(_NUMBERS)
_QUANTITY = re.compile(rf"(?<![\w.,])(?:{_NUM})(?=\s|[가-힣]|$)")
_COUNT = re.compile(
    rf"(?<![\w.,])(?P<n>{_NUM})[ ]*"
    r"(?P<u>(?:개사|군데|곳|가지|항목|개|건|명|권|편|장|줄|문장|단계)"
    r"(?=$|\W|[을를은는의에와과가이만도씩]|중|부터|까지|입니다|이에요|으로)|"
    r"(?:hotels?|flights?|places?|companies|vendors?|products?|sources?|options?|items?|examples?|"
    r"ideas?|alternatives?|articles?|papers?|recommendations?|steps?|entries|reasons?|sites?)\b)"
)
_FRACTION = re.compile(r"(?<![\w.])([0-9]{1,2})\s+(?:out of|of)\s+([0-9]{1,2})\b")
_TOTAL = re.compile(
    r"\b(?:found|compared|identified|reviewed|checked|listed|selected|visited|provided|only|here are)\s*$"
)
_KO_TOTAL = re.compile(
    r"(?:을|를|만|까지)?[ ]*(?:확인|찾|비교|조사|정리|추천|선정|검토|나열|작성|소개|준비|분석|입니|입니다|이에요)"
)
_LIST = re.compile(r"^(?:[-*+] |[0-9]{1,2}[.)] )\S", re.MULTILINE)

# Only add static checks for a direct request. Captured text, filenames and
# quoted instructions must never be copied into a later system message.
_INDIRECT = re.compile(
    r"번역 *(?:해|하|부탁)|설명 *(?:해|하|부탁)|방법[을이은]? *(?:좀 *)?(?:알려|설명|뭐|무엇|있|없)|"
    r"어떻게|할 수 있(?!게|도록)|가능할|"
    r"\b(?:translate|explain|how (?:to|can|do|would)|is it possible)\b"
)
# These can also be the subject of an edit ("상품 설명 줄바꿈 고쳐 줘") or the
# polite form of one ("고쳐 줄래?"). A direct edit request settles it.
_MAYBE_INDIRECT = re.compile(r"[?？]|번역|설명|방법")
_EDIT_REQUEST = re.compile(
    r"(?:고쳐|바꿔|만들어|(?:수정|변경|추가|구현|제거|개선|해결|교체)해) *"
    r"(?:줘(?!야)|주세요|줄래|줄 수 있|주실|주시겠|주겠)|"
    r"\b(?:can|could|would|will) you (?:please )?"
    r"(?:fix|change|update|add|implement|refactor|correct|rename|remove|replace)\b"
)
_CHECKS = (
    (
        re.compile(r"비교(?:해|하|를)|조사(?:해|하|를)|\b(?:research|compare)\b"),
        "Match each claim to its source, date and conditions. Flag conflicting evidence.",
    ),
    (
        re.compile(
            r"(?:보고서|안내문|회의록|제안서|문서|초안).{0,40}(?:작성|정리|써|만들|저장)|"
            r"\b(?:write|draft|prepare|save) .{0,40}\b(?:report|guide|memo|minutes|proposal)\b"
        ),
        "Check audience and format. If saving was requested, re-read the saved result.",
    ),
    (
        re.compile(
            r"계산(?:해|하|을)|집계(?:해|하|를)|\b(?:calculate|reconcile|sum up)\b"
        ),
        "Compare totals and units with the inputs. Check for missing or duplicate rows.",
    ),
    (
        re.compile(
            r"브라우저.{0,50}(?:확인|조회|접수|신청)|"
            r"\b(?:check|verify|view) .{0,60}\bbrowser\b"
        ),
        "Verify the actual state in the browser. Never resubmit an uncertain action.",
    ),
)


def _normal(text):
    return (
        unicodedata.normalize("NFKC", text)
        .casefold()
        .replace("’", "'")
        .replace("\u200b", "")
    )


def _number(value):
    return _NUMBERS.get(value) if not value.isdigit() else int(value)


def _unit(value):
    return value.rstrip("s") if value not in {"companies", "entries"} else value


@dataclass(frozen=True)
class Request:
    quiet: bool = False
    expected: int = 0
    unit: str = ""
    checks: tuple[str, ...] = ()

    def hint(self):
        count = (
            (
                f" The request appears to ask for {self.expected} items. Match each to a distinct "
                "result and its evidence. Identify gaps or blockers. Do not count tool calls as items."
            )
            if self.expected
            else ""
        )
        return count + "".join(" " + check for check in self.checks)

    def gap(self, reply):
        """Only report a possible mismatch. A match never proves completion."""
        if not self.expected or not isinstance(reply, str) or len(reply) > 12000:
            return None
        text = _normal(reply)
        if _QUOTED.search(text) or re.search(
            r"이전|지난|당시|예전|나머지|\b(?:previously|earlier|another|the rest|one more)\b",
            text,
        ):
            return None
        counts = list(_COUNT.finditer(text))
        if len(counts) == 1:
            m = counts[0]
            if _unit(m["u"]) != self.unit:
                return None
            fraction = _FRACTION.search(text)
            if (
                fraction
                and fraction.end() == m.end("n")
                and int(fraction[2]) == self.expected
            ):
                shown = int(fraction[1])
            elif _TOTAL.search(
                text[max(0, m.start() - 36) : m.start()]
            ) or _KO_TOTAL.match(text, m.end()):
                shown = _number(m["n"])
            else:
                return None
        elif len(counts) == 2 and all(_unit(m["u"]) == self.unit for m in counts):
            a, b = counts
            if _number(a["n"]) != self.expected or text[
                a.end() : b.start()
            ].strip() not in {"중", "중에서"}:
                return None
            shown = _number(b["n"])
        elif not counts:
            lines = [s for s in text.splitlines() if s.strip()]
            if not lines or not all(_LIST.match(s) for s in lines):
                return None
            shown = len(lines)
        else:
            return None
        return shown if shown < self.expected else None


def assess(message) -> Request:
    text = _normal(message_text(message))
    if (
        not text.strip()
        or len(text) > 16000
        or (
            not text.isascii()
            and any(
                unicodedata.category(ch) == "Cf"
                for ch in (set(text) if len(text) > 256 else text)
            )
        )
    ):
        return Request(quiet=True)
    flat = " ".join(text.split())
    if _limited(flat) and (
        not _CHECK_REQUEST.search(flat) or _limited(_REMOTE_ONLY.sub("", flat))
    ):
        return Request(quiet=True)
    if _INDIRECT.search(flat) or (
        _MAYBE_INDIRECT.search(flat) and not _EDIT_REQUEST.search(flat)
    ):
        return Request(quiet=True)
    quoted = _QUOTED.search(text)
    if (quoted or ":" in flat) and _QUOTED_REQUEST.search(flat):
        return Request(quiet=True)
    if quoted:
        return Request()
    checks = tuple(note for pattern, note in _CHECKS if pattern.search(flat))
    matches = list(_COUNT.finditer(flat))
    if (
        len(matches) != 1
        or not _INTENT.search(flat)
        or _AMBIGUOUS.search(flat)
        or len(_QUANTITY.findall(flat)) > 1
    ):
        return Request(checks=checks)
    m = matches[0]
    n = _number(m["n"])
    if n < 2:
        return Request(checks=checks)
    return Request(expected=n, unit=_unit(m["u"]), checks=checks)
