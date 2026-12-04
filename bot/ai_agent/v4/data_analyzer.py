# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V4 — Statistical Data Analysis & PNG Chart Engine    ║
# ║   CSV • TSV • JSON • Profiling • Outliers • Correlations • PNG   ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import csv
import io
import json
import math
import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

from ..models import GeneratedAttachment
from ..provider import LLMProvider
from ..security import redact_secrets

# Modern dark-mode palette matching Xypher Discord embeds
_BG_COLOR = (15, 23, 42)         # #0F172A
_PANEL_COLOR = (30, 41, 59)      # #1E293B
_GRID_COLOR = (51, 65, 85)       # #334155
_TEXT_PRIMARY = (248, 250, 252)  # #F8FAFC
_TEXT_MUTED = (148, 163, 184)    # #94A3B8
_ACCENT_BARS = [
    (88, 101, 242),   # Discord Blurple
    (16, 185, 129),   # Emerald
    (56, 189, 248),   # Sky
    (245, 158, 11),   # Amber
    (236, 72, 153),   # Pink
    (168, 85, 247),   # Purple
    (239, 68, 68),    # Red
    (20, 184, 166),   # Teal
]


@dataclass
class ColumnProfile:
    name: str
    inferred_type: str  # numeric | categorical | boolean | empty
    non_null_count: int
    missing_count: int
    missing_pct: float
    unique_count: int
    # Numeric stats
    mean: Optional[float] = None
    median: Optional[float] = None
    stdev: Optional[float] = None
    min_val: Optional[float] = None
    q1: Optional[float] = None
    q3: Optional[float] = None
    max_val: Optional[float] = None
    total_sum: Optional[float] = None
    outlier_count: int = 0
    # Categorical stats
    top_values: List[Tuple[str, int]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "name": self.name,
            "type": self.inferred_type,
            "non_null": self.non_null_count,
            "missing": self.missing_count,
            "missing_pct": self.missing_pct,
            "unique": self.unique_count,
        }
        if self.inferred_type == "numeric":
            out.update(
                {
                    "mean": self.mean,
                    "median": self.median,
                    "stdev": self.stdev,
                    "min": self.min_val,
                    "q1": self.q1,
                    "q3": self.q3,
                    "max": self.max_val,
                    "sum": self.total_sum,
                    "outliers_iqr": self.outlier_count,
                }
            )
        elif self.top_values:
            out["top_values"] = [{"value": k, "count": v} for k, v in self.top_values]
        return out


@dataclass
class DataAnalysisResult:
    success: bool
    source_name: str
    row_count: int = 0
    column_count: int = 0
    duplicate_rows: int = 0
    columns: List[ColumnProfile] = field(default_factory=list)
    correlations: List[Dict[str, Any]] = field(default_factory=list)
    group_summary: List[Dict[str, Any]] = field(default_factory=list)
    summary_markdown: str = ""
    ai_insights: str = ""
    attachments: List[GeneratedAttachment] = field(default_factory=list)
    error: Optional[str] = None


def _try_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    text = str(val).strip()
    if not text or text.lower() in ("null", "none", "na", "n/a", "nan", "-"):
        return None
    # Strip common currency/comma/percent decorations
    cleaned = text.replace(",", "").replace("$", "").replace("€", "").replace("£", "").replace("₹", "").rstrip("%").strip()
    try:
        f = float(cleaned)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except ValueError:
        return None


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    text = str(val).strip().lower()
    return text in ("", "null", "none", "na", "n/a", "nan")


def _quantile(sorted_vals: Sequence[float], p: float) -> float:
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n == 1:
        return sorted_vals[0]
    pos = (n - 1) * p
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    mx = statistics.fmean(xs)
    my = statistics.fmean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0 or dy == 0:
        return None
    return max(-1.0, min(1.0, num / (dx * dy)))


