"""First-action study. Only successful, independently verified Hermes loads count."""

import argparse
import json
import random
import sys
from contextlib import ExitStack
from pathlib import Path

from .local_model import SKILL, Model, select
from .profiles import profile
from .trials import HOLDOUT, TASKS


def run(options):
    model = Model(options.model)
    variants = options.variants
    tasks = HOLDOUT if options.holdout else TASKS
    jobs = [
        (case, lang, n)
        for case in tasks
        for lang in range(2)
        for n in range(options.repeat)
    ]
    random.Random(1438).shuffle(jobs)
    with ExitStack() as stack, options.output.open("x", encoding="utf-8") as output:
        hosts = {
            v: stack.enter_context(profile(v, competition=options.competition))
            for v in variants
        }
        for index, (case, lang, n) in enumerate(jobs):
            seed = 737 + list(tasks).index(case) * 100 + lang * 10 + n
            sid = f"trial-{case}-{lang}-{n}"
            for variant in variants if index % 2 == 0 else variants[::-1]:
                host, digest = hosts[variant]
                context, _bodies, metric = select(
                    model, host, sid, tasks[case][lang], seed
                )
                if (SKILL in context["index"]) != (variant != "core"):
                    raise RuntimeError("Skill visibility mismatch")
                row = dict(
                    variant=variant,
                    digest=digest,
                    competition=options.competition,
                    case=case,
                    language=("ko", "en")[lang],
                    repeat=n,
                    seed=seed,
                    **metric,
                )
                print(json.dumps(row), file=output, flush=True)
                print(variant, sid, metric["loaded"], metric["seconds"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--competition", action="store_true")
    parser.add_argument("--holdout", action="store_true")
    parser.add_argument(
        "--variants",
        nargs="+",
        choices=["core", "previous", "candidate"],
        default=["candidate"],
    )
    sys.exit(run(parser.parse_args()))
