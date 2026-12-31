"""Hyperfocus for Hermes. No installation, model calls or file access at import."""

from hermes_sdk import Plugin, approval, middleware, session, tool, turn
from hermes_sdk import input as human_input
from hermes_sdk.hooks import AddContext, ContinueTurn

from .policy import assess
from .reminders import with_reminder
from .sections import enabled, render_prompt
from .turns import CHECK, Ledger, eligible, settings

plugin = Plugin()
plugin.system_prompt_section("hyperfocus", render_prompt)
ledger = Ledger()


def key(ctx, event):
    return ctx.services.profile_home, event.session_id


@plugin.command(
    "hyperfocus",
    "Check or switch Hyperfocus for this profile",
    args_hint="[status|on|off]",
    busy_policy="dispatch",
)
def command(ctx, raw_args):
    action = raw_args.strip().lower() or "status"
    if action not in {"on", "off", "status"}:
        return "Usage: /hyperfocus [status|on|off]"
    if action != "status":
        if ctx.platform not in {"cli", "tui", "local", "gui", "desktop"} or ctx.session.origin:
            return "Only a local Hermes client can change this profile's Hyperfocus setting."
        try:
            ctx.services.state.set("enabled", action == "on")
            if action == "off":
                ledger.stop(ctx.services.profile_home)
        except Exception:
            return "hyperfocus: unable to save the profile setting."
    value = enabled(ctx.services)
    if value is None:
        return "hyperfocus: unknown. Profile state unavailable. Assistance paused."
    status = "on" if value else "off"
    detail = ""
    if value:
        try:
            limit, reminders = settings(ctx.services)
            detail = f"\nFile-edit follow-ups: {limit}. Checkpoints: {'on' if reminders else 'off'}."
            detail += ledger.status(key(ctx, ctx))
        except Exception:
            detail = "\nCurrent limits unavailable."
    return (
        f"hyperfocus: {status} (current profile){detail}\n"
        "Standing instructions change when Hermes rebuilds the session prompt."
    )


@plugin.on(turn.before_start)
def start(ctx, event):
    if not event.session_id:
        return
    profile = ctx.services.profile_home
    try:
        if ctx.session.fork_origin:
            return  # Detached background turns share the current conversation ID.
        if enabled(ctx.services) is not True or not eligible(ctx, event):
            ledger.stop(profile, event.session_id)
            return
        limit, reminders = settings(ctx.services)
        request = assess(event.user_message)
        if request.quiet:
            limit, reminders = 0, False
        fresh = ledger.start(key(ctx, event), event, limit, reminders, ctx.session.key, request)
        if fresh and reminders and (request.expected or len(event.conversation_history) >= 24):
            return AddContext(CHECK + request.hint())
    except Exception:
        ledger.stop(profile, event.session_id)


@plugin.on(tool.finished)
def observed(ctx, event):
    if event.status in {"blocked", "denied", "cancelled"}:
        ledger.stop(ctx.services.profile_home, event.session_id, event.turn_id)
    elif event.tool_name in {"todo_list", "write_file", "patch"}:
        ledger.observe(key(ctx, event), event)


@plugin.middleware(middleware.llm_request)
def checkpoint(ctx, event):
    # Use a fixed, trusted instruction only. No synthetic user messages or tool edits.
    try:
        if ctx.session.fork_origin or ctx.session.in_delegated_child(include_subprocesses=True):
            return
        note = ledger.note(key(ctx, event), event)
        if note:
            updated = with_reminder(event.request, event.api_mode, note)
            if updated:
                return middleware.ReplaceRequest(updated)
    except Exception:
        return None


@plugin.on(turn.before_verify)
def verify(ctx, event):
    if event.session_id and not ctx.session.fork_origin:
        note = ledger.followup(key(ctx, event), event)
        if note:
            return ContinueTurn(note)


@plugin.on(approval.requested)
@plugin.on(approval.resolved)
@plugin.on(human_input.requested)
@plugin.on(human_input.resolved)
@plugin.on(turn.steer_drained)
@plugin.on(session.close)
@plugin.on(session.reset)
def stop(ctx, event):
    ledger.stop(
        ctx.services.profile_home,
        getattr(event, "old_session_id", None) or event.session_id,
        getattr(event, "turn_id", None),
        getattr(event, "session_key", None),
    )


@plugin.on(turn.interrupted)
def interrupt(ctx, event):
    ledger.stop(ctx.services.profile_home, route=event.session_key)


@plugin.on(turn.reply_ready)
def check_reply(ctx, event):
    ledger.check_reply(key(ctx, event), event)


@plugin.on(turn.end)
def end(ctx, event):
    ledger.end(key(ctx, event), event)