def parse_tabular_data(raw_text: str, filename: str = "dataset.csv", max_rows: int = 25000) -> Tuple[List[str], List[Dict[str, Any]]]:
    """
    Parse CSV, TSV, JSON (list of objects or dict of equal-length lists),
    or simple `label: value` lines into (columns, rows).
    """
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Dataset is empty.")

    lower_name = (filename or "").lower()

    # 1) Try JSON if extension is .json or text starts with [ / {
    if lower_name.endswith(".json") or text[0] in "[{":
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
                rows = [dict(r) for r in parsed[:max_rows] if isinstance(r, dict)]
                cols: List[str] = []
                for r in rows[:200]:
                    for k in r.keys():
                        ks = str(k)
                        if ks not in cols:
                            cols.append(ks)
                return cols, rows
            if isinstance(parsed, dict):
                # Check if dict wraps a list under a key (e.g. {"data": [...]})
                for v in parsed.values():
                    if isinstance(v, list) and v and isinstance(v[0], dict):
                        rows = [dict(r) for r in v[:max_rows] if isinstance(r, dict)]
                        cols = list(dict.fromkeys(str(k) for r in rows[:200] for k in r.keys()))
                        return cols, rows
                # Dict of equal-length lists -> columnar table
                if parsed and all(isinstance(v, list) for v in parsed.values()):
                    cols = [str(k) for k in parsed.keys()]
                    n = min(max_rows, max((len(v) for v in parsed.values()), default=0))
                    rows = [
                        {c: (parsed[c][i] if i < len(parsed[c]) else None) for c in cols}
                        for i in range(n)
                    ]
                    return cols, rows
                # Simple key -> scalar dict -> 2-column table
                rows = [{"key": str(k), "value": v} for k, v in list(parsed.items())[:max_rows]]
                return ["key", "value"], rows
        except json.JSONDecodeError:
            if lower_name.endswith(".json"):
                raise ValueError("Invalid JSON dataset.")

    # 2) CSV / TSV parsing
    delimiter = "\t" if (lower_name.endswith(".tsv") or ("\t" in text.splitlines()[0] and "," not in text.splitlines()[0])) else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if reader.fieldnames and len(reader.fieldnames) >= 2:
        cols = [str(c).strip() for c in reader.fieldnames if c is not None]
        rows = []
        for idx, row in enumerate(reader):
            if idx >= max_rows:
                break
            rows.append({c: row.get(c) for c in cols})
        if rows:
            return cols, rows

    # 3) Fallback: `label: value` lines (e.g. inline pasted metrics)
    kv_rows: List[Dict[str, Any]] = []
    for line in text.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            k, v = k.strip(), v.strip()
            if k and v:
                kv_rows.append({"label": k, "value": v})
    if kv_rows:
        return ["label", "value"], kv_rows

    # 4) Fallback: single-column numeric list
    nums = [_try_float(tok) for tok in text.replace("\n", ",").split(",") if tok.strip()]
    clean_nums = [n for n in nums if n is not None]
    if clean_nums:
        return ["index", "value"], [{"index": i + 1, "value": v} for i, v in enumerate(clean_nums[:max_rows])]

    raise ValueError("Could not parse dataset. Provide valid CSV, TSV, JSON array, or `label: value` data.")


# ── Pillow Dark-Mode PNG Chart Renderer ────────────────────────────

def _load_font(size: int = 16) -> ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def _fmt_num(val: float) -> str:
    if abs(val) >= 1_000_000:
        return f"{val / 1_000_000:.1f}M"
    if abs(val) >= 1_000:
        return f"{val / 1_000:.1f}K"
    if float(val).is_integer():
        return str(int(val))
    return f"{val:.2f}"


