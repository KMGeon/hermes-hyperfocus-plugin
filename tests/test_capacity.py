"""Exercise upper bounds under real concurrent and long sequential conversations."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from .support import make_host


def context(host):
    return SimpleNamespace(
        services=host.services.to_services(),
        session=host.services.session.to_session_service(),
    )


def event(sid, tid="a"):
    return SimpleNamespace(
        platform="cli",
        session_id=sid,
        turn_id=tid,
        user_message="Compare three hotels",
        parent_session_id=None,
        sender_id=None,
        task_id=None,
        conversation_history=[],
        tool_name="write_file",
        status="ok",
        args={"path": "demo"},
        result={"bytes_written": 5},
        tool_call_id="a",
        api_request_id="r",
        error_type=None,
        final_response="I'll check the results.",
        changed_paths=["demo"],
        attempt=0,
        api_call_count=6,
        api_mode="chat_completions",
        request={"messages": [{"role": "system", "content": "base"}]},
    )


def test_active_owner_cannot_be_displaced_by_unrelated_sessions(
    load_plugin, monkeypatch
):
    m = load_plugin()
    monkeypatch.setattr(m, "ledger", m.turns.Ledger())
    with make_host(m.plugin) as host:
        ctx = context(host)
        first = event("original")
        m.start(ctx, first)
        m.observed(ctx, first)
        for i in range(1050):
            other = event(f"session-{i}")
            m.start(ctx, other)
            m.end(ctx, other)
        assert len(m.ledger.records) <= 512 and len(m.ledger.retired) <= 512
        assert m.verify(ctx, first)
        assert not m.verify(ctx, first)


def test_full_ledger_never_evicts_live_work_to_admit_another_turn(
    load_plugin, monkeypatch
):
    m = load_plugin()
    monkeypatch.setattr(m, "ledger", m.turns.Ledger())
    with make_host(m.plugin) as host:
        ctx = context(host)
        active = [event(f"s{i}") for i in range(512)]
        for ev in active:
            m.start(ctx, ev)
            m.observed(ctx, ev)
        overflow = event("overflow")
        assert m.start(ctx, overflow) is None
        m.observed(ctx, overflow)
        assert not m.verify(ctx, overflow)
        assert m.verify(ctx, active[0])
        m.end(ctx, active[1])
        available = event("fresh")
        assert m.start(ctx, available)
        m.observed(ctx, available)
        assert m.verify(ctx, available)


def test_storm_of_overlapping_turns_cannot_reopen_budget(load_plugin, monkeypatch):
    m = load_plugin()
    monkeypatch.setattr(m, "ledger", m.turns.Ledger())
    with make_host(m.plugin) as host:
        ctx = context(host)
        batch = [event("same", str(i)) for i in range(520)]
        for ev in batch:
            m.start(ctx, ev)
            m.observed(ctx, ev)
        for ev in batch[1:]:
            m.end(ctx, ev)
        newest = event("same", "newest")
        m.start(ctx, newest)
        m.observed(ctx, newest)
        assert len(m.ledger.retired) <= 512
        assert not m.verify(ctx, newest)
        # A session reset is an explicit end to this overlap, even with a lost turn-end event.
        m.ledger.stop(ctx.services.profile_home, "same")
        fresh = event("same", "recovered")
        assert m.start(ctx, fresh)
        m.observed(ctx, fresh)
        assert m.verify(ctx, fresh)


def test_many_live_owners_and_reverse_order_callbacks(load_plugin, monkeypatch):
    m = load_plugin()
    monkeypatch.setattr(m, "ledger", m.turns.Ledger())
    with make_host(m.plugin) as host:
        ctx = context(host)
        events = [event(f"s{i}") for i in range(80)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            assert all(pool.map(lambda e: m.start(ctx, e), events))
            list(pool.map(lambda e: m.observed(ctx, e), reversed(events)))
            for callback in (m.checkpoint, m.verify):
                choices = list(
                    pool.map(lambda e, fn=callback: bool(fn(ctx, e)), events * 3)
                )
                assert all(sum(choices[i::80]) == 1 for i in range(80))
            list(pool.map(lambda e: m.end(ctx, e), events))
        assert len(m.ledger.records) == 80
        assert all(not m.verify(ctx, ev) for ev in events)
