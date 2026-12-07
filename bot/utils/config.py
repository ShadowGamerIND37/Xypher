# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   ░█▀▀░█▀█░█▀▄░█▀▀░█░█   ░█▀▄░█▀▀░█░█░█▀▀                     ║
# ║   ░█░░░█░█░█░█░█▀▀░▄▀▄   ░█░█░█▀▀░▀▄▀░▀▀█                     ║
# ║   ░▀▀▀░▀▀▀░▀▀░░▀▀▀░▀░▀   ░▀▀░░▀▀▀░░▀░░▀▀▀                     ║
# ║                                                                  ║
# ║            © 2026 ShadowGamerIND — All Rights Reserved              ║
# ║                                                                  ║
# ║   discord  ──  https://discord.gg/shadowgamerind                      ║
# ║   youtube  ──  https://youtube.com/@ShadowGamerIND                   ║
# ║   github   ──  https://github.com/ShadowGamerIND                        ║
# ║                                                                  ║
# ╚══════════════════════════════════════════════════════════════════╝

import os
from dotenv import load_dotenv

from .emoji import ARROWRED as EMOJI_ARROW, PREMIUM as EMOJI_LOGO

load_dotenv()

TOKEN      = os.environ.get("TOKEN")
BRAND_NAME = os.environ.get("brand_name", "Xypher™")
NAME       = BRAND_NAME
BotName    = BRAND_NAME
BOT_VERSION      = os.environ.get("BOT_VERSION", "v3.0B")
BOT_FULL_VERSION = f"Xypher {BOT_VERSION}"

server     = "https://discord.gg/hp3Z8GZeef"
serverLink = "https://discord.gg/hp3Z8GZeef"
SUPPORT_SERVER_URL = serverLink
INVITE_URL = "https://discord.com/oauth2/authorize?client_id=1569652832049832036&permissions=8&integration_type=0&scope=bot"
ch         = "https://discord.com/channels/699587669059174461/1271825678710476911"

CMD_WEBHOOK_URL = os.getenv("CMD_WEBHOOK_URL")

# ── Owner / Staff IDs ─────────────────────────────────────────────────────────
# Edit OWNER_IDS in .env — comma-separated, no spaces needed.
# Example:  OWNER_IDS = YOUR_DISCORD_USER_ID

def _parse_ids(env_key: str, defaults: list[int]) -> list[int]:
    raw = os.getenv(env_key, "").strip()
    if not raw:
        return defaults
    ids = [int(p.strip()) for p in raw.split(",") if p.strip().isdigit()]
    return ids or defaults

OWNER_IDS:     list[int] = _parse_ids("OWNER_IDS",     [])
OWNER_IDS_STR: list[str] = [str(i) for i in OWNER_IDS]

# Aliases kept for backwards compatibility with files that import these names
BOT_OWNER_IDS     = OWNER_IDS
BOT_OWNER_IDS_STR = OWNER_IDS_STR
STAFF_IDS         = OWNER_IDS
STAFF_IDS_STR     = OWNER_IDS_STR

# ── Premium System Configuration ──────────────────────────────────────────────
# Keep Premium output on the emoji catalog's single source of truth. The
# startup emoji sync can replace these IDs in utils/emoji.py when an app emoji
# is uploaded or repaired; importing here keeps Premium embeds in sync too.
BRAND_COLOR  = 0x5865F2
VERSION      = BOT_VERSION.lstrip("v")
SUPPORT_URL  = SUPPORT_SERVER_URL
LOG_CHANNEL_ID: int = int(os.getenv("PREMIUM_LOG_CHANNEL_ID", "0") or 0)
CODE_PEPPER: str = os.getenv("PREMIUM_CODE_PEPPER", "xypher-premium-pepper-v2")

# Free -> Premium feature limits: key -> (free_value, premium_value)
PERKS = {
    "ticket_panel_chars": (2000, 4000),
    "ticket_categories": (10, 25),
    "staff_pings": (3, 5),
    "ticket_channel_names": (False, True),
    "ticket_claim": (False, True),
    "ticket_close_dm": (False, True),
    "reminders_per_user": (5, 25),
    "reminder_days": (30, 365),
    "ai_requests_per_day": (100, 1000),
    "ai_bulk_members": (200, 2000),
    "review_chars": (525, 1050),
    "welcome_images": (False, True),
    "bot_profile": (False, True),
    "antinuke_advanced_controls": (False, True),
    "music_queue_size": (50, 250),
    "music_filters": (False, True),
    "music_playlists": (False, True),
}