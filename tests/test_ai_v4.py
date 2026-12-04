# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V4 — Comprehensive Automated Test Suite              ║
# ║   Live World Data • Multi-Engine Search • Analytics • PNG Charts ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import List

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOT_DIR = ROOT / "bot"
for p in (str(ROOT), str(BOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from ai_agent.models import GuildAgentConfig, ProviderMessage, ToolContext
from ai_agent.provider import LLMProvider
from ai_agent.tool_registry import ToolRegistry
from ai_agent.tools import register_all_tools
from ai_agent.tools.inspection import web_search_tool
from ai_agent.tools.research import SearchHit, WebResearchEngine
from ai_agent.v4 import (
    DataAnalyzer,
    LiveDataEngine,
    convert_data_format,
    convert_units,
    parse_tabular_data,
    render_bar_chart,
    render_histogram_chart,
    render_line_chart,
    scientific_calculate,
)


class _StubProvider(LLMProvider):
    def __init__(self, reply: str = "Revenue shows strong upward momentum with 1 notable outlier."):
        self.reply = reply

    def supports_tool_calling(self) -> bool:
        return True

    async def chat_completion(self, messages, tools=None, model=None, temperature=0.2, max_tokens=512, timeout=30.0):
        return ProviderMessage(content=self.reply, model=model or "stub-v4")


# ── 1. Multi-Engine Resilient Web Search Cascade ────────────────────

@pytest.mark.asyncio
async def test_web_search_fallback_cascade_when_ddg_fails(monkeypatch):
    """When DuckDuckGo fails/rate-limits, WebResearchEngine seamlessly falls back to Google News RSS / Wikipedia."""
    engine = WebResearchEngine()

    async def empty_ddg(q, limit):
        return [], "rate limited"

    async def fake_gnews(q, limit):
        return (
            [
                SearchHit(
                    title="Kolkata Weather Today: 31°C and Mostly Clear",
                    url="https://news.google.com/articles/kolkata-weather",
                    snippet="IMD reports warm conditions in Kolkata — Times of India",
                    source="news",
                )
            ],
            None,
        )

    monkeypatch.setattr(engine, "_search_ddg_library", empty_ddg)
    monkeypatch.setattr(engine, "_search_ddg_html", empty_ddg)
    monkeypatch.setattr(engine, "_search_google_news_rss", fake_gnews)

    hits, err = await engine.search_web("Kolkata weather today", max_results=5)
    assert err is None
    assert len(hits) == 1
    assert "Kolkata" in hits[0].title
    assert hits[0].source == "news"


@pytest.mark.asyncio
async def test_web_search_tool_uses_resilient_engine(monkeypatch):
    """inspection.web_search_tool uses WebResearchEngine and returns verified results."""
    async def fake_search(self, query, max_results=6):
        return (
            [SearchHit(title="Python 3.13 Released", url="https://python.org", snippet="Major release", source="web")],
            None,
        )

    monkeypatch.setattr(WebResearchEngine, "search_web", fake_search)
    ctx = ToolContext(
        bot=None,
        guild=SimpleNamespace(id=1),
        channel=SimpleNamespace(id=2),
        author=SimpleNamespace(id=3),
        guild_config=GuildAgentConfig(guild_id=1, internet_access=True),
    )
    res = await web_search_tool(ctx, {"query": "Python latest version"})
    assert res.success is True
    assert len(res.data["sources"]) == 1
    assert res.data["sources"][0]["title"] == "Python 3.13 Released"
    assert "Python 3.13 Released" in res.data["results"]


# ── 2. LiveDataEngine (Weather/AQI, World Time, Forex, Crypto, Wiki, News) ─

@pytest.mark.asyncio
async def test_live_data_weather_and_aqi(monkeypatch):
    engine = LiveDataEngine()

    async def fake_get_json(url, params=None):
        if "geocoding-api.open-meteo.com" in url:
            return (
                200,
                {
                    "results": [
                        {
                            "name": "Kolkata",
                            "admin1": "West Bengal",
                            "country": "India",
                            "latitude": 22.5726,
                            "longitude": 88.3639,
                            "timezone": "Asia/Kolkata",
                        }
                    ]
                },
                None,
            )
        if "air-quality-api.open-meteo.com" in url:
            return 200, {"current": {"us_aqi": 112, "pm2_5": 39.5}}, None
        if "api.open-meteo.com" in url:
            return (
                200,
                {
                    "timezone": "Asia/Kolkata",
                    "current": {
                        "temperature_2m": 31.2,
                        "apparent_temperature": 35.4,
                        "relative_humidity_2m": 74,
                        "precipitation": 0.0,
                        "weather_code": 2,
                        "wind_speed_10m": 12.6,
                    },
                    "daily": {
                        "time": ["2026-12-04", "2026-12-05"],
                        "weather_code": [2, 61],
                        "temperature_2m_max": [32.0, 30.5],
                        "temperature_2m_min": [22.1, 21.8],
                        "precipitation_probability_max": [15, 70],
                    },
                },
                None,
            )
        return 404, None, "not found"

    monkeypatch.setattr(engine, "_get_json", fake_get_json)
    report = await engine.get_live_weather("Kolkata", days=2)
    assert report.success is True
    assert report.location_name == "Kolkata, West Bengal, India"
    assert report.temperature_c == 31.2
    assert report.aqi_us == 112
    assert report.aqi_category == "Unhealthy for Sensitive Groups"
    assert len(report.forecast) == 2


@pytest.mark.asyncio
async def test_live_data_world_time_direct_iana():
    engine = LiveDataEngine()
    res = await engine.get_world_time("Asia/Kolkata")
    assert res.success is True
    assert res.timezone_name == "Asia/Kolkata"
    assert res.utc_offset == "UTC+05:30"


@pytest.mark.asyncio
async def test_live_data_currency_crypto_wiki_news(monkeypatch):
    engine = LiveDataEngine()

    async def fake_get_json(url, params=None):
        if "api.frankfurter.app" in url:
            return 200, {"date": "2026-12-04", "rates": {"INR": 8450.25}}, None
        if "api.coingecko.com" in url:
            return (
                200,
                {"bitcoin": {"usd": 98250.5, "usd_24h_change": 3.42, "usd_market_cap": 1_940_000_000_000}},
                None,
            )
        if "en.wikipedia.org/api/rest_v1/page/summary" in url:
            return (
                200,
                {
                    "title": "Kolkata",
                    "description": "Capital city of West Bengal, India",
                    "extract": "Kolkata is the capital and largest city of the Indian state of West Bengal.",
                    "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Kolkata"}},
                },
                None,
            )
        return 404, None, "not found"

    async def fake_get_text(url, params=None):
        return (
            200,
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<rss><channel>"
            "<item><title>AI Breakthrough in 2026 - TechDaily</title>"
            "<link>https://example.com/ai-news</link>"
            "<pubDate>Fri, 04 Dec 2026 08:00:00 GMT</pubDate>"
            "<source>TechDaily</source></item>"
            "</channel></rss>",
            None,
        )

    monkeypatch.setattr(engine, "_get_json", fake_get_json)
    monkeypatch.setattr(engine, "_get_text", fake_get_text)

    fx = await engine.convert_currency(100, "USD", "INR")
    assert fx.success is True
    assert fx.converted_amount == 8450.25
    assert fx.rate == 84.5025

    btc = await engine.get_crypto_price("btc", "usd")
    assert btc.success is True
    assert btc.coin_id == "bitcoin"
    assert btc.price == 98250.5
    assert btc.change_24h_pct == 3.42

    wiki = await engine.get_wikipedia_summary("Kolkata")
    assert wiki.success is True
    assert wiki.title == "Kolkata"
    assert "West Bengal" in wiki.summary

    news, nerr = await engine.get_live_news("AI")
    assert nerr is None
    assert len(news) == 1
    assert news[0].source == "TechDaily"
    assert "AI Breakthrough" in news[0].title