def render_bar_chart(
    title: str,
    labels: Sequence[str],
    values: Sequence[float],
    y_label: str = "",
    width: int = 960,
    height: int = 540,
) -> bytes:
    """Render a crisp dark-mode PNG bar chart."""
    items = list(zip(labels, values))[:15]
    if not items:
        raise ValueError("No data points provided for bar chart.")

    img = Image.new("RGB", (width, height), _BG_COLOR)
    draw = ImageDraw.Draw(img)
    font_title = _load_font(24)
    font_axis = _load_font(14)
    font_small = _load_font(12)

    # Header
    draw.text((36, 22), title[:62], fill=_TEXT_PRIMARY, font=font_title)
    if y_label:
        draw.text((36, 54), y_label[:50], fill=_TEXT_MUTED, font=font_axis)

    pad_left, pad_right, pad_top, pad_bottom = 86, 36, 90, 95
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom

    draw.rounded_rectangle(
        [pad_left - 8, pad_top - 8, width - pad_right + 8, height - pad_bottom + 8],
        radius=12,
        fill=_PANEL_COLOR,
    )

    vals = [float(v) for _, v in items]
    max_v = max(max(vals), 0.0)
    min_v = min(min(vals), 0.0)
    span = (max_v - min_v) or 1.0

    # Grid lines (5 ticks)
    for i in range(5):
        frac = i / 4.0
        y = int(pad_top + plot_h * (1.0 - frac))
        tick_val = min_v + span * frac
        draw.line([(pad_left, y), (width - pad_right, y)], fill=_GRID_COLOR, width=1)
        draw.text((14, y - 7), _fmt_num(tick_val), fill=_TEXT_MUTED, font=font_small)

    zero_y = int(pad_top + plot_h * (1.0 - (0.0 - min_v) / span))
    draw.line([(pad_left, zero_y), (width - pad_right, zero_y)], fill=_TEXT_MUTED, width=2)

    n = len(items)
    slot_w = plot_w / max(n, 1)
    bar_w = max(12, min(68, int(slot_w * 0.62)))

    for idx, (lbl, val) in enumerate(items):
        cx = int(pad_left + slot_w * (idx + 0.5))
        x0 = cx - bar_w // 2
        x1 = cx + bar_w // 2
        val_y = int(pad_top + plot_h * (1.0 - (float(val) - min_v) / span))
        y0, y1 = (val_y, zero_y) if val_y <= zero_y else (zero_y, val_y)
        if y1 - y0 < 3:
            y0 = y1 - 3
        color = _ACCENT_BARS[idx % len(_ACCENT_BARS)]
        draw.rounded_rectangle([x0, y0, x1, y1], radius=5, fill=color)

        # Value label above bar
        v_txt = _fmt_num(float(val))
        draw.text((x0, max(pad_top - 2, y0 - 18)), v_txt, fill=_TEXT_PRIMARY, font=font_small)

        # X-axis label
        short_lbl = str(lbl)[:11] + ("…" if len(str(lbl)) > 11 else "")
        draw.text((max(pad_left, cx - 28), height - pad_bottom + 18 + (16 if (n > 8 and idx % 2 == 1) else 0)), short_lbl, fill=_TEXT_MUTED, font=font_small)

    draw.text((width - 210, height - 24), "Generated by Xypher AI V4", fill=_TEXT_MUTED, font=font_small)

    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def render_line_chart(
    title: str,
    labels: Sequence[str],
    values: Sequence[float],
    y_label: str = "",
    width: int = 960,
    height: int = 540,
) -> bytes:
    """Render a crisp dark-mode PNG line/trend chart."""
    items = list(zip(labels, values))[:60]
    if len(items) < 2:
        return render_bar_chart(title, labels, values, y_label=y_label, width=width, height=height)

    img = Image.new("RGB", (width, height), _BG_COLOR)
    draw = ImageDraw.Draw(img)
    font_title = _load_font(24)
    font_axis = _load_font(14)
    font_small = _load_font(12)

    draw.text((36, 22), title[:62], fill=_TEXT_PRIMARY, font=font_title)
    if y_label:
        draw.text((36, 54), y_label[:50], fill=_TEXT_MUTED, font=font_axis)

    pad_left, pad_right, pad_top, pad_bottom = 86, 40, 90, 82
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom

    draw.rounded_rectangle(
        [pad_left - 8, pad_top - 8, width - pad_right + 8, height - pad_bottom + 8],
        radius=12,
        fill=_PANEL_COLOR,
    )

    vals = [float(v) for _, v in items]
    min_v = min(vals)
    max_v = max(vals)
    span = (max_v - min_v) or 1.0

    for i in range(5):
        frac = i / 4.0
        y = int(pad_top + plot_h * (1.0 - frac))
        tick_val = min_v + span * frac
        draw.line([(pad_left, y), (width - pad_right, y)], fill=_GRID_COLOR, width=1)
        draw.text((14, y - 7), _fmt_num(tick_val), fill=_TEXT_MUTED, font=font_small)

    pts: List[Tuple[int, int]] = []
    n = len(items)
    for idx, (_, val) in enumerate(items):
        x = int(pad_left + (plot_w * idx) / (n - 1))
        y = int(pad_top + plot_h * (1.0 - (float(val) - min_v) / span))
        pts.append((x, y))

    # Draw trend polyline + data nodes
    draw.line(pts, fill=(56, 189, 248), width=4)
    for idx, (x, y) in enumerate(pts):
        if n <= 25:
            draw.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(88, 101, 242), outline=_TEXT_PRIMARY, width=1)

    # Sparse x-axis labels (up to 7 evenly spaced)
    step = max(1, n // 6)
    for idx in range(0, n, step):
        x, _ = pts[idx]
        lbl = str(items[idx][0])[:10]
        draw.text((max(pad_left, x - 20), height - pad_bottom + 16), lbl, fill=_TEXT_MUTED, font=font_small)

    draw.text((width - 210, height - 24), "Generated by Xypher AI V4", fill=_TEXT_MUTED, font=font_small)

    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def render_histogram_chart(
    title: str,
    values: Sequence[float],
    col_name: str = "value",
    bins: int = 10,
) -> bytes:
    """Bucket numeric values into a histogram and render as a dark-mode PNG bar chart."""
    nums = [float(v) for v in values]
    if not nums:
        raise ValueError("No numeric values for histogram.")
    lo, hi = min(nums), max(nums)
    if lo == hi:
        return render_bar_chart(title, [_fmt_num(lo)], [float(len(nums))], y_label=f"Frequency ({col_name})")

    bucket_count = max(3, min(bins, 12))
    width = (hi - lo) / bucket_count
    counts = [0] * bucket_count
    for v in nums:
        idx = int((v - lo) / width)
        if idx >= bucket_count:
            idx = bucket_count - 1
        counts[idx] += 1

    labels = [f"{_fmt_num(lo + i * width)}–{_fmt_num(lo + (i + 1) * width)}" for i in range(bucket_count)]
    return render_bar_chart(title, labels, [float(c) for c in counts], y_label=f"Frequency ({col_name})")


# ── Main Statistical Data Analyzer ─────────────────────────────────

class DataAnalyzer:
    """Full statistical data profiling, outlier/correlation detection, charting, and AI insight synthesis."""

    def __init__(self, provider: Optional[LLMProvider] = None):
        self.provider = provider

    def profile_dataset(
        self,
        raw_text: str,
        source_name: str = "dataset.csv",
        group_by: Optional[str] = None,
        generate_chart: bool = True,
    ) -> DataAnalysisResult:
        """Synchronously compute exact statistics, correlations, outliers, and PNG charts."""
        try:
            cols, rows = parse_tabular_data(raw_text, filename=source_name)
        except Exception as exc:
            return DataAnalysisResult(success=False, source_name=source_name, error=str(exc))

        n_rows = len(rows)
        if n_rows == 0 or not cols:
            return DataAnalysisResult(success=False, source_name=source_name, error="Dataset has no rows or columns.")

        # Duplicate row count
        seen_rows = set()
        dup_count = 0
        for r in rows:
            sig = tuple(str(r.get(c, "")) for c in cols)
            if sig in seen_rows:
                dup_count += 1
            else:
                seen_rows.add(sig)

        profiles: List[ColumnProfile] = []
        numeric_series: Dict[str, List[Optional[float]]] = {}

        for col in cols:
            raw_vals = [r.get(col) for r in rows]
            non_null = [v for v in raw_vals if not _is_missing(v)]
            missing = n_rows - len(non_null)
            missing_pct = round((missing / n_rows) * 100.0, 2)
            unique_cnt = len({str(v).strip() for v in non_null})

            if not non_null:
                profiles.append(
                    ColumnProfile(
                        name=col,
                        inferred_type="empty",
                        non_null_count=0,
                        missing_count=missing,
                        missing_pct=missing_pct,
                        unique_count=0,
                    )
                )
                continue

            # Determine if numeric (>= 80% of non-null values parse as float)
            parsed_floats = [_try_float(v) for v in raw_vals]
            valid_floats = [f for f in parsed_floats if f is not None]
            if len(valid_floats) >= max(1, int(0.8 * len(non_null))):
                sorted_vals = sorted(valid_floats)
                q1 = _quantile(sorted_vals, 0.25)
                q3 = _quantile(sorted_vals, 0.75)
                iqr = q3 - q1
                low_fence = q1 - 1.5 * iqr
                high_fence = q3 + 1.5 * iqr
                outliers = sum(1 for v in valid_floats if v < low_fence or v > high_fence) if iqr > 0 else 0
                stdev = round(statistics.stdev(valid_floats), 4) if len(valid_floats) >= 2 else 0.0

                profiles.append(
                    ColumnProfile(
                        name=col,
                        inferred_type="numeric",
                        non_null_count=len(non_null),
                        missing_count=missing,
                        missing_pct=missing_pct,
                        unique_count=unique_cnt,
                        mean=round(statistics.fmean(valid_floats), 4),
                        median=round(statistics.median(valid_floats), 4),
                        stdev=stdev,
                        min_val=round(sorted_vals[0], 4),
                        q1=round(q1, 4),
                        q3=round(q3, 4),
                        max_val=round(sorted_vals[-1], 4),
                        total_sum=round(sum(valid_floats), 4),
                        outlier_count=outliers,
                    )
                )
                numeric_series[col] = parsed_floats
            else:
                low_set = {str(v).strip().lower() for v in non_null}
                inferred = "boolean" if low_set.issubset({"true", "false", "yes", "no", "0", "1"}) else "categorical"
                counts = Counter(str(v).strip() for v in non_null).most_common(5)
                profiles.append(
                    ColumnProfile(
                        name=col,
                        inferred_type=inferred,
                        non_null_count=len(non_null),
                        missing_count=missing,
                        missing_pct=missing_pct,
                        unique_count=unique_cnt,
                        top_values=counts,
                    )
                )

        # Pairwise Pearson correlations among numeric columns
        num_cols = list(numeric_series.keys())
        correlations: List[Dict[str, Any]] = []
        for i in range(len(num_cols)):
            for j in range(i + 1, len(num_cols)):
                c1, c2 = num_cols[i], num_cols[j]
                pairs = [
                    (a, b)
                    for a, b in zip(numeric_series[c1], numeric_series[c2])
                    if a is not None and b is not None
                ]
                if len(pairs) >= 3:
                    r_val = _pearson([p[0] for p in pairs], [p[1] for p in pairs])
                    if r_val is not None:
                        correlations.append({"col_a": c1, "col_b": c2, "pearson_r": round(r_val, 4), "n": len(pairs)})
        correlations.sort(key=lambda item: abs(item["pearson_r"]), reverse=True)

        # Optional group-by aggregation
        group_summary: List[Dict[str, Any]] = []
        target_group = group_by if (group_by and group_by in cols) else None
        if target_group is None:
            # Pick first low-cardinality categorical column if present
            for p in profiles:
                if p.inferred_type == "categorical" and 2 <= p.unique_count <= 15:
                    target_group = p.name
                    break
        if target_group and num_cols:
            primary_metric = num_cols[0]
            buckets: Dict[str, List[float]] = {}
            for r, val in zip(rows, numeric_series[primary_metric]):
                if val is None or _is_missing(r.get(target_group)):
                    continue
                key = str(r.get(target_group)).strip()
                buckets.setdefault(key, []).append(val)
            for grp_key, grp_vals in sorted(buckets.items(), key=lambda kv: sum(kv[1]), reverse=True)[:12]:
                group_summary.append(
                    {
                        "group": grp_key,
                        "count": len(grp_vals),
                        "metric": primary_metric,
                        "mean": round(statistics.fmean(grp_vals), 4),
                        "sum": round(sum(grp_vals), 4),
                    }
                )

        # Build concise human-readable markdown report
        md_lines = [
            f"**Dataset:** `{source_name}` • **Rows:** `{n_rows:,}` • **Columns:** `{len(cols)}` • **Duplicates:** `{dup_count:,}`",
            "",
            "**Column Summary:**",
        ]
        for p in profiles[:12]:
            if p.inferred_type == "numeric":
                md_lines.append(
                    f"- `{p.name}` *(numeric)* — mean `{p.mean}`, median `{p.median}`, min `{p.min_val}`, max `{p.max_val}`, std `{p.stdev}`"
                    + (f", outliers `{p.outlier_count}`" if p.outlier_count else "")
                    + (f", missing `{p.missing_pct}%`" if p.missing_count else "")
                )
            elif p.inferred_type in ("categorical", "boolean"):
                tops = ", ".join(f"`{k}` ({v})" for k, v in p.top_values[:3])
                md_lines.append(
                    f"- `{p.name}` *({p.inferred_type}, {p.unique_count} unique)* — top: {tops}"
                    + (f", missing `{p.missing_pct}%`" if p.missing_count else "")
                )
            else:
                md_lines.append(f"- `{p.name}` *(empty)*")

        if correlations:
            md_lines.append("\n**Top Correlations (Pearson r):**")
            for c in correlations[:4]:
                md_lines.append(f"- `{c['col_a']}` ↔ `{c['col_b']}`: **`{c['pearson_r']:+.3f}`** (n={c['n']})")

        if group_summary:
            md_lines.append(f"\n**Breakdown by `{target_group}` (`{group_summary[0]['metric']}`):**")
            for g in group_summary[:6]:
                md_lines.append(f"- `{g['group']}`: count `{g['count']}`, mean `{g['mean']}`, sum `{g['sum']}`")

        attachments: List[GeneratedAttachment] = []
        if generate_chart:
            try:
                if group_summary:
                    chart_bytes = render_bar_chart(
                        title=f"{group_summary[0]['metric']} by {target_group}",
                        labels=[g["group"] for g in group_summary[:10]],
                        values=[g["sum"] for g in group_summary[:10]],
                        y_label=f"Total {group_summary[0]['metric']}",
                    )
                    attachments.append(
                        GeneratedAttachment(
                            filename="analysis_chart.png",
                            content=chart_bytes,
                            content_type="image/png",
                            description=f"Bar chart of {group_summary[0]['metric']} by {target_group}",
                        )
                    )
                elif num_cols:
                    metric = num_cols[0]
                    clean_vals = [v for v in numeric_series[metric] if v is not None]
                    if len(clean_vals) >= 4:
                        chart_bytes = render_histogram_chart(
                            title=f"Distribution of {metric}",
                            values=clean_vals,
                            col_name=metric,
                        )
                        attachments.append(
                            GeneratedAttachment(
                                filename="analysis_distribution.png",
                                content=chart_bytes,
                                content_type="image/png",
                                description=f"Distribution histogram of {metric}",
                            )
                        )
            except Exception:
                pass

        # Also attach structured JSON profile
        report_payload = {
            "source_name": source_name,
            "row_count": n_rows,
            "column_count": len(cols),
            "duplicate_rows": dup_count,
            "columns": [p.to_dict() for p in profiles],
            "correlations": correlations[:10],
            "group_summary": group_summary,
        }
        attachments.append(
            GeneratedAttachment(
                filename="data_profile.json",
                content=json.dumps(report_payload, indent=2).encode("utf-8"),
                content_type="application/json",
                description="Complete statistical profile JSON",
            )
        )

        return DataAnalysisResult(
            success=True,
            source_name=source_name,
            row_count=n_rows,
            column_count=len(cols),
            duplicate_rows=dup_count,
            columns=profiles,
            correlations=correlations,
            group_summary=group_summary,
            summary_markdown="\n".join(md_lines),
            attachments=attachments,
        )

    async def analyze_with_ai(
        self,
        raw_text: str,
        source_name: str = "dataset.csv",
        question: str = "",
        group_by: Optional[str] = None,
        generate_chart: bool = True,
        model: Optional[str] = None,
    ) -> DataAnalysisResult:
        """Compute exact statistics + PNG chart, then synthesize plain-English executive insights with LLM."""
        result = self.profile_dataset(
            raw_text=raw_text,
            source_name=source_name,
            group_by=group_by,
            generate_chart=generate_chart,
        )
        if not result.success or self.provider is None:
            return result

        prompt_q = question.strip() or "Provide key patterns, notable outliers, trends, and actionable recommendations."
        messages = [
            {
                "role": "system",
                "content": (
                    "You are Xypher AI V4's senior data analyst. Analyze ONLY the verified computed statistics below. "
                    "Never invent numbers not present in the profile. Respond concisely with bullet points."
                ),
            },
            {
                "role": "user",
                "content": f"Question: {prompt_q}\n\nVerified Statistical Profile:\n{result.summary_markdown[:6000]}",
            },
        ]
        try:
            resp = await self.provider.chat_completion(
                messages=messages,
                tools=None,
                model=model,
                temperature=0.25,
                max_tokens=900,
                timeout=35.0,
            )
            result.ai_insights = redact_secrets((resp.content or "").strip())
        except Exception:
            result.ai_insights = ""
        return result
