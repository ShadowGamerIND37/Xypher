# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V5 — Built-In Media Generation Studio                ║
# ║   PNG Banners • Logos • Animated GIFs • Posters • AI Images      ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import colorsys
import hashlib
import io
import logging
import math
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote

import aiohttp
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..models import GeneratedAttachment

logger = logging.getLogger("xypher.ai_agent.media")

# ── Color Palettes (bg_top, bg_bottom, accent_primary, accent_secondary, text_color) ─

ColorRGB = Tuple[int, int, int]

THEMES: Dict[str, Tuple[ColorRGB, ColorRGB, ColorRGB, ColorRGB, ColorRGB]] = {
    "red": ((150, 14, 24), (72, 6, 14), (239, 68, 68), (251, 146, 60), (255, 255, 255)),
    "crimson": ((136, 12, 34), (48, 4, 18), (244, 63, 94), (253, 164, 175), (255, 255, 255)),
    "blue": ((15, 42, 110), (8, 18, 52), (59, 130, 246), (56, 189, 248), (255, 255, 255)),
    "ocean": ((12, 74, 110), (7, 25, 46), (6, 182, 212), (56, 189, 248), (255, 255, 255)),
    "cyber": ((15, 16, 42), (6, 8, 22), (34, 211, 238), (192, 132, 252), (248, 250, 252)),
    "neon": ((18, 10, 38), (7, 5, 20), (236, 72, 153), (34, 211, 238), (255, 255, 255)),
    "purple": ((66, 20, 128), (22, 8, 54), (168, 85, 247), (232, 121, 249), (255, 255, 255)),
    "blurple": ((49, 58, 150), (24, 28, 76), (88, 101, 242), (129, 140, 248), (255, 255, 255)),
    "green": ((14, 88, 52), (6, 36, 22), (16, 185, 129), (52, 211, 153), (255, 255, 255)),
    "emerald": ((6, 78, 59), (4, 32, 26), (16, 185, 129), (110, 231, 183), (255, 255, 255)),
    "matrix": ((4, 22, 10), (2, 10, 5), (34, 197, 94), (74, 222, 128), (236, 253, 245)),
    "gold": ((92, 62, 10), (36, 22, 4), (245, 158, 11), (253, 224, 71), (255, 255, 255)),
    "yellow": ((120, 82, 8), (52, 34, 4), (250, 204, 21), (254, 240, 138), (255, 255, 255)),
    "orange": ((146, 54, 12), (64, 20, 6), (249, 115, 22), (251, 191, 36), (255, 255, 255)),
    "sunset": ((134, 25, 78), (48, 16, 62), (249, 115, 22), (236, 72, 153), (255, 255, 255)),
    "pink": ((131, 24, 67), (56, 10, 32), (236, 72, 153), (244, 114, 182), (255, 255, 255)),
    "dark": ((24, 27, 38), (10, 12, 18), (99, 102, 241), (56, 189, 248), (248, 250, 252)),
    "black": ((18, 18, 22), (6, 6, 8), (148, 163, 184), (226, 232, 240), (255, 255, 255)),
    "white": ((248, 250, 252), (226, 232, 240), (79, 70, 229), (14, 165, 233), (15, 23, 42)),
    "light": ((241, 245, 249), (203, 213, 225), (59, 130, 246), (99, 102, 241), (15, 23, 42)),
    "teal": ((17, 94, 89), (7, 40, 40), (20, 184, 166), (45, 212, 191), (255, 255, 255)),
    "indigo": ((49, 46, 129), (21, 19, 62), (99, 102, 241), (165, 180, 252), (255, 255, 255)),
}

_FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]

_FONT_CANDIDATES_REGULAR = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
]

_FONT_CANDIDATES_MONO = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    "C:/Windows/Fonts/consolab.ttf",
]


@dataclass
class MediaGenerationResult:
    filename: str
    content: bytes
    content_type: str
    width: int
    height: int
    kind: str
    engine: str
    summary: str

    def to_attachment(self) -> GeneratedAttachment:
        return GeneratedAttachment(
            filename=self.filename,
            content=self.content,
            content_type=self.content_type,
            description=self.summary,
        )


