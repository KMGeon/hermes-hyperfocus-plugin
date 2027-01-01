"""Fast deterministic subset. Use benchmarks.invariants for longer campaigns."""

from benchmarks.invariants import exercise


def test_policy_and_result_permutations(load_plugin):
    out = exercise(load_plugin(), 200)
    assert not out["failures"], out["samples"]
    assert out["counts"]["reordered_results"] == 72
    assert out["counts"]["unicode"] == 200
