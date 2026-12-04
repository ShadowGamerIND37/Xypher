# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V4 — Scientific Math, Unit & Data Format Utilities   ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import ast
import base64
import csv
import hashlib
import io
import json
import math
import operator
import secrets
import string
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import quote, unquote

import yaml

from ..models import GeneratedAttachment

# ── Safe Scientific Calculator (AST-only, zero eval!) ──────────────

_BIN_OPS: Dict[type, Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS: Dict[type, Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_SAFE_FUNCS: Dict[str, Callable[..., float]] = {
    "abs": abs,
    "round": round,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "log": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "exp": math.exp,
    "ceil": math.ceil,
    "floor": math.floor,
    "degrees": math.degrees,
    "radians": math.radians,
    "min": min,
    "max": max,
}
_SAFE_CONSTANTS: Dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
}


def scientific_calculate(expression: str) -> str:
    """Safely evaluate arithmetic and scientific math expressions without eval()."""
    expr = (expression or "").strip().replace("^", "**")
    if not expr or len(expr) > 160:
        raise ValueError("Expression must be 1–160 characters.")
    tree = ast.parse(expr, mode="eval")
    if len(list(ast.walk(tree))) > 96:
        raise ValueError("Expression is too complex.")

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            val = float(node.value)
            if abs(val) > 1e18:
                raise OverflowError("Number too large.")
            return val
        if isinstance(node, ast.Name) and node.id.lower() in _SAFE_CONSTANTS:
            return _SAFE_CONSTANTS[node.id.lower()]
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](_eval(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e6):
                raise OverflowError("Exponent exceeds safe limit.")
            if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
                raise ZeroDivisionError("Division by zero.")
            res = float(_BIN_OPS[type(node.op)](left, right))
            if math.isnan(res) or math.isinf(res) or abs(res) > 1e18:
                raise OverflowError("Result out of safe bounds.")
            return res
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fname = node.func.id.lower()
            if fname == "factorial":
                if len(node.args) != 1:
                    raise ValueError("factorial() takes 1 argument.")
                n = int(_eval(node.args[0]))
                if n < 0 or n > 100:
                    raise OverflowError("factorial() requires 0 <= n <= 100.")
                return float(math.factorial(n))
            if fname in _SAFE_FUNCS:
                args = [_eval(a) for a in node.args]
                res = float(_SAFE_FUNCS[fname](*args))
                if math.isnan(res) or math.isinf(res) or abs(res) > 1e18:
                    raise OverflowError("Result out of safe bounds.")
                return res
        raise ValueError("Unsupported syntax or function in math expression.")

    result = _eval(tree)
    if result.is_integer() and abs(result) < 1e15:
        return str(int(result))
    return f"{result:.10g}"


# ── Universal Unit Converter ───────────────────────────────────────

_UNIT_GROUPS: Dict[str, Dict[str, float]] = {
    "length": {
        "mm": 0.001, "cm": 0.01, "m": 1.0, "meter": 1.0, "meters": 1.0,
        "km": 1000.0, "in": 0.0254, "inch": 0.0254, "inches": 0.0254,
        "ft": 0.3048, "foot": 0.3048, "feet": 0.3048, "yd": 0.9144,
        "mi": 1609.344, "mile": 1609.344, "miles": 1609.344,
    },
    "weight": {
        "mg": 0.001, "g": 1.0, "gram": 1.0, "grams": 1.0,
        "kg": 1000.0, "kilogram": 1000.0, "oz": 28.349523125,
        "lb": 453.59237, "lbs": 453.59237, "pound": 453.59237, "pounds": 453.59237,
        "t": 1_000_000.0, "tonne": 1_000_000.0,
    },
    "data": {
        "b": 1.0, "byte": 1.0, "bytes": 1.0,
        "kb": 1024.0, "mb": 1024.0 ** 2, "gb": 1024.0 ** 3, "tb": 1024.0 ** 4,
    },
    "speed": {
        "mps": 1.0, "m/s": 1.0, "kph": 1 / 3.6, "kmh": 1 / 3.6, "km/h": 1 / 3.6,
        "mph": 0.44704, "knot": 0.514444, "knots": 0.514444,
    },
    "time": {
        "ms": 0.001, "s": 1.0, "sec": 1.0, "seconds": 1.0,
        "min": 60.0, "mins": 60.0, "minute": 60.0, "minutes": 60.0,
        "h": 3600.0, "hr": 3600.0, "hour": 3600.0, "hours": 3600.0,
        "d": 86400.0, "day": 86400.0, "days": 86400.0,
        "w": 604800.0, "week": 604800.0, "weeks": 604800.0,
    },
}

_TEMP_ALIASES = {
    "c": "c", "celsius": "c", "°c": "c",
    "f": "f", "fahrenheit": "f", "°f": "f",
    "k": "k", "kelvin": "k",
}


@dataclass
class UnitConversionResult:
    success: bool
    amount: float = 0.0
    from_unit: str = ""
    to_unit: str = ""
    converted: float = 0.0
    category: str = ""
    error: Optional[str] = None


def convert_units(amount: float, from_unit: str, to_unit: str) -> UnitConversionResult:
    """Convert between length, weight, temperature, data size, speed, or time units."""
    u1 = (from_unit or "").strip().lower()
    u2 = (to_unit or "").strip().lower()

    if u1 in _TEMP_ALIASES and u2 in _TEMP_ALIASES:
        t1, t2 = _TEMP_ALIASES[u1], _TEMP_ALIASES[u2]
        # Convert to Celsius first
        if t1 == "c":
            c = amount
        elif t1 == "f":
            c = (amount - 32.0) * 5.0 / 9.0
        else:
            c = amount - 273.15

        if t2 == "c":
            out = c
        elif t2 == "f":
            out = c * 9.0 / 5.0 + 32.0
        else:
            out = c + 273.15
        return UnitConversionResult(True, amount, t1.upper(), t2.upper(), round(out, 4), "temperature")

    for cat, mapping in _UNIT_GROUPS.items():
        if u1 in mapping and u2 in mapping:
            base_val = amount * mapping[u1]
            out = base_val / mapping[u2]
            return UnitConversionResult(True, amount, u1, u2, round(out, 6), cat)

    return UnitConversionResult(
        False,
        error=f"Cannot convert `{from_unit}` → `{to_unit}` (unsupported or incompatible unit categories).",
    )


# ── Structured Data Format Converter (JSON ↔ YAML ↔ CSV ↔ Markdown) ─

def convert_data_format(
    raw_text: str,
    source_format: str,
    target_format: str,
    base_name: str = "converted",
) -> tuple[bool, str, Optional[GeneratedAttachment], Optional[str]]:
    """Convert structured data cleanly between JSON, YAML, CSV, and Markdown table."""
    src = (source_format or "").strip().lower()
    dst = (target_format or "").strip().lower()
    valid = {"json", "yaml", "yml", "csv", "markdown", "md"}
    if src not in valid or dst not in valid:
        return False, "", None, "Supported formats: `json`, `yaml`, `csv`, `markdown`."

    try:
        if src == "json":
            obj: Any = json.loads(raw_text)
        elif src in ("yaml", "yml"):
            obj = yaml.safe_load(raw_text)
        elif src == "csv":
            reader = csv.DictReader(io.StringIO(raw_text.strip()))
            obj = [dict(r) for r in reader]
        else:
            return False, "", None, "Markdown can only be used as a target format."
    except Exception as exc:
        return False, "", None, f"Failed to parse `{src}` input: {exc}"

    try:
        if dst == "json":
            out = json.dumps(obj, indent=2, ensure_ascii=False)
            ext, mime = "json", "application/json"
        elif dst in ("yaml", "yml"):
            out = yaml.safe_dump(obj, sort_keys=False, allow_unicode=True)
            ext, mime = "yaml", "application/x-yaml"
        elif dst == "csv":
            rows = obj if isinstance(obj, list) else [obj]
            if not rows or not isinstance(rows[0], dict):
                return False, "", None, "CSV output requires a list of objects (records)."
            fieldnames = list(dict.fromkeys(str(k) for r in rows if isinstance(r, dict) for k in r.keys()))
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=fieldnames)
            writer.writeheader()
            for r in rows:
                if isinstance(r, dict):
                    writer.writerow({k: r.get(k, "") for k in fieldnames})
            out = buf.getvalue()
            ext, mime = "csv", "text/csv"
        else:  # markdown
            rows = obj if isinstance(obj, list) else [obj]
            if not rows or not isinstance(rows[0], dict):
                return False, "", None, "Markdown table output requires a list of objects."
            cols = list(dict.fromkeys(str(k) for r in rows[:50] if isinstance(r, dict) for k in r.keys()))
            header = "| " + " | ".join(cols) + " |"
            sep = "| " + " | ".join("---" for _ in cols) + " |"
            body = [
                "| " + " | ".join(str(r.get(c, "")).replace("|", "\\|").replace("\n", " ")[:80] for c in cols) + " |"
                for r in rows[:50]
                if isinstance(r, dict)
            ]
            out = "\n".join([header, sep, *body])
            ext, mime = "md", "text/markdown"

        att = GeneratedAttachment(
            filename=f"{base_name}.{ext}",
            content=out.encode("utf-8"),
            content_type=mime,
            description=f"Converted {src.upper()} → {dst.upper()}",
        )
        return True, out, att, None
    except Exception as exc:
        return False, "", None, f"Failed to convert to `{dst}`: {exc}"