def _slugify(name: str, default: str = "xypher_media") -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", (name or "").strip().lower()).strip("_")
    return clean[:42] or default


def _clamp_dim(val: int, low: int = 128, high: int = 1920) -> int:
    return max(low, min(high, int(val)))


def _parse_hex_color(raw: str) -> Optional[ColorRGB]:
    m = re.match(r"^#?([0-9a-fA-F]{6})$", (raw or "").strip())
    if not m:
        return None
    h = m.group(1)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _resolve_theme(color: Optional[str]) -> Tuple[ColorRGB, ColorRGB, ColorRGB, ColorRGB, ColorRGB]:
    if not color:
        return THEMES["cyber"]
    low = color.strip().lower()
    if low in THEMES:
        return THEMES[low]
    for name, palette in THEMES.items():
        if name in low:
            return palette
    rgb = _parse_hex_color(low)
    if rgb is not None:
        r, g, b = rgb
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        dark = (max(0, int(r * 0.42)), max(0, int(g * 0.42)), max(0, int(b * 0.42)))
        bright = (min(255, int(r * 1.25 + 25)), min(255, int(g * 1.25 + 25)), min(255, int(b * 1.25 + 25)))
        accent2 = (min(255, int(b * 0.6 + 120)), min(255, int(r * 0.5 + 110)), min(255, int(g * 0.6 + 120)))
        txt = (15, 23, 42) if lum > 185 else (255, 255, 255)
        return (rgb, dark, bright, accent2, txt)
    return THEMES["cyber"]


def _load_font(size: int, style: str = "bold") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        _FONT_CANDIDATES_MONO if style == "mono"
        else (_FONT_CANDIDATES_REGULAR if style == "regular" else _FONT_CANDIDATES_BOLD)
    )
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size=max(10, int(size)))
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=max(10, int(size)))
    except TypeError:
        return ImageFont.load_default()


def _fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    start_size: int,
    min_size: int = 18,
    style: str = "bold",
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    size = start_size
    while size >= min_size:
        font = _load_font(size, style=style)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font
        size -= max(2, int((size - min_size) * 0.18) or 2)
    return _load_font(min_size, style=style)


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
    max_lines: int = 3,
) -> List[str]:
    words = (text or "").split()
    if not words:
        return [""]
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        bbox = draw.textbbox((0, 0), test, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            cur = test
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    lines.append(cur)
    return lines[:max_lines]


def _make_gradient(width: int, height: int, c1: ColorRGB, c2: ColorRGB, diagonal: bool = True) -> Image.Image:
    """Fast gradient generator using a compact ramp resized with smooth bicubic interpolation."""
    gw, gh = 64, 64
    small = Image.new("RGB", (gw, gh))
    px = small.load()
    for y in range(gh):
        fy = y / max(1, gh - 1)
        for x in range(gw):
            fx = x / max(1, gw - 1)
            t = (fx * 0.35 + fy * 0.65) if diagonal else fy
            r = int(c1[0] + (c2[0] - c1[0]) * t)
            g = int(c1[1] + (c2[1] - c1[1]) * t)
            b = int(c1[2] + (c2[2] - c1[2]) * t)
            px[x, y] = (r, g, b)
    return small.resize((width, height), Image.Resampling.BICUBIC)


def _add_glow_orb(
    base: Image.Image,
    center: Tuple[int, int],
    radius: int,
    color: ColorRGB,
    alpha: int = 95,
) -> None:
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    cx, cy = center
    odraw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(*color, alpha))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=max(12, radius // 2)))
    base.alpha_composite(overlay)


def _draw_subtle_grid(img: Image.Image, color: ColorRGB, step: int = 48, alpha: int = 22) -> None:
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    w, h = img.size
    rgba = (*color, alpha)
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=rgba, width=1)
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=rgba, width=1)
    img.alpha_composite(overlay)


