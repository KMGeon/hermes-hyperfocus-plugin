"""Add a fixed checkpoint to an existing provider instruction, if unambiguous."""

from collections.abc import Mapping


def _append(content, note):
    if isinstance(content, str):
        if content.strip() and note not in content:
            return f"{content}\n\n{note}"
        return None
    if not isinstance(content, list) or not content:
        return None
    for block in content:
        if not isinstance(block, Mapping) or block.get("type") != "text":
            return None
        text = block.get("text")
        if not isinstance(text, str) or not text.strip() or note in text:
            return None
    # Leave existing cache boundaries on their original, byte-identical blocks.
    return [*content, {"type": "text", "text": note}]


def with_reminder(request: Mapping, api_mode: str, note: str) -> dict | None:
    """Return the complete visible request or abstain from editing it."""
    if not isinstance(request, Mapping) or not isinstance(note, str) or not note.strip():
        return None

    if api_mode == "codex_responses":
        instructions = request.get("instructions")
        if "system" in request or "messages" in request or not isinstance(instructions, str):
            return None
        updated = _append(instructions, note)
        return {**request, "instructions": updated} if updated else None

    if "instructions" in request or "input" in request:
        return None
    if api_mode == "anthropic_messages":
        updated = _append(request.get("system"), note)
        return {**request, "system": updated} if updated else None

    if api_mode == "chat_completions" and "system" not in request:
        messages = request.get("messages")
        if not isinstance(messages, list) or not messages:
            return None
        first = messages[0]
        if not isinstance(first, Mapping) or first.get("role") not in ("system", "developer"):
            return None
        updated = _append(first.get("content"), note)
        if updated:
            return {**request, "messages": [{**first, "content": updated}, *messages[1:]]}
    return None
