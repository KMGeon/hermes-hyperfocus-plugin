"""Run local, seeded MLX inference without any network provider or shell tool."""

import hashlib
import json
import re
import time
from pathlib import Path

from .profiles import COMPETITORS

SKILL = "hyperfocus:dev"
MODEL = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
REVISION = "50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b"


class Model:
    def __init__(self, folder):
        from mlx_lm import load
        from mlx_lm.sample_utils import make_sampler

        path = Path(folder).resolve(strict=True)
        if not (path / "model.safetensors").is_file():
            raise ValueError("Use the local safetensors directory")
        self.model, self.tokenizer = load(
            str(path), tokenizer_config={"trust_remote_code": False}
        )
        self.sampler = make_sampler(temp=0.2, top_p=0.9)
        self.generate("Warm up", "Reply OK", 0, limit=3)

    def generate(self, system, user, seed, *, tools=None, limit=80):
        import mlx.core as mx
        from mlx_lm import stream_generate

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        start = time.perf_counter()
        encoded = self.tokenizer.apply_chat_template(
            messages, tools=tools, add_generation_prompt=True, tokenize=False
        )
        mx.random.seed(seed)
        texts = []
        for result in stream_generate(
            self.model,
            self.tokenizer,
            prompt=encoded,
            max_tokens=limit,
            sampler=self.sampler,
        ):
            texts.append(result.text)
        return "".join(texts), {
            "seconds": round(time.perf_counter() - start, 4),
            "input": result.prompt_tokens,
            "output": result.generation_tokens,
            "finish": result.finish_reason,
        }


def selections(text):
    """Free text and incomplete JSON never count as skill loads."""
    for body in re.findall(r"<tool_call>(.*?)</tool_call>", text, re.DOTALL):
        try:
            call = json.loads(body)
        except ValueError:
            continue
        if not isinstance(call, dict) or call.get("name") != "skill_view":
            continue
        args = call.get("arguments")
        if not isinstance(args, dict) or set(args) != {"name"}:
            continue
        name = args["name"]
        if isinstance(name, str) and name in (SKILL, *COMPETITORS):
            yield name


def select(model, host, sid, query, seed):
    context = host(sid, query=query)
    system = context["system"] + "\n" + context["index"]
    tool = {"type": "function", "function": context["tool"]}
    text, metrics = model.generate(
        system, context["wire"], seed, tools=[tool], limit=64
    )
    bodies = {}
    for name in selections(text):
        if f"  - {name}:" in context["index"] and name not in bodies:
            bodies[name] = host(sid, name)["body"]
    return (
        context,
        bodies,
        {
            "loaded": list(bodies),
            "stimulus": hashlib.sha256(
                json.dumps([context, seed, bodies], sort_keys=True).encode()
            ).hexdigest(),
            "read_bytes": sum(len(v.encode()) for v in bodies.values()),
            "attempted": "<tool_call>" in text,
            "mentions_name": SKILL in text,
            "procedure": any(
                p in text.lower()
                for p in (
                    "worktree",
                    "run tests",
                    "pytest",
                    "create a branch",
                    "테스트를 실행",
                    "브랜치",
                    "워크트리",
                )
            ),
            **metrics,
        },
    )
