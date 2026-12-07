"""Best-effort delivery for configured Antinuke channel and owner alerts."""

from __future__ import annotations

import logging
from typing import Any

import discord

from utils.antinuke_config import ANTINUKE_PROTECTIONS, AntinukeAccess, get_antinuke_access


logger = logging.getLogger(__name__)


def _actor_label(actor: Any) -> str:
    if actor is None:
        return "Unknown actor"
    mention = getattr(actor, "mention", None)
    actor_id = getattr(actor, "id", None)
    name = getattr(actor, "display_name", None) or getattr(actor, "name", None)
    label = str(mention or name or (type(actor).__name__ if actor_id is not None else actor))
    return f"{label} (`{actor_id}`)" if actor_id is not None else label


def _target_label(target: Any) -> str:
    target_id = getattr(target, "id", None)
    jump_url = getattr(target, "jump_url", None)
    channel = getattr(target, "channel", None)
    channel_mention = getattr(channel, "mention", None)
    if target_id is not None and jump_url:
        location = f" in {channel_mention}" if channel_mention else ""
        return f"[View message]({jump_url}){location} (`{target_id}`)"
    return _actor_label(target)


async def send_antinuke_alert(
    bot: Any,
    guild: Any,
    protection: str,
    actor: Any,
    reason: str,
    *,
    target: Any = None,
    access: AntinukeAccess | None = None,
) -> None:
    """Send an event alert to configured destinations without interrupting enforcement."""
    try:
        access = access or get_antinuke_access()
        get_settings = getattr(access, "get_antinuke_alert_settings", None)
        if not callable(get_settings):
            return
        channel_id, notify_owner = await get_settings(guild.id)
    except Exception:
        # An alert database error must never prevent a protection or recovery action.
        logger.exception("Could not load Antinuke alert settings for guild %s", getattr(guild, "id", "?"))
        return

    if channel_id is None and not notify_owner:
        return

    from utils.cv2 import create_error_box

    label = ANTINUKE_PROTECTIONS.get(protection, protection.replace("_", " ").title())
    sections = [
        f"**Protection**\n{label}",
        f"**Actor**\n{_actor_label(actor)}",
    ]
    if target is not None:
        sections.append(f"**Target**\n{_target_label(target)}")
    title = f"Antinuke Alert · {getattr(guild, 'name', 'Server')}"
    alert_reason = reason or "Unauthorized activity detected"

    def _alert_view():
        return create_error_box(
            title,
            alert_reason,
            sections=sections,
            footer=f"Guild ID: {getattr(guild, 'id', 'unknown')}",
            accent_color=0xED4245,
            timeout=None,
        )

    allowed_mentions = discord.AllowedMentions.none()
    if channel_id is not None:
        channel = None
        try:
            get_channel = getattr(guild, "get_channel", None)
            if callable(get_channel):
                channel = get_channel(channel_id)
            if channel is None:
                get_channel = getattr(bot, "get_channel", None)
                if callable(get_channel):
                    channel = get_channel(channel_id)
            if channel is None:
                fetch_channel = getattr(bot, "fetch_channel", None)
                if callable(fetch_channel):
                    channel = await fetch_channel(channel_id)
            if channel is not None and callable(getattr(channel, "send", None)):
                await channel.send(view=_alert_view(), allowed_mentions=allowed_mentions)
        except Exception:
            logger.debug("Could not send Antinuke log to channel %s", channel_id, exc_info=True)

    if notify_owner:
        try:
            owner = getattr(guild, "owner", None)
            if owner is None:
                get_member = getattr(guild, "get_member", None)
                if callable(get_member):
                    owner = get_member(guild.owner_id)
            if owner is None:
                fetch_user = getattr(bot, "fetch_user", None)
                if callable(fetch_user):
                    owner = await fetch_user(guild.owner_id)
            if owner is not None and callable(getattr(owner, "send", None)):
                await owner.send(view=_alert_view(), allowed_mentions=allowed_mentions)
        except Exception:
            logger.debug("Could not DM the owner Antinuke alert for guild %s", guild.id, exc_info=True)
