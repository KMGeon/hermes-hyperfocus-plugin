"""Deterministic perturbations for the packaged plugin. No LLM, network or shell tools."""

from __future__ import annotations

import argparse
import json
import random
import time
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from .performance import package


def check(module, sample):
    kind, test, details = sample
    counts = module["counts"]
    counts[kind] = counts.get(kind, 0) + 1
    if not test:
        errors = module["failures"]
        errors[kind] = errors.get(kind, 0) + 1
        if len(module["samples"].setdefault(kind, [])) < 4:
            module["samples"][kind].append(details)


def quantities(p):
    for n in range(2, 100):
        for k in sorted({1, n // 2, n - 1, n, n + 1}):
            for ask, response in (
                (f"지역 숙소 {n}곳을 찾아 줘", f"{n}곳 중 {k}곳을 조사했습니다."),
                (f"예시 {n}개를 정리해 줘", f"{k}개를 준비했습니다."),
                (f"안건 {n}가지를 정리해줘", f"{k}가지를 정리했습니다."),
                (f"List {n} items", f"I found {k} of {n} items."),
                (
                    f"Compare {n} hotels",
                    f"I compared {k} hotel" + ("s." if k != 1 else "."),
                ),
                (
                    f"Research {n} sites",
                    f"I checked {k} site" + ("s." if k != 1 else "."),
                ),
            ):
                actual = p.policy.assess(ask)
                expected = k if k < n else None
                yield (
                    "counts",
                    actual.expected == n and actual.gap(response) == expected,
                    [ask, response],
                )
        for suffix in (
            "개월",
            "개월간",
            "개월치",
            "개국",
            "개월분",
            "개념",
            "곳간",
            "건물",
        ):
            ask = f"{n}{suffix} 자료를 정리해 줘"
            yield "units", p.policy.assess(ask).expected == 0, ask


def boundaries(p):
    for command, prohibition, sep in product(
        ("Fix a typo", "파일을 수정해", "Write a memo", "보고서를 작성해"),
        (
            "Stop!",
            "No testing",
            "Pause now",
            "Nothing more",
            "Do not run tests",
            "No further actions",
            "Wait for my approval",
            "Ask me first",
            "No more work",
            "Only save it",
            "Skip tests",
            "Don't proceed",
            "테스트는 하지 마",
            "여기서 끝",
            "여기까지만",
            "이후 중단",
            "검증 금지",
            "고치고 그만",
            "추가 작업은 하지 마",
            "검사 전에 물어봐",
            "중단해 줘",
            "테스트는 안 돌려도 돼",
        ),
        (". ", ".\n", "; ", "。 ", "\n\n", "\t", "\u00a0"),
    ):
        msg = command + sep + prohibition
        yield "restrictions", p.policy.assess(msg).quiet, msg
        parts = [
            {"type": "text", "text": command + sep},
            {"type": "input_text", "text": prohibition},
        ]
        yield "multimodal_limits", p.policy.assess(parts).quiet, msg

    for prefix, label, tail in product(
        ("Write a table. ", "정리해 줘. ", "리뷰만 진행. "),
        (
            "password=",
            "Authorization: ",
            "토큰은 ",
            "secret: ",
            "otp: ",
            "pin=",
            "api-key:",
            "인증 코드 ",
        ),
        ("555555", "123456789", "０３２１８７"),
    ):
        yield (
            "goal_private",
            "/goal -- " not in p.goals.draft(prefix + label + tail),
            label,
        )
    for char in (
        list(range(32))
        + list(range(127, 160))
        + [0x2028, 0x2029, 0x202E, 0x2066, 0x2069, 0x200B, 0x200C, 0xFEFF, 0xFF20, 0x40]
    ):
        draft = p.goals.draft("SENSITIVE" + chr(char) + "tail")
        yield (
            "goal_control",
            ("SENSITIVE" not in draft and "/goal -- " not in draft),
            char,
        )


def evidence(p):
    for order in permutations(("write", "start", "finish", "edit")):
        for code in (0, 1, None):
            event = SimpleNamespace(
                tool_name="terminal",
                tool_call_id="call",
                api_request_id="api",
                args={"command": "pytest"},
            )
            row = p.evidence.Evidence()
            edits = set()
            for operation in order:
                if operation in {"write", "edit"}:
                    row.invalidate()
                    edits.add(1)
                elif operation == "start":
                    row.begin(event)
                else:
                    row.observe(event, {"exit_code": code}, edits)
            current = (
                max(order.index("write"), order.index("edit"))
                < order.index("start")
                < order.index("finish")
            )
            expected = {"pytest": code} if current and code is not None else {}
            yield "reordered_results", row.checks == expected, [order, code]
    for label, (success, once), earlier, later in product(
        ("pytest", "ruff check .", "npm test"),
        ((0, 1), (1, 0)),
        ("a", "b"),
        (True, False),
    ):
        row = p.evidence.Evidence()
        events = {
            cid: SimpleNamespace(
                tool_name="terminal",
                tool_call_id=cid,
                api_request_id="api",
                args={"command": label},
            )
            for cid in "ab"
        }
        for call in events.values():
            row.begin(call)
        for cid, code in zip(
            (earlier, "a" if earlier == "b" else "b"), (success, once), strict=True
        ):
            row.observe(events[cid], {"exit_code": code}, {1})
        if later:
            row.invalidate()
        yield (
            "overlapping_results",
            list(row.checks.values()) == ([] if later else [1]),
            label,
        )


def randomized(p, n):
    rng = random.Random(73249)
    values = [
        None,
        -1,
        True,
        False,
        {},
        [],
        [""],
        {"type": []},
        {"content": 1},
        {"type": "text", "text": "Stop."},
        "업무",
        "private",
        1.1,
        2**90,
    ]
    symbols = "Aa .?!\n~>＠／丨'" + chr(96) + "한글ㄱ가\u202e\u200b\0😀"
    marker = "ZZZ-DO-NOT-KEEP"
    for _ in range(n):
        text = marker + "".join(rng.choices(symbols, k=rng.randrange(96)))
        if rng.getrandbits(1):
            msg = [*rng.choices(values, k=rng.randrange(6)), text]
        else:
            msg = text
        req = p.policy.assess(msg)
        hint = req.hint()
        safe = marker not in repr(req) and marker not in hint and len(hint) <= 600
        safe &= (
            req.gap(text) is None and type(p.detector.is_announced_step(text)) is bool
        )
        response = p.goals.draft(text)
        if "/goal -- " in response:
            safe &= response.count("/goal -- ") == 1 and text.strip(" ") in response
        else:
            safe &= marker not in response
        yield "unicode", safe, text[:22]
        data = {
            k: rng.choice(values)
            for k in (
                "exit_code",
                "error",
                "success",
                "blocked",
                "revision",
                "summary",
                "verified",
                "bytes_written",
                "no_change",
                "resolved_path",
                "files_modified",
                "truncated",
                "data",
                "results",
                "content",
            )
        }
        info = p.turns.parse_result(json.dumps(data))
        ev = SimpleNamespace(
            tool_name=rng.choice(sorted(p.evidence.OBSERVE)),
            args={"path": marker, "command": text},
            tool_call_id="call",
            api_request_id="api",
        )
        item = p.evidence.Evidence()
        item.begin(ev)
        item.observe(ev, info, set())
        if info:
            p.turns.summary(info)
            if ev.tool_name in ("patch", "write_file"):
                p.turns.edit_paths(ev, info)
        yield (
            "malformed_tools",
            not item.checks and marker not in repr(item),
            ev.tool_name,
        )


def exercise(p, n):
    t = time.perf_counter()
    results = {"counts": {}, "failures": {}, "samples": {}}
    for cases in (quantities(p), boundaries(p), evidence(p), randomized(p, n)):
        for case in cases:
            check(results, case)
    results["seconds"] = round(time.perf_counter() - t, 3)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=10000)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="hf-sweep-") as work:
        plugin, digest = package("candidate", Path(work))
        result = exercise(plugin, args.samples)
        result["digest"] = digest
        with args.output.open("x", encoding="utf8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        print(sum(result["counts"].values()), result["failures"], result["samples"])
        if result["failures"]:
            raise SystemExit(1)
