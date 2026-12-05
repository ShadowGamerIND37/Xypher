# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Custom Emoji Bridge (bot/utils/emoji.py)  ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any


def _load_emoji_module() -> Any:
    """
    Load bot/utils/emoji.py directly without triggering bot/utils/__init__.py
    side effects, while reusing utils.emoji when already imported by the bot.
    """
    existing = sys.modules.get("utils.emoji")
    if existing is not None:
        return existing

    emoji_path = Path(__file__).resolve().parent.parent / "utils" / "emoji.py"
    if emoji_path.is_file():
        spec = importlib.util.spec_from_file_location("xypher_emoji_bridge", str(emoji_path))
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    return None


_mod = _load_emoji_module()


def _get(name: str, fallback: str) -> str:
    return getattr(_mod, name, fallback) if _mod is not None else fallback


TICK = _get("TICK", "<:ztick:1448951767990796298>")
CROSS = _get("CROSS", "<:zcross:1448951756372443296>")
ERROR = _get("ERROR", "<:error:1397218903389044776>")
DENIED = _get("DENIED", "<:Denied:1294218790082711553>")
WARNING = _get("WARNING", "<:warning:1448951779353038949>")
ZWARNING = _get("ZWARNING", "<:zwarning:1448949627712966717>")
ZSAFE = _get("ZSAFE", "<:zSafe:1448951403434479626>")
ZAI = _get("ZAI", "<:zai:1448949821611446302>")
ZBOT = _get("ZBOT", "<:zbot:1448951393216888905>")
THUNDER = _get("THUNDER", "<:xypherthunder:1448949415200034907>")
SKIP = _get("SKIP", "<:skip:1329359900563996754>")
INDEX = _get("INDEX", "<:index:1448951296370544790>")
REWIND_ALT1 = _get("REWIND_ALT1", "<:rewind:1500793294865563658>")
SYSTEM = _get("SYSTEM", "<:xypher_system:1448949359159939143>")
ZSETTINGS = _get("ZSETTINGS", "<:zsettings:1448951745706459206>")
ZWRENCH = _get("ZWRENCH", "<:zwrench:1448951382597177495>")
ZMODULE = _get("ZMODULE", "<:zmodule:1448951340716785744>")
TIME = _get("TIME", "<:xypher_time:1448949493012889610>")
ENABLE = _get("ENABLE", "<:Enable:1448949527846322296>")
DISABLE = _get("DISABLE", "<:Disable:1448949515787964417>")
DELETE_ALT1 = _get("DELETE_ALT1", "<:delete:1448966413242073088>")
ARROWRED = _get("ARROWRED", "<a:ArrowRed:1448951520077811806>")
ZARROW = _get("ZARROW", "<a:ArrowRed:1448951520077811806>")
INFO = _get("INFO", "<:info:1374723970376405113>")
CHANNEL = _get("CHANNEL", "<:channel:1448951734096625727>")
ZHUMAN = _get("ZHUMAN", "<:zHuman:1448951509235531869>")
XYPHERLINKS = _get("XYPHERLINKS", "<:xypherlinks:1448949436939239495>")
MESSAGE = _get("MESSAGE", "<:zmsg:1448964399166394483>")
SWORD = _get("SWORD", "<:zsowrd:1448951362238021682>")
ZBAN = _get("ZBAN", "<:zban:1448951424665784373>")
MUTE = _get("MUTE", "<:zmute:1448951435478700072>")
ZROCKET = _get("ZROCKET", "<:zrocket:1448951445989888010>")
CODEBASE = _get("CODEBASE", "<:codebase:1448951697853386826>")
XYPHER_SEARCH = _get("XYPHER_SEARCH", "<:xypher_search:1448949381436014662>")
ZPEOPLE = _get("ZPEOPLE", "<:zpeople:1448951456861519962>")
STAR = _get("STAR", "<:starr:1448951307707748395>")
LOCK = _get("LOCK", "<:lock:1448949549455511685>")
UNLOCK = _get("UNLOCK", "<:unlock:1448949560457171070>")
PIN = _get("PIN", "<:zpin:1448949810462855249>")
ZTADA = _get("ZTADA", "<:ztada:1448951329664925717>")
ZPLUS = _get("ZPLUS", "<:zplus:1448951790463615038>")
ZBACK = _get("ZBACK", "<:zback:1448949305229443124>")
LOADING = _get("LOADING", "<a:loading:1448949539246444606>")
