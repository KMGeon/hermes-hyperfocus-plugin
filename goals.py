"""Render a reviewable draft. No access to the host, the session or its active goal."""

import re
import unicodedata

_SECRET = re.compile(
    r"password|passphrase|passwd|private[ _-]?key|(?:api|secret|access|client)[ _-]?(?:key|secret)"
    r"|\b(?:bearer|authorization|cookie|credential|token|secret|auth|pwd)\s*[:= ]\s*\S"
    # Also recognize quoted JSON keys, URL parameters and Korean labels
    # with a particle in place of the usual colon or equals separator.
    r"""|(?:token|secret|session[ _-]?id|cookie|auth|credential|signature|\bkey)["']?\s*[:=]"""
    r"""|(?:token|secret|pwd|passcode|session[ _-]?(?:id|key))(?:[ _-]?value)?["']?\s*(?:[:=]|\bis\s+\S)"""
    r"""|(?:\b(?:otp|pin|[2m]fa)|(?:인증|일회용)\s*코드)(?:[ _-]?(?:code|번호))?["']?\s*"""
    r"(?:(?:은|는|is)\s*)?(?:[:=]|\d{3,})"
    r"|(?:세션|비밀)\s*(?:키|코드)|(?:토큰|암호|인증번호)(?:\s*값)?[은는]\S"
    r"|비밀[ _-]?(?:번호|키)|비번|(?:api|인증|접근)[ _-]?키"
    r"""|(?:비밀|암호|토큰|인증번호)(?:은|는|이|가|값)?(?:["']?\s*[:=]|\s+\S)"""
    r"|(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|AKIA)[a-z0-9_-]{5,}"
    r"|eyJ[\w-]+\.[\w-]+\.|[a-z0-9_+/=-]{36,}",
    re.IGNORECASE,
)
_BLANK = (
    "목표가 시작되지 않았습니다. 비밀값, 파일 참조, 특수 문자가 없는 짧은 한 줄만 입력하세요.\n"
    "Goal not started. Use one line without secrets, references or special characters.\n"
    "/hyperfocus goal <task>"
)


def draft(text: str) -> str:
    """Keep the original line intact or decline to echo any of it."""
    if (
        not text
        or len(text) >= 400
        or any(
            unicodedata.category(ch)[0] == "C" or ch in "\u2028\u2029" for ch in text
        )
    ):
        return _BLANK
    text = text.strip(" ")
    normalized = unicodedata.normalize("NFKC", text)
    if (
        not normalized.strip()
        or any(
            marker in normalized
            for marker in ("@", "\x60", "~~~", "/goal ", "$(", r"\n")
        )
        or _SECRET.search(normalized)
    ):
        return _BLANK
    korean = bool(re.search("[가-힣]", text))
    if korean:
        warning = (
            "목표가 시작되지 않았습니다. /goal status 에서 현재 목표를 먼저 확인하세요. "
            "아래 문안을 보내면 기존 목표와 검증 조건을 교체하고 즉시 시작합니다. "
            "반복과 판정에 모델 비용이 들 수 있습니다. 민감한 정보는 제외하세요."
        )
        suffix = (
            "요청한 범위 안에서 결과를 확인하세요. 새 허가나 입력이 필요하면 멈추세요."
        )
        fields = (
            "요청한 각 결과를 실제 상태와 대조하고 근거와 미확인 항목을 보고하세요.",
            "사용자의 금지 사항, 거절과 승인 대기를 지키세요.",
            "위에서 지정한 대상과 작업만 다루세요.",
            "결정, 추가 권한, 비용 지출이나 범위 확대가 필요하면 이유를 알리고 멈추세요.",
        )
    else:
        warning = (
            "Goal not started. Check /goal status first. Sending this draft replaces the goal "
            "and its checks and starts immediately. Repeated turns and judging may cost money. "
            "Keep sensitive details out."
        )
        suffix = "Verify results within scope. Stop for new approval or input."
        fields = (
            "Compare every requested result against the final state. Report evidence and gaps.",
            "Respect exclusions, denials and pending approvals.",
            "Only the named targets and requested work are in scope.",
            "Pause and explain if a decision, more access, spending or scope changes are needed.",
        )
    title = f"[Hyperfocus] {text} — {suffix}"
    if len(title) >= 400:
        return _BLANK
    lines = [f"/goal -- {title}"]
    for name, value in zip(
        ("verify", "constraints", "boundaries", "stop when"), fields, strict=True
    ):
        lines.append(f"{name}: {value}")
    fence = "\x60" * 3
    return f"{warning}\n\n{fence}text\n" + "\n".join(lines) + f"\n{fence}"
