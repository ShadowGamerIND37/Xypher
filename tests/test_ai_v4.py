# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V4 — Comprehensive Automated Test Suite              ║
# ║   Live World Data • Multi-Engine Search • Analytics • PNG Charts ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import ast
import json
import sys
import types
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
    text_crypto_utility,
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
async def test_ddgs_client_runs_in_worker_thread(monkeypatch):
    """The maintained ddgs client is synchronous and must not block the event loop."""
    calls = []

    class FakeDDGS:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return None

        def text(self, query, max_results):
            calls.append((query, max_results))
            return [{"title": "Docs", "href": "https://example.com", "body": "A result"}]

    fake_module = types.ModuleType("ddgs")
    fake_module.DDGS = FakeDDGS
    monkeypatch.setitem(sys.modules, "ddgs", fake_module)

    hits, error = await WebResearchEngine()._search_ddg_library("Xypher docs", 3)
    assert error is None
    assert calls == [("Xypher docs", 3)]
    assert hits == [SearchHit(title="Docs", url="https://example.com", snippet="A result", source="web")]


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
    assert len(reg.list_names()) == 89

    cats_w, _ = reg.select_categories_for_instruction("What is the weather and AQI in Kolkata right now?")
    assert "v4_live_data" in cats_w

    cats_d, _ = reg.select_categories_for_instruction("Analyze this CSV dataset and plot a bar chart of revenue")
    assert "v4_analytics" in cats_d

    # Regression: EVERY bulk-delete / clear phrasing MUST expose purge_messages (never inspection-only!)
    cfg = GuildAgentConfig(guild_id=1)
    for phrase in (
        "bulk-delete 100",
        "del 100",
        "dlt 50",
        "wipe 100",
        "delete last 100",
        "remove last 100",
        "clear the last 100 messages",
        "saaf karo 25",
    ):
        schemas = reg.get_openai_schemas(cfg, instruction=phrase, compact=True)
        tool_names = {s["function"]["name"] for s in schemas}
        assert "purge_messages" in tool_names, f"purge_messages missing for phrase: {phrase!r}"

    # Permission check phrasing exposes check_my_permissions
    perm_schemas = reg.get_openai_schemas(cfg, instruction="what permissions do I have?", compact=True)
    assert "check_my_permissions" in {s["function"]["name"] for s in perm_schemas}

    # Poll & chat recap phrasing expose create_poll & fetch_recent_messages
    poll_schemas = reg.get_openai_schemas(cfg, instruction="make a poll for best game", compact=True)
    assert "create_poll" in {s["function"]["name"] for s in poll_schemas}
    recap_schemas = reg.get_openai_schemas(cfg, instruction="summarize the last 30 messages", compact=True)
    assert "fetch_recent_messages" in {s["function"]["name"] for s in recap_schemas}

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

    # Developer text/crypto utility
    ok_b64, enc, _ = text_crypto_utility("base64_encode", "Xypher V4")
    assert ok_b64
    ok_dec, dec, _ = text_crypto_utility("base64_decode", enc)
    assert ok_dec and dec == "Xypher V4"
    ok_sha, sha, _ = text_crypto_utility("sha256", "hello")
    assert ok_sha and len(sha) == 64
    ok_pwd, pwd, _ = text_crypto_utility("password", length=24)
    assert ok_pwd and len(pwd) == 24
    ok_uuid, u, _ = text_crypto_utility("uuid")
    assert ok_uuid and len(u) == 36


@pytest.mark.asyncio
async def test_insufficient_permissions_clearly_reported_to_user(agent_env):
    """When a user lacks required permissions (e.g. Manage Messages), Xypher clearly tells them so."""
    from ai_agent.models import StepStatus, ToolCallRequest
    from ai_agent.report_ui import build_result_embed

    guild, bot, db, cfg, make_agent = agent_env
    channel = guild.channels[1]
    regular_user = guild.add_member("NormalMember", roles=[guild.default_role])  # NO manage_messages!

    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="p1",
                        tool_name="purge_messages",
                        arguments={"limit": 100},
                    )
                ]
            ),
        ]
    )
    resp = await agent.handle_instruction("delete last 100 messages", guild, channel, regular_user)
    assert len(resp.failed_steps) == 1
    assert resp.failed_steps[0].status == StepStatus.DENIED
    assert "Insufficient Permissions" in resp.text
    assert "Manage Messages" in resp.text

    embed = build_result_embed(resp, guild=guild, bot=bot)
    assert embed is not None
    assert "Insufficient Permissions" in (embed.title or "")


