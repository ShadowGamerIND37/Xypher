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

import yaml
import json
import os
from pathlib import Path

_BOT_ROOT = Path(__file__).resolve().parent.parent


def _resolve_bot_path(relative_path: str) -> Path:
    """Resolve a path relative to CWD first, falling back to bot/ directory."""
    cwd_path = Path(relative_path)
    if cwd_path.exists():
        return cwd_path
    return _BOT_ROOT / relative_path


# Config load
_config_path = _resolve_bot_path("config.yml")
with open(_config_path, "r", encoding="utf-8") as config_file:
    config = yaml.safe_load(config_file) or {}

## Language settings ##
valid_language_codes = []
lang_directory = str(_resolve_bot_path("lang"))

current_language_code = config.get("LANGUAGE", "en")

if os.path.isdir(lang_directory):
    for filename in os.listdir(lang_directory):
        if filename.startswith("lang.") and filename.endswith(".json") and os.path.isfile(
                os.path.join(lang_directory, filename)):
            language_code = filename.split(".")[1]
            valid_language_codes.append(language_code)


def load_current_language() -> dict:
    lang_file_path = os.path.join(
        lang_directory, f"lang.{current_language_code}.json")
    with open(lang_file_path, encoding="utf-8") as lang_file:
        current_language = json.load(lang_file)
    return current_language


# Instructions loader
def load_instructions() -> dict:
    instructions = {}
    instructions_dir = _resolve_bot_path("instructions")
    if not instructions_dir.is_dir():
        return instructions
    for file_name in os.listdir(instructions_dir):
        if file_name.endswith(".txt"):
            file_path = os.path.join(instructions_dir, file_name)
            with open(file_path, "r", encoding="utf-8") as file:
                file_content = file.read()
                variable_name = file_name.split(".")[0]
                instructions[variable_name] = file_content
    return instructions


def load_active_channels() -> dict:
    active_channels = {}
    channels_path = _resolve_bot_path("channels.json")
    if channels_path.exists():
        with open(channels_path, "r", encoding="utf-8") as f:
            active_channels = json.load(f)
    return active_channels