# ── Developer Text, Hashing, Encoding & Password Utility ───────────

def text_crypto_utility(mode: str, text: str = "", length: int = 20) -> tuple[bool, str, Optional[str]]:
    """
    Zero-dependency developer utility:
    base64_encode | base64_decode | hex_encode | hex_decode | url_encode | url_decode |
    sha256 | sha512 | md5 | uuid | password | json_pretty
    """
    op = (mode or "").strip().lower().replace("-", "_")
    raw = text or ""

    try:
        if op in ("base64_encode", "b64_encode", "b64e", "base64"):
            return True, base64.b64encode(raw.encode("utf-8")).decode("ascii"), None
        if op in ("base64_decode", "b64_decode", "b64d"):
            padded = raw.strip() + "=" * (-len(raw.strip()) % 4)
            return True, base64.b64decode(padded.encode("ascii")).decode("utf-8", errors="replace"), None
        if op in ("hex_encode", "hex"):
            return True, raw.encode("utf-8").hex(), None
        if op in ("hex_decode", "unhex"):
            return True, bytes.fromhex(raw.strip().replace(" ", "")).decode("utf-8", errors="replace"), None
        if op in ("url_encode", "urlencode"):
            return True, quote(raw, safe=""), None
        if op in ("url_decode", "urldecode"):
            return True, unquote(raw), None
        if op == "sha256":
            return True, hashlib.sha256(raw.encode("utf-8")).hexdigest(), None
        if op == "sha512":
            return True, hashlib.sha512(raw.encode("utf-8")).hexdigest(), None
        if op == "md5":
            return True, hashlib.md5(raw.encode("utf-8")).hexdigest(), None
        if op in ("uuid", "uuid4"):
            return True, str(uuid.uuid4()), None
        if op in ("password", "keygen", "pass"):
            pwd_len = max(8, min(int(length or 20), 64))
            alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_=+"
            # Ensure character class diversity
            chars = [
                secrets.choice(string.ascii_uppercase),
                secrets.choice(string.ascii_lowercase),
                secrets.choice(string.digits),
                secrets.choice("!@#$%^&*-_=+"),
            ] + [secrets.choice(alphabet) for _ in range(pwd_len - 4)]
            secrets.SystemRandom().shuffle(chars)
            return True, "".join(chars), None
        if op in ("json_pretty", "prettify", "beautify"):
            return True, json.dumps(json.loads(raw), indent=2, ensure_ascii=False), None
        return (
            False,
            "",
            "Unsupported mode. Use: `base64_encode`, `base64_decode`, `hex_encode`, `hex_decode`, "
            "`url_encode`, `url_decode`, `sha256`, `sha512`, `md5`, `uuid`, `password`, `json_pretty`.",
        )
    except Exception as exc:
        return False, "", f"`{op}` failed: {exc}"
