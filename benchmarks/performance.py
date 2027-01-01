"""Time complete plugin callbacks, including SDK service access, without model latency."""

from __future__ import annotations

import argparse
import gc
import importlib.util
import json
import math
import sys
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from hermes_sdk.testing import FakeServices, FakeSession, TestHost

from .profiles import REVISIONS, unpack

PROMISE = "테스트를 돌려볼게요."
REPORT = "Compare three hotels, calculate the totals and write a report."
BOUNDS = "Just fix the typo, then stop. Do not run tests."
CHECK = {"messages": [{"role": "system", "content": "System instructions"}]}
EDIT = {"resolved_path": "result.md", "bytes_written": 5}


def percentiles(samples):
    values = sorted(samples)
    return {
        f"p{p}": round(values[math.ceil(len(values) * p / 100) - 1], 3)
        for p in (50, 95, 99, 100)
    }


def package(variant, path):
    sha = unpack(variant, path)
    spec = importlib.util.spec_from_file_location(
        f"hf_{variant}", path / "profile/plugins/hyperfocus/__init__.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module, sha


def scenario(
    module,
    ctx,
    seq,
    *,
    text="Hello",
    sid="session",
    history=0,
    edit=False,
    calls=0,
    ended=True,
):
    event = SimpleNamespace(
        session_id=sid,
        platform="cli",
        turn_id=f"t{seq}",
        task_id=None,
        sender_id=None,
        conversation_history=[{}] * history,
        parent_session_id=None,
        user_message=text,
        request=CHECK,
        api_mode="chat_completions",
        api_call_count=0,
        error_type=None,
        tool_name="write_file",
        args={"path": "result.md"},
        tool_call_id="w",
        api_request_id="r",
        result=EDIT,
        status="ok",
        attempt=0,
        final_response=f"파일 {seq}을 수정했습니다. {PROMISE}",
        changed_paths=["result.md"],
        assistant_response="Checked.",
    )
    module.start(ctx, event)
    notices = 0
    for i in range(1, calls + 1):
        event.api_call_count = i
        notices += module.checkpoint(ctx, event) is not None
    continued = False
    if edit:
        if hasattr(module, "started"):
            module.started(ctx, event)
        module.observed(ctx, event)
        continued = bool(module.verify(ctx, event))
    module.check_reply(ctx, event)
    if ended:
        module.end(ctx, event)
    return event, notices, continued


def timed(module, ctx, n, series):
    cases = {
        "short": {},
        "comparison": {"text": REPORT},
        "long": {"text": REPORT, "history": 30, "calls": 16},
        "edit": {"text": "고쳐서 테스트해 줘", "edit": True},
        "limited": {"text": BOUNDS, "edit": True, "calls": 6},
        "large": {"text": "내부 자료 " * 2600 + "끝까지 비교해 줘"},
    }
    results = {}
    for kind, kw in cases.items():
        samples = []
        times = n if kind != "large" else max(30, n // 16)
        for _ in range(min(40, times)):
            scenario(module, ctx, next(series), **kw)
        cpu = time.process_time_ns()
        for _ in range(times):
            t0 = time.perf_counter_ns()
            _, notices, continued = scenario(module, ctx, next(series), **kw)
            samples.append((time.perf_counter_ns() - t0) / 1000)
        if kind == "long" and notices != 2:
            raise AssertionError("Missing checkpoints")
        if kind == "edit" and not continued:
            raise AssertionError("Missing continuation")
        results[kind] = {
            "iterations": times,
            "cpu_mean_us": round((time.process_time_ns() - cpu) / times / 1000, 3),
            "wall_us": percentiles(samples),
            "notices": notices,
            "followups": int(continued),
        }
    return results


def allocation(module, ctx, series):
    module.ledger = module.turns.Ledger()
    gc.collect()
    tracemalloc.start()
    observed = {}
    for i in range(4096):
        scenario(module, ctx, next(series), sid=f"s{i}", text=REPORT, edit=True)
        if i + 1 in (512, 1024, 2048, 4096):
            gc.collect()
            observed[i + 1] = tracemalloc.get_traced_memory()[0]
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "current_bytes": observed,
        "peak_bytes": peak,
        "owners": len(module.ledger.records),
        "retired": len(module.ledger.retired),
    }


def races(module, ctx, series):
    module.ledger = module.turns.Ledger()
    start = time.perf_counter()
    wins = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        for batch in range(50):
            event, _, _ = scenario(
                module, ctx, next(series), sid=f"p{batch}", ended=False
            )
            module.observed(ctx, event)

            def verify_same(_, event=event):
                return bool(module.verify(ctx, event))

            wins.append(sum(pool.map(verify_same, range(32))))
            module.end(ctx, event)
    if set(wins) != {1}:
        raise AssertionError(f"Duplicate or missing continuation: {wins}")
    return {
        "batches": len(wins),
        "callbacks": len(wins) * 32,
        "accepted": sum(wins),
        "wall_s": round(time.perf_counter() - start, 4),
    }


def measure(variant, n):
    with TemporaryDirectory(prefix="hf-perf-") as work:
        module, sha = package(variant, Path(work))
        sessions = FakeServices(
            session=FakeSession("session", surface="cli"),
            inventory=lambda: SimpleNamespace(plugins=[]),
            profile_home=Path(work) / "profile",
        )
        series = count()
        with TestHost(module.plugin, services=sessions, plugin_id="hyperfocus"):
            ctx = SimpleNamespace(
                services=sessions.to_services(),
                session=sessions.session.to_session_service(),
            )
            result = {
                "digest": sha,
                "times": timed(module, ctx, n, series),
                "allocation": allocation(module, ctx, series),
                "races": races(module, ctx, series),
            }
            result["prompt_chars"] = len(module.sections.BASE)
            if variant == "candidate" and (
                result["times"]["limited"]["followups"]
                or result["times"]["limited"]["notices"]
                or result["allocation"]["owners"] > 512
                or result["allocation"]["retired"] > 512
            ):
                raise AssertionError("Limit regression")
            return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=1000)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("positive iterations required")
    with args.output.open("x") as output:
        for name in (*REVISIONS, "candidate"):
            data = measure(name, args.iterations)
            print(json.dumps({name: data}), file=output, flush=True)
            print(
                name, data["times"]["short"]["wall_us"], data["allocation"], flush=True
            )
