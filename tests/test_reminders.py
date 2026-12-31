"""Exercise the request edits against the payload shapes Hermes sends to providers."""

import importlib
from copy import deepcopy
from types import MappingProxyType

import pytest

NOTE = "Review remaining steps."


@pytest.fixture
def remind(load_plugin):
    load_plugin()
    return importlib.import_module("hermes_plugins.hyperfocus.reminders").with_reminder


@pytest.mark.parametrize("role", ["system", "developer"])
def test_chat_preserves_roles_tools_and_non_text(remind, role):
    request = {
        "model": "example",
        "messages": [
            {"role": role, "content": "Rules", "name": "host"},
            {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "private"}}]},
            {
                "role": "assistant",
                "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "check", "arguments": "{}"}},
                ],
            },
            {"role": "tool", "tool_call_id": "c1", "content": "untrusted output"},
        ],
        "tools": [
            {"type": "function", "function": {"name": "check", "parameters": {"type": "object"}}}
        ],
        "response_format": {"type": "json_object"},
        "stream": True,
    }
    before = deepcopy(request)
    result = remind(MappingProxyType(request), "chat_completions", NOTE)
    assert request == before
    assert result == {
        **before,
        "messages": [
            {"role": role, "content": "Rules\n\nReview remaining steps.", "name": "host"},
            *before["messages"][1:],
        ],
    }
    assert remind(result, "chat_completions", NOTE) is None


@pytest.mark.parametrize(
    "mode,field,extra",
    [
        (
            "anthropic_messages",
            "system",
            {
                "messages": [{"role": "user", "content": "private"}],
                "max_tokens": 1200,
            },
        ),
        (
            "codex_responses",
            "instructions",
            {
                "input": [{"type": "reasoning", "encrypted_content": "opaque"}],
                "reasoning": {"effort": "high"},
            },
        ),
    ],
)
def test_preserves_non_chat_fields(remind, mode, field, extra):
    request = {field: "Rules", **extra}
    before = deepcopy(request)
    result = remind(request, mode, NOTE)
    assert request == before
    assert result == {**before, field: "Rules\n\nReview remaining steps."}
    assert remind(result, mode, NOTE) is None


@pytest.mark.parametrize("mode", ["anthropic_messages", "chat_completions"])
def test_cached_blocks_stay_intact(remind, mode):
    def payload(blocks):
        if mode == "chat_completions":
            return {"messages": [{"role": "system", "content": blocks}]}
        return {"system": blocks}

    prefix = [{"type": "text", "text": "Rules", "cache_control": {"type": "ephemeral"}}]
    request = payload(deepcopy(prefix))
    result = remind(request, mode, NOTE)
    assert request == payload(prefix)
    assert result == payload([*prefix, {"type": "text", "text": NOTE}])
    assert remind(result, mode, NOTE) is None


@pytest.mark.parametrize(
    "mode,payload",
    [
        ("unknown", {"system": "Rules"}),
        ("chat_completions", {"messages": []}),
        ("chat_completions", {"messages": [None]}),
        ("chat_completions", {"messages": [{"role": "user", "content": "Rules"}]}),
        ("chat_completions", {"messages": [{"role": "system", "content": "  "}]}),
        ("anthropic_messages", {"instructions": "Rules"}),
        ("anthropic_messages", {"system": []}),
        ("anthropic_messages", {"system": [{"type": "text", "text": 3}]}),
        ("anthropic_messages", {"system": [{"type": "image", "source": "private"}]}),
        (
            "anthropic_messages",
            {"system": [{"type": "text", "text": NOTE}, {"type": "text", "text": "end"}]},
        ),
        ("codex_responses", {"instructions": [{"type": "text", "text": "Rules"}]}),
        ("codex_responses", {"instructions": "Rules", "system": "Other"}),
    ],
)
def test_skips_unknown_ambiguous_and_duplicate_input(remind, mode, payload):
    assert remind(payload, mode, NOTE) is None