# ── 1. Banner Generator (PNG) ────────────────────────────────────────

def _render_banner_sync(
    title: str,
    subtitle: str = "",
    color: str = "cyber",
    width: int = 960,
    height: int = 540,
    badge: str = "",
    style: str = "modern",
) -> MediaGenerationResult:
    w = _clamp_dim(width, 320, 1920)
    h = _clamp_dim(height, 160, 1080)
    c1, c2, accent1, accent2, txt_color = _resolve_theme(color)

    img = _make_gradient(w, h, c1, c2, diagonal=True).convert("RGBA")

    # Ambient light orbs & subtle studio grid
    _add_glow_orb(img, (int(w * 0.16), int(h * 0.22)), int(min(w, h) * 0.42), accent1, alpha=90)
    _add_glow_orb(img, (int(w * 0.86), int(h * 0.80)), int(min(w, h) * 0.45), accent2, alpha=75)
    if style != "minimal":
        _draw_subtle_grid(img, (255, 255, 255), step=max(36, w // 22), alpha=18)

    # Glass inner frame with crisp accent border
    pad = max(18, int(min(w, h) * 0.055))
    frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fdraw = ImageDraw.Draw(frame)
    fdraw.rounded_rectangle(
        (pad, pad, w - pad, h - pad),
        radius=max(16, int(min(w, h) * 0.045)),
        fill=(0, 0, 0, 48) if txt_color == (255, 255, 255) else (255, 255, 255, 90),
        outline=(*accent1, 185),
        width=max(2, w // 320),
    )
    # Top accent light bar
    bar_w = int(w * 0.28)
    fdraw.rounded_rectangle(
        ((w - bar_w) // 2, pad - 2, (w + bar_w) // 2, pad + max(4, h // 90)),
        radius=4,
        fill=(*accent2, 235),
    )
    img.alpha_composite(frame)

    draw = ImageDraw.Draw(img)
    safe_title = (title or "Xypher").strip()[:80]
    safe_sub = (subtitle or "").strip()[:120]
    safe_badge = (badge or "").strip()[:32]

    max_txt_w = w - pad * 3
    title_font = _fit_font(draw, safe_title, max_txt_w, start_size=int(min(w, h) * 0.22), min_size=24)
    title_lines = _wrap_text(draw, safe_title, title_font, max_txt_w, max_lines=2)

    sub_font = _fit_font(draw, safe_sub, max_txt_w, start_size=int(min(w, h) * 0.065), min_size=16, style="regular") if safe_sub else None

    # Measure total vertical block to center cleanly
    line_heights = []
    for ln in title_lines:
        bb = draw.textbbox((0, 0), ln, font=title_font)
        line_heights.append(bb[3] - bb[1])
    title_gap = max(8, int(min(w, h) * 0.02))
    total_h = sum(line_heights) + title_gap * max(0, len(line_heights) - 1)

    badge_h = 0
    if safe_badge:
        badge_font = _load_font(max(14, int(min(w, h) * 0.042)), style="bold")
        bbb = draw.textbbox((0, 0), safe_badge.upper(), font=badge_font)
        badge_h = (bbb[3] - bbb[1]) + 18
        total_h += badge_h + 18

    sub_h = 0
    if safe_sub and sub_font:
        sbb = draw.textbbox((0, 0), safe_sub, font=sub_font)
        sub_h = sbb[3] - sbb[1]
        total_h += sub_h + 22

    y_cur = (h - total_h) // 2

    # Optional pill badge above title
    if safe_badge:
        badge_txt = safe_badge.upper()
        badge_font = _load_font(max(14, int(min(w, h) * 0.042)), style="bold")
        bbb = draw.textbbox((0, 0), badge_txt, font=badge_font)
        bw = (bbb[2] - bbb[0]) + 34
        bh = (bbb[3] - bbb[1]) + 16
        bx0 = (w - bw) // 2
        draw.rounded_rectangle(
            (bx0, y_cur, bx0 + bw, y_cur + bh),
            radius=bh // 2,
            fill=(*accent1, 215),
        )
        draw.text(
            (w // 2, y_cur + bh // 2),
            badge_txt,
            font=badge_font,
            fill=(255, 255, 255, 255),
            anchor="mm",
        )
        y_cur += bh + 18

    # Centered title with crisp drop shadow
    for idx, ln in enumerate(title_lines):
        lh = line_heights[idx]
        cy = y_cur + lh // 2
        shadow_off = max(3, int(min(w, h) * 0.008))
        draw.text((w // 2 + shadow_off, cy + shadow_off), ln, font=title_font, fill=(0, 0, 0, 145), anchor="mm")
        draw.text((w // 2, cy), ln, font=title_font, fill=(*txt_color, 255), anchor="mm")
        y_cur += lh + title_gap

    # Optional subtitle below title
    if safe_sub and sub_font:
        y_cur += 14
        sub_fill = (226, 232, 240, 235) if txt_color == (255, 255, 255) else (51, 65, 85, 235)
        draw.text((w // 2, y_cur + sub_h // 2), safe_sub, font=sub_font, fill=sub_fill, anchor="mm")

    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG", optimize=True)
    raw = out.getvalue()
    fname = f"banner_{_slugify(safe_title, 'custom')}.png"
    return MediaGenerationResult(
        filename=fname,
        content=raw,
        content_type="image/png",
        width=w,
        height=h,
        kind="banner",
        engine="Xypher Media Studio",
        summary=f"Generated {w}×{h} `{color}` PNG banner (`{fname}`, {len(raw) / 1024:.1f} KB).",
    )


# ── 2. Logo Generator (PNG) ──────────────────────────────────────────

def _polygon_points(cx: int, cy: int, radius: float, sides: int, rotation_deg: float = -90.0) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for i in range(sides):
        angle = math.radians(rotation_deg + (360.0 / sides) * i)
        pts.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return pts


def _render_logo_sync(
    brand: str,
    tagline: str = "",
    color: str = "cyber",
    shape: str = "hexagon",
    size: int = 512,
    transparent: bool = False,
) -> MediaGenerationResult:
    s = _clamp_dim(size, 256, 1024)
    c1, c2, accent1, accent2, txt_color = _resolve_theme(color)

    if transparent:
        img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    else:
        img = _make_gradient(s, s, c1, c2, diagonal=True).convert("RGBA")
        _add_glow_orb(img, (s // 2, s // 2), int(s * 0.42), accent1, alpha=110)

    cx, cy = s // 2, int(s * (0.45 if tagline else 0.50))
    rad = int(s * 0.36)

    # Outer glowing emblem
    emblem = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    edraw = ImageDraw.Draw(emblem)
    sh = (shape or "hexagon").strip().lower()

    if sh == "circle" or sh == "ring":
        edraw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(*c2, 230), outline=(*accent1, 255), width=max(6, s // 55))
        r2 = int(rad * 0.87)
        edraw.ellipse((cx - r2, cy - r2, cx + r2, cy + r2), outline=(*accent2, 180), width=max(2, s // 140))
    elif sh == "diamond":
        pts = _polygon_points(cx, cy, rad, 4, rotation_deg=-90)
        edraw.polygon(pts, fill=(*c2, 235), outline=(*accent1, 255))
        edraw.line(pts + [pts[0]], fill=(*accent1, 255), width=max(6, s // 60), joint="curve")
    elif sh == "shield":
        pts = [
            (cx, cy - rad),
            (cx + int(rad * 0.85), cy - int(rad * 0.65)),
            (cx + int(rad * 0.72), cy + int(rad * 0.35)),
            (cx, cy + rad),
            (cx - int(rad * 0.72), cy + int(rad * 0.35)),
            (cx - int(rad * 0.85), cy - int(rad * 0.65)),
        ]
        edraw.polygon(pts, fill=(*c2, 235))
        edraw.line(pts + [pts[0]], fill=(*accent1, 255), width=max(6, s // 58), joint="curve")
    elif sh == "star":
        pts = []
        for i in range(10):
            r_cur = rad if i % 2 == 0 else rad * 0.52
            ang = math.radians(-90 + i * 36)
            pts.append((cx + r_cur * math.cos(ang), cy + r_cur * math.sin(ang)))
        edraw.polygon(pts, fill=(*c2, 235))
        edraw.line(pts + [pts[0]], fill=(*accent1, 255), width=max(5, s // 68), joint="curve")
    else:
        # Default: sleek hexagon
        pts = _polygon_points(cx, cy, rad, 6, rotation_deg=-30)
        edraw.polygon(pts, fill=(*c2, 235))
        edraw.line(pts + [pts[0]], fill=(*accent1, 255), width=max(6, s // 55), joint="curve")
        inner_pts = _polygon_points(cx, cy, rad * 0.86, 6, rotation_deg=-30)
        edraw.line(inner_pts + [inner_pts[0]], fill=(*accent2, 165), width=max(2, s // 150))

    # Subtle outer glow around emblem
    glow = emblem.filter(ImageFilter.GaussianBlur(radius=max(6, s // 42)))
    img.alpha_composite(glow)
    img.alpha_composite(emblem)

    draw = ImageDraw.Draw(img)
    clean_brand = (brand or "X").strip()[:28]
    # Short brand names (<= 6 chars) display full inside emblem; longer names show crisp monogram + full brand below
    if len(clean_brand) <= 6:
        center_text = clean_brand.upper()
        bottom_label = tagline.strip()[:40]
    else:
        words = [w for w in re.split(r"\s+", clean_brand) if w]
        center_text = "".join(w[0].upper() for w in words[:3]) if len(words) >= 2 else clean_brand[:2].upper()
        bottom_label = clean_brand if not tagline else f"{clean_brand} • {tagline.strip()}"

    font_main = _fit_font(draw, center_text, int(rad * 1.35), start_size=int(s * 0.24), min_size=26)
    draw.text((cx + 3, cy + 4), center_text, font=font_main, fill=(0, 0, 0, 150), anchor="mm")
    draw.text((cx, cy), center_text, font=font_main, fill=(*txt_color, 255), anchor="mm")

    if bottom_label:
        bfont = _fit_font(draw, bottom_label[:48], int(s * 0.84), start_size=int(s * 0.068), min_size=16)
        by = min(s - int(s * 0.08), cy + rad + int(s * 0.085))
        draw.text((cx, by), bottom_label[:48], font=bfont, fill=(*txt_color, 240), anchor="mm")

    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    raw = out.getvalue()
    fname = f"logo_{_slugify(clean_brand, 'brand')}.png"
    return MediaGenerationResult(
        filename=fname,
        content=raw,
        content_type="image/png",
        width=s,
        height=s,
        kind="logo",
        engine="Xypher Media Studio",
        summary=f"Generated {s}×{s} `{sh}` `{color}` PNG logo for `{clean_brand}` (`{fname}`, {len(raw) / 1024:.1f} KB).",
    )


# ── 3. Animated GIF Generator (Looping Multi-Frame .gif) ─────────────

def _render_gif_sync(
    text: str,
    subtitle: str = "",
    style: str = "neon_pulse",
    color: str = "cyber",
    width: int = 640,
    height: int = 280,
    frames_count: int = 18,
) -> MediaGenerationResult:
    w = _clamp_dim(width, 240, 960)
    h = _clamp_dim(height, 140, 540)
    n_frames = max(8, min(28, int(frames_count)))
    c1, c2, accent1, accent2, txt_color = _resolve_theme(color)
    st = (style or "neon_pulse").strip().lower()
    safe_text = (text or "XYPHER").strip()[:60]
    safe_sub = (subtitle or "").strip()[:80]

    base_bg = _make_gradient(w, h, c1, c2, diagonal=True).convert("RGBA")
    dummy_draw = ImageDraw.Draw(base_bg)
    title_font = _fit_font(dummy_draw, safe_text, int(w * 0.80), start_size=int(min(w, h) * 0.28), min_size=20, style="mono" if st in ("typing", "matrix") else "bold")
    sub_font = _fit_font(dummy_draw, safe_sub, int(w * 0.80), start_size=int(min(w, h) * 0.085), min_size=13, style="regular") if safe_sub else None

    frames: List[Image.Image] = []
    seed_int = int(hashlib.sha256(safe_text.encode("utf-8")).hexdigest()[:8], 16)

    for f in range(n_frames):
        phase = (f / n_frames) * 2.0 * math.pi
        if st == "rainbow":
            hue1 = (f / n_frames) % 1.0
            hue2 = (hue1 + 0.18) % 1.0
            rc1 = tuple(int(v * 255) for v in colorsys.hsv_to_rgb(hue1, 0.78, 0.62))
            rc2 = tuple(int(v * 255) for v in colorsys.hsv_to_rgb(hue2, 0.82, 0.32))
            frame = _make_gradient(w, h, rc1, rc2, diagonal=True).convert("RGBA")
            acc = tuple(int(v * 255) for v in colorsys.hsv_to_rgb((hue1 + 0.5) % 1.0, 0.7, 1.0))
        else:
            frame = base_bg.copy()
            acc = accent1

        draw = ImageDraw.Draw(frame)

        if st == "wave":
            # Flowing multi-ribbon sine waves
            for ribbon in range(3):
                pts = []
                amp = h * (0.09 + 0.03 * ribbon)
                y_base = h * (0.30 + 0.22 * ribbon)
                for x in range(0, w + 16, 16):
                    y = y_base + amp * math.sin((x / w) * 3.5 * math.pi + phase + ribbon * 1.4)
                    pts.append((x, y))
                col = accent1 if ribbon % 2 == 0 else accent2
                draw.line(pts, fill=(*col, 145), width=max(2, h // 75))

        elif st == "matrix":
            # Digital green/accent rain columns
            mfont = _load_font(max(12, h // 18), style="mono")
            chars = "01XYPHR#$%79"
            cols = max(14, w // 26)
            for c_idx in range(cols):
                cx_pos = int((c_idx + 0.5) * (w / cols))
                speed = 1 + ((seed_int + c_idx * 7) % 3)
                head_y = ((f * speed * 26) + (c_idx * 47)) % (h + 90) - 45
                for step_i in range(6):
                    cy_pos = head_y - step_i * 18
                    if 0 <= cy_pos <= h:
                        ch = chars[(seed_int + c_idx + f + step_i) % len(chars)]
                        alpha = max(35, 220 - step_i * 35)
                        draw.text((cx_pos, cy_pos), ch, font=mfont, fill=(*accent2, alpha))

        elif st == "sparkle":
            # Twinkling starfield + glowing orbs
            for i in range(22):
                sx = ((seed_int * (i + 3) * 37) % max(1, w - 30)) + 15
                sy = ((seed_int * (i + 7) * 53) % max(1, h - 30)) + 15
                pulse = 0.5 + 0.5 * math.sin(phase + i * 0.9)
                r_star = max(2, int(2 + 6 * pulse))
                col = accent2 if i % 2 == 0 else (255, 255, 255)
                draw.line([(sx - r_star, sy), (sx + r_star, sy)], fill=(*col, int(90 + 165 * pulse)), width=2)
                draw.line([(sx, sy - r_star), (sx, sy + r_star)], fill=(*col, int(90 + 165 * pulse)), width=2)

        else:
            # neon_pulse / typing / rainbow: glowing pulsing frame + sweeping sheen beam
            pulse = 0.5 + 0.5 * math.sin(phase)
            pad = max(12, min(w, h) // 16)
            border_alpha = int(120 + 135 * pulse)
            draw.rounded_rectangle(
                (pad, pad, w - pad, h - pad),
                radius=18,
                fill=(0, 0, 0, 52),
                outline=(*acc, border_alpha),
                width=max(2, int(2 + 3 * pulse)),
            )
            # Sweeping diagonal light highlight
            sweep_x = int(((f / n_frames) * (w + 180)) - 90)
            sheen = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            sdraw = ImageDraw.Draw(sheen)
            sdraw.polygon(
                [(sweep_x, 0), (sweep_x + 56, 0), (sweep_x - 36, h), (sweep_x - 92, h)],
                fill=(255, 255, 255, 34),
            )
            frame.alpha_composite(sheen)

        # Text rendering (typing reveals characters progressively; others pulse smoothly)
        if st == "typing":
            chars_shown = max(1, int(math.ceil(((f + 1) / max(1, n_frames - 4)) * len(safe_text))))
            shown = safe_text[: min(len(safe_text), chars_shown)]
            cursor = "_" if f % 2 == 0 else " "
            display_txt = f"> {shown}{cursor}"
        else:
            display_txt = safe_text

        cy = int(h * (0.44 if safe_sub else 0.50))
        # Subtle bounce/glow on text
        dy = int(round(math.sin(phase) * (3 if st in ("wave", "rainbow") else 0)))
        draw.text((w // 2 + 3, cy + dy + 3), display_txt, font=title_font, fill=(0, 0, 0, 165), anchor="mm")
        draw.text((w // 2, cy + dy), display_txt, font=title_font, fill=(*txt_color, 255), anchor="mm")

        if safe_sub and sub_font:
            draw.text((w // 2, int(h * 0.72)), safe_sub, font=sub_font, fill=(226, 232, 240, 230), anchor="mm")

        frames.append(frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=128))

    out = io.BytesIO()
    frames[0].save(
        out,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=85,
        loop=0,
        optimize=True,
    )
    raw = out.getvalue()
    fname = f"animated_{_slugify(safe_text, 'xypher')}.gif"
    return MediaGenerationResult(
        filename=fname,
        content=raw,
        content_type="image/gif",
        width=w,
        height=h,
        kind="gif",
        engine="Xypher Media Studio",
        summary=f"Generated {w}×{h} looping animated GIF (`{st}`, `{n_frames}` frames, `{fname}`, {len(raw) / 1024:.1f} KB).",
    )


# ── 4. Universal Image Generator (Remote AI Diffusion + Instant Studio Fallback) ─

async def _try_remote_ai_image(prompt: str, width: int, height: int) -> Optional[Tuple[bytes, str]]:
    """
    Attempt optional remote AI image generation when configured or reachable:
    1) OpenAI Images API (if OPENAI_API_KEY is set)
    2) HuggingFace Inference API (if HUGGINGFACE_API_KEY is set)
    3) Pollinations free text-to-image endpoint (if network permits)
    Returns (png_bytes, engine_name) or None on any failure.
    """
    timeout = aiohttp.ClientTimeout(total=22.0)

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key:
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    "https://api.openai.com/v1/images/generations",
                    headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
                    json={"model": "gpt-image-1", "prompt": prompt[:900], "size": "1024x1024"},
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        b64 = (data.get("data") or [{}])[0].get("b64_json")
                        if b64:
                            import base64
                            return base64.b64decode(b64), "OpenAI Image"
        except Exception as exc:
            logger.debug("OpenAI image backend skipped: %s", exc)

    hf_key = os.getenv("HUGGINGFACE_API_KEY", "").strip()
    if hf_key:
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    "https://api-inference.huggingface.co/models/black-forest-labs/FLUX.1-schnell",
                    headers={"Authorization": f"Bearer {hf_key}", "Content-Type": "application/json"},
                    json={"inputs": prompt[:600]},
                ) as resp:
                    if resp.status == 200 and resp.content_type.startswith("image/"):
                        raw = await resp.read()
                        if len(raw) > 2048:
                            return raw, "FLUX.1-schnell"
        except Exception as exc:
            logger.debug("HuggingFace image backend skipped: %s", exc)

    # Free Pollinations endpoint (works on live host deployments with outbound internet)
    try:
        encoded = quote(prompt[:400], safe="")
        url = f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&nologo=true"
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=18.0)) as session:
            async with session.get(url) as resp:
                if resp.status == 200 and resp.content_type.startswith("image/"):
                    raw = await resp.read()
                    if len(raw) > 2048:
                        return raw, "Pollinations AI"
    except Exception as exc:
        logger.debug("Pollinations image backend unavailable: %s", exc)

    return None


def _detect_color_in_prompt(prompt: str) -> str:
    low = (prompt or "").lower()
    hex_m = re.search(r"#[0-9a-f]{6}\b", low)
    if hex_m:
        return hex_m.group(0)
    for name in THEMES:
        if re.search(rf"\b{re.escape(name)}\b", low):
            return name
    return "cyber"


def _extract_quoted_text(prompt: str) -> Optional[str]:
    m = re.search(r'["\']([^"\']{1,60})["\']', prompt or "")
    return m.group(1).strip() if m else None


# ── Public Async Studio API ──────────────────────────────────────────

async def generate_banner(
    title: str,
    subtitle: str = "",
    color: str = "cyber",
    width: int = 960,
    height: int = 540,
    badge: str = "",
    style: str = "modern",
) -> MediaGenerationResult:
    return await asyncio.to_thread(_render_banner_sync, title, subtitle, color, width, height, badge, style)


async def generate_logo(
    brand: str,
    tagline: str = "",
    color: str = "cyber",
    shape: str = "hexagon",
    size: int = 512,
    transparent: bool = False,
) -> MediaGenerationResult:
    return await asyncio.to_thread(_render_logo_sync, brand, tagline, color, shape, size, transparent)


async def generate_gif(
    text: str,
    subtitle: str = "",
    style: str = "neon_pulse",
    color: str = "cyber",
    width: int = 640,
    height: int = 280,
    frames: int = 18,
) -> MediaGenerationResult:
    return await asyncio.to_thread(_render_gif_sync, text, subtitle, style, color, width, height, frames)


async def generate_image(
    prompt: str,
    *,
    width: int = 960,
    height: int = 540,
    color: Optional[str] = None,
    prefer_ai: bool = True,
) -> MediaGenerationResult:
    """
    Universal image generator:
    - Detects graphic design prompts (banner/logo/card/text) or uses remote AI diffusion for scenes,
      with automatic zero-failure Pillow Studio fallback so a real PNG is ALWAYS produced.
    """
    w = _clamp_dim(width, 256, 1280)
    h = _clamp_dim(height, 256, 1280)
    low = (prompt or "").lower()

    # If the prompt explicitly describes a text banner/card/poster, studio typography is far cleaner than diffusion!
    is_text_graphic = bool(
        re.search(r"\b(banner|poster|card|thumbnail|badge|header|cover|with\s+the\s+text|centered)\b", low)
        and _extract_quoted_text(prompt)
    )

    if prefer_ai and not is_text_graphic:
        remote = await _try_remote_ai_image(prompt, w, h)
        if remote is not None:
            raw_bytes, engine = remote
            fname = f"image_{_slugify(prompt[:32], 'ai_art')}.png"
            return MediaGenerationResult(
                filename=fname,
                content=raw_bytes,
                content_type="image/png",
                width=w,
                height=h,
                kind="image",
                engine=engine,
                summary=f"Generated AI image with {engine} (`{fname}`, {len(raw_bytes) / 1024:.1f} KB).",
            )

    # Zero-failure local Pillow Studio render
    chosen_color = color or _detect_color_in_prompt(prompt)
    quoted = _extract_quoted_text(prompt)
    title = quoted or (prompt.strip()[:48] or "Xypher Visual")
    subtitle = "" if quoted else "Generated by Xypher Media Studio"
    return await generate_banner(
        title=title,
        subtitle=subtitle,
        color=chosen_color,
        width=w,
        height=h,
        badge="XYPHER STUDIO" if not quoted else "",
    )