@pytest.mark.asyncio
async def test_purge_messages_defaults_to_current_channel_and_supports_filters(agent_env):
    """purge_messages defaults channel_id to ctx.channel and filters bots_only / contains / exclude_pinned."""
    guild, bot, db, cfg, make_agent = agent_env
    channel = guild.channels[1]
    m_pin = await channel.send("pinned notice")
    m_pin.pinned = True
    await channel.send("spam link 1")
    await channel.send("normal chat")

    reg = register_all_tools(ToolRegistry())
    purge_tool = reg.get("purge_messages")
    ctx = ToolContext(
        bot=bot,
        guild=guild,
        channel=channel,
        author=guild.owner,
        guild_config=GuildAgentConfig(guild_id=guild.id),
    )
    res = await purge_tool.handler(ctx, {"limit": 50, "contains": "spam", "exclude_pinned": True})
    assert res.success is True
    assert res.data["deleted_count"] == 1
    assert any(m.content == "pinned notice" for m in channel._messages.values())

    # Also test create_poll & check_my_permissions
    poll_res = await reg.get("create_poll").handler(
        ctx, {"question": "Best OS?", "options": ["Linux", "macOS", "Windows"]}
    )
    assert poll_res.success is True
    perm_res = await reg.get("check_my_permissions").handler(ctx, {})
    assert perm_res.success is True
    assert perm_res.data["user_permissions"]["is_owner"] is True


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
    for v4_cmd in ("weather", "time", "convert", "crypto", "news", "wiki", "data", "chart", "perms", "encode", "poll"):
        assert v4_cmd in sub_set, f"Missing V4 command: ai {v4_cmd}"
    for v3_cmd in ("create", "zip", "debug", "research", "github", "run", "cancel", "code", "analyze"):
        assert v3_cmd in sub_set, f"Missing V3 command: ai {v3_cmd}"
    for v2_cmd in ("agent", "status", "policy", "history", "undo", "memory"):
        assert v2_cmd in sub_set, f"Missing V2 command: ai {v2_cmd}"