# ── 3. Data Analysis & Pillow Dark-Mode PNG Chart Engine ────────────

@pytest.mark.asyncio
async def test_data_analyzer_csv_stats_outliers_correlations_and_png():
    csv_data = (
        "region,revenue,orders\n"
        "North,100,10\n"
        "North,120,12\n"
        "South,200,20\n"
        "South,220,22\n"
        "East,150,15\n"
        "East,160,16\n"
        "West,900,90\n"
        "North,100,10\n"
    )
    analyzer = DataAnalyzer(provider=_StubProvider())
    res = await analyzer.analyze_with_ai(csv_data, source_name="sales.csv", question="Summarize trends")
    assert res.success is True
    assert res.row_count == 8
    assert res.column_count == 3
    assert res.duplicate_rows == 1

    rev_col = next(c for c in res.columns if c.name == "revenue")
    assert rev_col.inferred_type == "numeric"
    assert rev_col.outlier_count >= 1  # 900 is an IQR outlier
    assert res.correlations and res.correlations[0]["pearson_r"] == pytest.approx(1.0, abs=1e-4)
    assert res.group_summary and res.group_summary[0]["metric"] == "revenue"
    assert "momentum" in res.ai_insights

    png_atts = [a for a in res.attachments if a.filename.endswith(".png")]
    json_atts = [a for a in res.attachments if a.filename.endswith(".json")]
    assert len(png_atts) == 1
    assert png_atts[0].content[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(json_atts) == 1
    assert json.loads(json_atts[0].content.decode("utf-8"))["row_count"] == 8


def test_parse_tabular_formats_and_chart_renderers():
    cols_json, rows_json = parse_tabular_data('[{"x": "A", "y": 10}, {"x": "B", "y": 25}]', "t.json")
    assert cols_json == ["x", "y"] and len(rows_json) == 2

    cols_kv, rows_kv = parse_tabular_data("Q1: 120\nQ2: 185\nQ3: 240", "inline.txt")
    assert cols_kv == ["label", "value"] and len(rows_kv) == 3

    bar_png = render_bar_chart("Bar", ["A", "B", "C"], [10, 25, 18], y_label="Sales")
    line_png = render_line_chart("Trend", ["Jan", "Feb", "Mar", "Apr"], [5, 12, 9, 21])
    hist_png = render_histogram_chart("Dist", [1, 2, 2, 3, 5, 8, 13, 21, 34])
    for png in (bar_png, line_png, hist_png):
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        assert len(png) > 1000


# ── 4. Safe Scientific Math, Unit Converter & Data Format Converter ─

def test_scientific_calculator_units_and_format_converter():
    assert scientific_calculate("sqrt(144) + sin(pi/2) * 10") == "22"
    assert scientific_calculate("factorial(5)") == "120"
    with pytest.raises(ValueError):
        scientific_calculate("__import__('os').system('ls')")
    with pytest.raises(OverflowError):
        scientific_calculate("9 ** 999")
    with pytest.raises(ZeroDivisionError):
        scientific_calculate("10 / 0")

    u_temp = convert_units(100, "C", "F")
    assert u_temp.success and u_temp.converted == 212.0
    u_len = convert_units(10, "km", "mi")
    assert u_len.success and abs(u_len.converted - 6.213712) < 1e-4
    u_data = convert_units(2, "GB", "MB")
    assert u_data.success and u_data.converted == 2048.0

    ok_yaml, yaml_out, att_yaml, _ = convert_data_format('[{"name": "Xypher", "ver": 4}]', "json", "yaml")
    assert ok_yaml and "Xypher" in yaml_out and att_yaml.filename.endswith(".yaml")

    ok_md, md_out, att_md, _ = convert_data_format("name,score\nAlice,95\nBob,88", "csv", "markdown")
    assert ok_md and "| Alice | 95 |" in md_out and att_md.filename.endswith(".md")


# ── 5. Unified V4 ToolRegistry Routing & Handler Execution ──────────

@pytest.mark.asyncio
async def test_v4_registry_routing_and_tool_execution():
    reg = register_all_tools(ToolRegistry())
    assert len(reg.list_names()) == 80

    cats_w, _ = reg.select_categories_for_instruction("What is the weather and AQI in Kolkata right now?")
    assert "v4_live_data" in cats_w

    cats_d, _ = reg.select_categories_for_instruction("Analyze this CSV dataset and plot a bar chart of revenue")
    assert "v4_analytics" in cats_d

    ctx = ToolContext(
        bot=None,
        guild=SimpleNamespace(id=1),
        channel=SimpleNamespace(id=2),
        author=SimpleNamespace(id=3),
        guild_config=GuildAgentConfig(guild_id=1),
    )

    chart_tool = reg.get("generate_chart")
    res_chart = await chart_tool.handler(
        ctx,
        {"chart_type": "bar", "title": "Quarterly Sales", "labels": ["Q1", "Q2", "Q3"], "values": [100, 150, 220]},
    )
    assert res_chart.success is True
    atts = getattr(ctx, "_generated_attachments", [])
    assert len(atts) == 1 and atts[0].filename == "bar_chart.png"
    assert atts[0].content[:8] == b"\x89PNG\r\n\x1a\n"

    calc_tool = reg.get("scientific_calculate")
    res_calc = await calc_tool.handler(ctx, {"expression": "2^10 + sqrt(81)"})
    assert res_calc.success is True and res_calc.data["result"] == "1033"


# ── 6. AI Cog V4 Command Preservation & Conflict-Free Registration ──

def test_ai_cog_registers_all_v4_commands_and_preserves_v2_v3():
    ai_path = BOT_DIR / "cogs" / "commands" / "ai.py"
    tree = ast.parse(ai_path.read_text(encoding="utf-8"))
    subcommands: List[str] = []
    all_triggers: List[str] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                if (
                    isinstance(dec, ast.Call)
                    and isinstance(dec.func, ast.Attribute)
                    and dec.func.attr == "command"
                    and isinstance(dec.func.value, ast.Name)
                    and dec.func.value.id == "ai"
                ):
                    cmd_name = None
                    aliases: List[str] = []
                    for kw in dec.keywords:
                        if kw.arg == "name" and isinstance(kw.value, ast.Constant):
                            cmd_name = str(kw.value.value)
                        elif kw.arg == "aliases" and isinstance(kw.value, (ast.List, ast.Tuple)):
                            aliases = [str(elt.value) for elt in kw.value.elts if isinstance(elt, ast.Constant)]
                    if cmd_name:
                        subcommands.append(cmd_name)
                        all_triggers.append(cmd_name)
                        all_triggers.extend(aliases)

    assert len(all_triggers) == len(set(all_triggers)), f"Duplicate AI command/alias detected: {all_triggers}"
    sub_set = set(subcommands)
    for v4_cmd in ("weather", "time", "convert", "crypto", "news", "wiki", "data", "chart"):
        assert v4_cmd in sub_set, f"Missing V4 command: ai {v4_cmd}"
    for v3_cmd in ("create", "zip", "debug", "research", "github", "run", "cancel", "code", "analyze"):
        assert v3_cmd in sub_set, f"Missing V3 command: ai {v3_cmd}"
    for v2_cmd in ("agent", "status", "policy", "history", "undo", "memory"):
        assert v2_cmd in sub_set, f"Missing V2 command: ai {v2_cmd}"
