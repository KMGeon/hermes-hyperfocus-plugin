"""Hyperfocus for Hermes. No installation, model calls or file access at import."""

from hermes_sdk import Plugin

from .sections import enabled, render_prompt

plugin = Plugin()
plugin.system_prompt_section("hyperfocus", render_prompt)


@plugin.command("hyperfocus", "Check or switch Hyperfocus for this profile",
                args_hint="[status|on|off]", busy_policy="dispatch")
def command(ctx, raw_args):
    action = raw_args.strip().lower() or "status"
    if action not in {"on", "off", "status"}:
        return "Usage: /hyperfocus [status|on|off]"
    if action != "status":
        if ctx.platform not in {"cli", "tui", "local", "gui", "desktop"} or ctx.session.origin:
            return "Only a local Hermes client can change this profile's Hyperfocus setting."
        try:
            ctx.services.state.set("enabled", action == "on")
        except Exception:
            return "hyperfocus: unable to save the profile setting."
    value = enabled(ctx.services)
    if value is None:
        return "hyperfocus: unknown. Profile state unavailable. Assistance paused."
    status = "on" if value else "off"
    return (f"hyperfocus: {status} (current profile)\n"
            "Standing instructions change when Hermes rebuilds the session prompt.")