@pytest.mark.asyncio
async def test_weather_api_multi_provider_cascade_and_key_redaction(monkeypatch):
    """WeatherAPI.com -> OpenWeatherMap -> Open-Meteo -> wttr.in cascade + key redaction + Hindi/EN intent pin."""
    from ai_agent.security import redact_secrets

    # 1) WeatherAPI.com primary when WEATHER_API_KEY is configured
    engine = LiveDataEngine(weather_api_key="test_wapi_secret_12345")

    async def fake_wapi_json(url, params=None):
        assert "api.weatherapi.com" in url
        assert params["key"] == "test_wapi_secret_12345"
        return (
            200,
            {
                "location": {"name": "Kolkata", "region": "West Bengal", "country": "India", "lat": 22.57, "lon": 88.36, "tz_id": "Asia/Kolkata", "localtime": "2026-12-04 14:30"},
                "current": {
                    "temp_c": 26.5,
                    "temp_f": 79.7,
                    "feelslike_c": 27.8,
                    "humidity": 58,
                    "wind_kph": 11.2,
                    "wind_dir": "NW",
                    "precip_mm": 0.0,
                    "uv": 5.0,
                    "vis_km": 10.0,
                    "pressure_mb": 1014.0,
                    "condition": {"text": "Sunny", "icon": "//cdn.weatherapi.com/weather/64x64/day/113.png"},
                    "air_quality": {"pm2_5": 42.0, "us-epa-index": 3},
                },
                "forecast": {
                    "forecastday": [
                        {
                            "date": "2026-12-04",
                            "day": {"maxtemp_c": 28.0, "mintemp_c": 17.5, "daily_chance_of_rain": 5, "condition": {"text": "Sunny"}},
                            "astro": {"sunrise": "06:02 AM", "sunset": "04:53 PM"},
                        }
                    ]
                },
            },
            None,
        )

    monkeypatch.setattr(engine, "_get_json", fake_wapi_json)
    rep = await engine.get_live_weather("Kolkata", days=3)
    assert rep.success is True
    assert rep.provider == "WeatherAPI.com"
    assert rep.temperature_c == 26.5
    assert rep.wind_dir == "NW"
    assert rep.uv_index == 5.0
    assert rep.sunrise == "06:02 AM"
    assert rep.icon_url == "https://cdn.weatherapi.com/weather/64x64/day/113.png"
    assert rep.aqi_us is not None and rep.aqi_us > 100

    # 2) OpenWeatherMap fallback when WeatherAPI fails
    engine2 = LiveDataEngine(weather_api_key="bad_key", openweather_api_key="owm_secret_key")

    async def fake_owm_fallback(url, params=None):
        if "api.weatherapi.com" in url:
            return 401, None, "HTTP 401: Invalid API key"
        if "openweathermap.org/data/2.5/weather" in url:
            return (
                200,
                {
                    "name": "Delhi",
                    "sys": {"country": "IN"},
                    "coord": {"lat": 28.61, "lon": 77.21},
                    "timezone": 19800,
                    "main": {"temp": 22.0, "feels_like": 21.5, "humidity": 48, "pressure": 1016},
                    "wind": {"speed": 3.0, "deg": 270},
                    "visibility": 8000,
                    "weather": [{"main": "Clear", "description": "clear sky", "icon": "01d"}],
                },
                None,
            )
        return 404, None, "not found"

    monkeypatch.setattr(engine2, "_get_json", fake_owm_fallback)
    rep2 = await engine2.get_live_weather("Delhi", days=3)
    assert rep2.success is True
    assert rep2.provider == "OpenWeatherMap"
    assert rep2.wind_dir == "W"
    assert rep2.visibility_km == 8.0

    # 3) wttr.in ultimate fallback when Open-Meteo fails
    engine3 = LiveDataEngine(weather_api_key="", openweather_api_key="")

    async def fake_wttr_fallback(url, params=None):
        if "open-meteo.com" in url:
            return 503, None, "HTTP 503: upstream busy"
        if "wttr.in" in url:
            return (
                200,
                {
                    "nearest_area": [{"areaName": [{"value": "Mumbai"}], "region": [{"value": "Maharashtra"}], "country": [{"value": "India"}], "latitude": "19.07", "longitude": "72.87"}],
                    "current_condition": [{"temp_C": "30", "FeelsLikeC": "33", "humidity": "70", "windspeedKmph": "14", "winddir16Point": "WSW", "precipMM": "0.0", "uvIndex": "6", "visibility": "6", "pressure": "1011", "weatherDesc": [{"value": "Partly cloudy"}]}],
                    "weather": [{"date": "2026-12-04", "maxtempC": "32", "mintempC": "24", "astronomy": [{"sunrise": "06:58 AM", "sunset": "06:01 PM"}], "hourly": [{"chanceofrain": "10", "weatherDesc": [{"value": "Sunny"}]}]}],
                },
                None,
            )
        return 404, None, "unknown"

    monkeypatch.setattr(engine3, "_get_json", fake_wttr_fallback)
    rep3 = await engine3.get_live_weather("Mumbai", days=3)
    assert rep3.success is True
    assert rep3.provider == "wttr.in"
    assert rep3.temperature_c == 30.0

    # 4) Secret redaction strips query-string API keys
    leaked = "Error calling https://api.weatherapi.com/v1/forecast.json?key=SUPERSECRET999&q=Kolkata"
    assert "SUPERSECRET999" not in redact_secrets(leaked)

    # 5) ToolRegistry pins get_live_weather for English and Hinglish weather queries
    reg = ToolRegistry()
    register_all_tools(reg)
    cats, pinned = reg.select_categories_for_instruction("Kolkata ka mausam kaisa hai aaj?")
    assert "v4_live_data" in cats
    assert "get_live_weather" in pinned
