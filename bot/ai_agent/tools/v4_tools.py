# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V4 — Live World Data, Analytics & Utility Tools      ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from typing import Any, Dict, List

from ..models import GeneratedAttachment, RiskLevel, StepStatus, ToolContext, ToolDefinition, ToolResult
from ..tool_registry import ToolRegistry
from ..v4 import (
    DataAnalyzer,
    LiveDataEngine,
    convert_data_format,
    convert_units,
    render_bar_chart,
    render_histogram_chart,
    render_line_chart,
    scientific_calculate,
    text_crypto_utility,
)

# Shared lightweight stateless engines
_LIVE_ENGINE = LiveDataEngine()


def _get_live_engine(ctx: ToolContext) -> LiveDataEngine:
    bot = getattr(ctx, "bot", None)
    engine = getattr(bot, "ai_v4_live", None) if bot is not None else None
    return engine if isinstance(engine, LiveDataEngine) else _LIVE_ENGINE


def _get_analyzer(ctx: ToolContext) -> DataAnalyzer:
    bot = getattr(ctx, "bot", None)
    analyzer = getattr(bot, "ai_v4_analyzer", None) if bot is not None else None
    if isinstance(analyzer, DataAnalyzer):
        return analyzer
    provider = getattr(getattr(bot, "ai_agent", None), "provider", None) if bot is not None else None
    return DataAnalyzer(provider=provider)


def _attach_to_context(ctx: ToolContext, attachments: List[GeneratedAttachment]) -> None:
    if not attachments:
        return
    bag = getattr(ctx, "_generated_attachments", None)
    if bag is None:
        bag = []
        setattr(ctx, "_generated_attachments", bag)
    bag.extend(attachments)


# ── Tool Handlers ──────────────────────────────────────────────────

async def get_live_weather_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    location = str(args.get("location") or "").strip()
    if not location:
        return ToolResult(
            tool_name="get_live_weather",
            success=False,
            summary="No city or location provided.",
            error="location is required",
            status=StepStatus.FAILED,
        )
    days = max(1, min(7, int(args.get("forecast_days", 3))))
    engine = _get_live_engine(ctx)
    report = await engine.get_live_weather(location, days=days)
    if not report.success:
        return ToolResult(
            tool_name="get_live_weather",
            success=False,
            summary=report.error or f"Could not fetch live weather for `{location}`.",
            error=report.error,
            status=StepStatus.FAILED,
        )
    aqi_txt = f", US AQI {report.aqi_us} ({report.aqi_category})" if report.aqi_us is not None else ""
    uv_txt = f", UV {report.uv_index}" if report.uv_index is not None else ""
    wind_dir_txt = f" {report.wind_dir}" if report.wind_dir else ""
    summary = (
        f"Live weather for **{report.location_name}** (via {report.provider}): {report.condition}, "
        f"{report.temperature_c}°C ({report.temperature_f}°F, feels like {report.feels_like_c}°C), "
        f"humidity {report.humidity_pct}%, wind {report.wind_kmh} km/h{wind_dir_txt}{uv_txt}{aqi_txt}."
    )
    return ToolResult(
        tool_name="get_live_weather",
        success=True,
        summary=summary,
        data={
            "location": report.location_name,
            "timezone": report.timezone_name,
            "condition": report.condition,
            "temperature_c": report.temperature_c,
            "temperature_f": report.temperature_f,
            "feels_like_c": report.feels_like_c,
            "humidity_pct": report.humidity_pct,
            "wind_kmh": report.wind_kmh,
            "wind_dir": report.wind_dir,
            "precipitation_mm": report.precipitation_mm,
            "uv_index": report.uv_index,
            "visibility_km": report.visibility_km,
            "pressure_mb": report.pressure_mb,
            "sunrise": report.sunrise,
            "sunset": report.sunset,
            "aqi_us": report.aqi_us,
            "aqi_category": report.aqi_category,
            "pm25": report.pm25,
            "forecast": report.forecast,
            "observed_at": report.observed_at,
            "provider": report.provider,
            "source": f"{report.provider} Live Weather API",
            "source_url": report.source_url,
        },
        verified=True,
    )


async def get_world_time_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    location = str(args.get("location") or "").strip()
    if not location:
        return ToolResult(
            tool_name="get_world_time",
            success=False,
            summary="No city or timezone provided.",
            error="location is required",
            status=StepStatus.FAILED,
        )
    engine = _get_live_engine(ctx)
    res = await engine.get_world_time(location)
    if not res.success:
        return ToolResult(
            tool_name="get_world_time",
            success=False,
            summary=res.error or f"Could not determine local time for `{location}`.",
            error=res.error,
            status=StepStatus.FAILED,
        )
    return ToolResult(
        tool_name="get_world_time",
        success=True,
        summary=f"Current time in **{res.location}** (`{res.timezone_name}` {res.utc_offset}): **{res.local_time}**.",
        data={
            "location": res.location,
            "timezone": res.timezone_name,
            "local_time": res.local_time,
            "utc_offset": res.utc_offset,
            "iso_time": res.iso_time,
        },
        verified=True,
    )


async def convert_currency_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    try:
        amount = float(args.get("amount", 1.0))
    except (TypeError, ValueError):
        return ToolResult(
            tool_name="convert_currency",
            success=False,
            summary="Invalid numeric amount.",
            error="amount must be numeric",
            status=StepStatus.FAILED,
        )
    from_code = str(args.get("from_currency") or "").strip()
    to_code = str(args.get("to_currency") or "").strip()
    if not from_code or not to_code:
        return ToolResult(
            tool_name="convert_currency",
            success=False,
            summary="Both source and target currency codes are required.",
            error="from_currency and to_currency required",
            status=StepStatus.FAILED,
        )

    engine = _get_live_engine(ctx)
    res = await engine.convert_currency(amount, from_code, to_code)
    if not res.success:
        # Seamless fallback to physical unit conversion if user supplied units (e.g. km -> miles)
        unit_res = convert_units(amount, from_code, to_code)
        if unit_res.success:
            return ToolResult(
                tool_name="convert_currency",
                success=True,
                summary=f"{unit_res.amount:g} {unit_res.from_unit} = **{unit_res.converted:g} {unit_res.to_unit}** ({unit_res.category}).",
                data={
                    "category": unit_res.category,
                    "amount": unit_res.amount,
                    "from": unit_res.from_unit,
                    "to": unit_res.to_unit,
                    "converted": unit_res.converted,
                },
                verified=True,
            )
        return ToolResult(
            tool_name="convert_currency",
            success=False,
            summary=res.error or "Currency conversion failed.",
            error=res.error,
            status=StepStatus.FAILED,
        )

    return ToolResult(
        tool_name="convert_currency",
        success=True,
        summary=(
            f"**{res.amount:,.2f} {res.from_currency} = {res.converted_amount:,.2f} {res.to_currency}** "
            f"(1 {res.from_currency} = {res.rate} {res.to_currency}, as of {res.rate_date})."
        ),
        data={
            "amount": res.amount,
            "from_currency": res.from_currency,
            "to_currency": res.to_currency,
            "converted_amount": res.converted_amount,
            "rate": res.rate,
            "rate_date": res.rate_date,
            "source": res.source,
        },
        verified=True,
    )


async def get_crypto_price_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    coin = str(args.get("coin") or "bitcoin").strip()
    vs = str(args.get("vs_currency") or "usd").strip()
    engine = _get_live_engine(ctx)
    res = await engine.get_crypto_price(coin, vs_currency=vs)
    if not res.success:
        return ToolResult(
            tool_name="get_crypto_price",
            success=False,
            summary=res.error or f"Could not fetch crypto price for `{coin}`.",
            error=res.error,
            status=StepStatus.FAILED,
        )
    chg = f" ({res.change_24h_pct:+.2f}% 24h)" if res.change_24h_pct is not None else ""
    return ToolResult(
        tool_name="get_crypto_price",
        success=True,
        summary=f"**{res.coin_id.title()}**: **{res.price:,.4f} {res.vs_currency.upper()}**{chg}.",
        data={
            "coin_id": res.coin_id,
            "vs_currency": res.vs_currency.upper(),
            "price": res.price,
            "change_24h_pct": res.change_24h_pct,
            "market_cap": res.market_cap,
            "source_url": res.source_url,
        },
        verified=True,
    )


async def get_wikipedia_summary_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    topic = str(args.get("topic") or "").strip()
    if not topic:
        return ToolResult(
            tool_name="get_wikipedia_summary",
            success=False,
            summary="No topic provided.",
            error="topic is required",
            status=StepStatus.FAILED,
        )
    engine = _get_live_engine(ctx)
    res = await engine.get_wikipedia_summary(topic)
    if not res.success:
        return ToolResult(
            tool_name="get_wikipedia_summary",
            success=False,
            summary=res.error or f"No Wikipedia entry found for `{topic}`.",
            error=res.error,
            status=StepStatus.FAILED,
        )
    return ToolResult(
        tool_name="get_wikipedia_summary",
        success=True,
        summary=f"**{res.title}** — {res.summary[:420]}",
        data={
            "title": res.title,
            "description": res.description,
            "summary": res.summary,
            "url": res.url,
        },
        verified=True,
    )


async def get_live_news_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    topic = str(args.get("topic") or "world news").strip()
    limit = max(1, min(10, int(args.get("max_results", 6))))
    engine = _get_live_engine(ctx)
    headlines, err = await engine.get_live_news(topic, limit=limit)
    if not headlines:
        return ToolResult(
            tool_name="get_live_news",
            success=False,
            summary=err or f"No recent headlines found for `{topic}`.",
            error=err or "empty news feed",
            status=StepStatus.FAILED,
        )
    items = [
        {"title": h.title, "source": h.source, "published": h.published, "url": h.url}
        for h in headlines
    ]
    top_preview = "; ".join(f"{h.title} ({h.source})" for h in headlines[:3])
    return ToolResult(
        tool_name="get_live_news",
        success=True,
        summary=f"Fetched {len(headlines)} live headlines for `{topic}`: {top_preview}",
        data={"topic": topic, "headlines": items},
        verified=True,
    )


async def analyze_dataset_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    raw_data = str(args.get("data") or "").strip()
    if not raw_data:
        return ToolResult(
            tool_name="analyze_dataset",
            success=False,
            summary="No dataset text provided.",
            error="data is required",
            status=StepStatus.FAILED,
        )
    source_name = str(args.get("filename") or "dataset.csv").strip()
    group_by = args.get("group_by")
    make_chart = bool(args.get("generate_chart", True))
    analyzer = _get_analyzer(ctx)
    res = analyzer.profile_dataset(
        raw_text=raw_data,
        source_name=source_name,
        group_by=str(group_by).strip() if group_by else None,
        generate_chart=make_chart,
    )
    if not res.success:
        return ToolResult(
            tool_name="analyze_dataset",
            success=False,
            summary=res.error or "Failed to analyze dataset.",
            error=res.error,
            status=StepStatus.FAILED,
        )
    _attach_to_context(ctx, res.attachments)
    return ToolResult(
        tool_name="analyze_dataset",
        success=True,
        summary=f"Analyzed `{res.source_name}`: {res.row_count} rows × {res.column_count} columns ({res.duplicate_rows} duplicates).",
        data={
            "row_count": res.row_count,
            "column_count": res.column_count,
            "duplicate_rows": res.duplicate_rows,
            "columns": [c.to_dict() for c in res.columns[:12]],
            "correlations": res.correlations[:5],
            "group_summary": res.group_summary[:8],
            "markdown_summary": res.summary_markdown,
            "attachments": [a.filename for a in res.attachments],
        },
        verified=True,
    )


async def generate_chart_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    chart_type = str(args.get("chart_type") or "bar").strip().lower()
    title = str(args.get("title") or "Xypher AI V4 Chart").strip()
    y_label = str(args.get("y_label") or "").strip()
    raw_labels = args.get("labels") or []
    raw_values = args.get("values") or []

    try:
        values = [float(v) for v in raw_values]
    except (TypeError, ValueError):
        return ToolResult(
            tool_name="generate_chart",
            success=False,
            summary="Chart values must all be numeric.",
            error="invalid numeric values",
            status=StepStatus.FAILED,
        )
    if not values:
        return ToolResult(
            tool_name="generate_chart",
            success=False,
            summary="Provide at least one numeric value to plot.",
            error="empty values",
            status=StepStatus.FAILED,
        )
    labels = [str(x) for x in raw_labels] if raw_labels else [f"#{i + 1}" for i in range(len(values))]
    if len(labels) < len(values):
        labels.extend(f"#{i + 1}" for i in range(len(labels), len(values)))

    try:
        if chart_type == "line":
            png_bytes = render_line_chart(title=title, labels=labels, values=values, y_label=y_label)
            fname = "line_chart.png"
        elif chart_type == "histogram":
            png_bytes = render_histogram_chart(title=title, values=values, col_name=y_label or "value")
            fname = "histogram_chart.png"
        else:
            png_bytes = render_bar_chart(title=title, labels=labels, values=values, y_label=y_label)
            fname = "bar_chart.png"
    except Exception as exc:
        return ToolResult(
            tool_name="generate_chart",
            success=False,
            summary=f"Chart rendering failed: {exc}",
            error=str(exc),
            status=StepStatus.FAILED,
        )

    _attach_to_context(
        ctx,
        [
            GeneratedAttachment(
                filename=fname,
                content=png_bytes,
                content_type="image/png",
                description=f"{chart_type.title()} chart: {title}",
            )
        ],
    )
    return ToolResult(
        tool_name="generate_chart",
        success=True,
        summary=f"Generated dark-mode PNG {chart_type} chart **`{fname}`** ({len(values)} points) and attached it to the response.",
        data={"filename": fname, "chart_type": chart_type, "points": len(values), "title": title},
        verified=True,
    )


async def convert_data_format_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    raw = str(args.get("data") or "").strip()
    src = str(args.get("source_format") or "json").strip()
    dst = str(args.get("target_format") or "yaml").strip()
    ok, converted, att, err = convert_data_format(raw, src, dst)
    if not ok:
        return ToolResult(
            tool_name="convert_data_format",
            success=False,
            summary=err or "Format conversion failed.",
            error=err,
            status=StepStatus.FAILED,
        )
    if att is not None:
        _attach_to_context(ctx, [att])
    return ToolResult(
        tool_name="convert_data_format",
        success=True,
        summary=f"Converted `{src.upper()}` → `{dst.upper()}` ({len(converted)} chars).",
        data={"source_format": src, "target_format": dst, "preview": converted[:1800]},
        verified=True,
    )


async def scientific_calculate_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    expr = str(args.get("expression") or "").strip()
    from_unit = str(args.get("from_unit") or "").strip()
    to_unit = str(args.get("to_unit") or "").strip()

    if from_unit and to_unit:
        try:
            amt = float(args.get("amount", float(expr) if expr else 1.0))
        except ValueError:
            return ToolResult(
                tool_name="scientific_calculate",
                success=False,
                summary="Invalid amount for unit conversion.",
                error="amount must be numeric",
                status=StepStatus.FAILED,
            )
        ures = convert_units(amt, from_unit, to_unit)
        if not ures.success:
            return ToolResult(
                tool_name="scientific_calculate",
                success=False,
                summary=ures.error or "Unit conversion failed.",
                error=ures.error,
                status=StepStatus.FAILED,
            )
        return ToolResult(
            tool_name="scientific_calculate",
            success=True,
            summary=f"**{ures.amount:g} {ures.from_unit} = {ures.converted:g} {ures.to_unit}** ({ures.category}).",
            data={"amount": ures.amount, "from_unit": ures.from_unit, "to_unit": ures.to_unit, "converted": ures.converted, "category": ures.category},
            verified=True,
        )

    if not expr:
        return ToolResult(
            tool_name="scientific_calculate",
            success=False,
            summary="Provide a math `expression` or unit conversion parameters.",
            error="expression required",
            status=StepStatus.FAILED,
        )
    try:
        answer = scientific_calculate(expr)
    except Exception as exc:
        return ToolResult(
            tool_name="scientific_calculate",
            success=False,
            summary=f"Calculation error: {exc}",
            error=str(exc),
            status=StepStatus.FAILED,
        )
    return ToolResult(
        tool_name="scientific_calculate",
        success=True,
        summary=f"`{expr}` = **`{answer}`**",
        data={"expression": expr, "result": answer},
        verified=True,
    )


async def text_crypto_utility_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    mode = str(args.get("mode") or "").strip()
    text = str(args.get("text") or "")
    length = int(args.get("length", 20) or 20)
    ok, output, err = text_crypto_utility(mode, text, length=length)
    if not ok:
        return ToolResult(
            tool_name="text_crypto_utility",
            success=False,
            summary=err or "Text/crypto utility failed.",
            error=err,
            status=StepStatus.FAILED,
        )
    return ToolResult(
        tool_name="text_crypto_utility",
        success=True,
        summary=f"`{mode}` → `{output[:220]}`",
        data={"mode": mode, "output": output[:1900]},
        verified=True,
    )


# ── Registration ───────────────────────────────────────────────────

def register_v4_tools(registry: ToolRegistry) -> None:
    """Register all 10 Xypher AI V4 live-world-data, analytics, charting & utility tools."""
    registry.register(
        ToolDefinition(
            name="get_live_weather",
            description=(
                "Fetch REAL-TIME live weather, temperature (°C/°F), feels-like, humidity, wind, "
                "US Air Quality Index (AQI), and multi-day forecast for ANY city worldwide. "
                "ALWAYS prefer this tool over web_search for weather or AQI questions."
            ),
            category="v4_live_data",
            risk=RiskLevel.READ,
            mutating=False,
            parameters={
                "type": "object",
                "properties": {
                    "location": {"type": "string", "description": "City name or region (e.g. 'Kolkata', 'Tokyo', 'London, UK')."},
                    "forecast_days": {"type": "integer", "description": "Forecast days 1–7 (default 3)."},
                },
                "required": ["location"],
            },
            handler=get_live_weather_tool,
        )
    )

    registry.register(
        ToolDefinition(
            name="get_world_time",
            description="Get the exact live local time, date, day of week, and UTC offset for any city or IANA timezone worldwide.",
            category="v4_live_data",
            risk=RiskLevel.READ,
            mutating=False,
            parameters={
                "type": "object",
                "properties": {
                    "location": {"type": "string", "description": "City name or IANA timezone (e.g. 'Kolkata', 'New York', 'Asia/Tokyo')."},
                },
                "required": ["location"],
            },
            handler=get_world_time_tool,
        )
    )

    registry.register(
        ToolDefinition(
            name="convert_currency",
            description="Convert between 150+ real-time currencies (e.g. USD to INR, EUR to GBP) using live forex rates, or convert physical units.",
            category="v4_live_data",
            risk=RiskLevel.READ,
            mutating=False,
            parameters={
                "type": "object",
                "properties": {
                    "amount": {"type": "number", "description": "Numeric amount to convert."},
                    "from_currency": {"type": "string", "description": "Source 3-letter currency code (e.g. 'USD', 'INR', 'EUR')."},
                    "to_currency": {"type": "string", "description": "Target 3-letter currency code (e.g. 'INR', 'USD', 'JPY')."},
                },
                "required": ["amount", "from_currency", "to_currency"],
            },
            handler=convert_currency_tool,
        )
    )

    registry.register(
        ToolDefinition(
            name="get_crypto_price",
            description="Fetch live cryptocurrency price, 24h percentage change, and market cap (Bitcoin, Ethereum, Solana, etc.).",
            category="v4_live_data",
            risk=RiskLevel.READ,
            mutating=False,
            parameters={
                "type": "object",
                "properties": {
                    "coin": {"type": "string", "description": "Coin symbol or name (e.g. 'btc', 'eth', 'sol', 'doge', 'bitcoin')."},
                    "vs_currency": {"type": "string", "description": "Quote fiat currency (default 'usd', e.g. 'inr', 'eur')."},
                },
                "required": ["coin"],
            },
            handler=get_crypto_price_tool,
        )
    )

    registry.register(
        ToolDefinition(
            name="get_wikipedia_summary",
            description="Fetch an authoritative Wikipedia encyclopedia summary and link for any person, place, concept, or event.",
            category="v4_live_data",
            risk=RiskLevel.READ,
            mutating=False,
            parameters={
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "description": "Topic or entity name to look up on Wikipedia."},
                },
                "required": ["topic"],
            },
            handler=get_wikipedia_summary_tool,
        )
    )

    registry.register(
        ToolDefinition(
            name="get_live_news",
            description="Fetch real-time breaking news headlines with source names and links for any topic, country, or technology.",
            category="v4_live_data",
            risk=RiskLevel.READ,
            mutating=False,
            parameters={
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "description": "News topic or query (e.g. 'AI technology', 'India', 'cricket')."},
                    "max_results": {"type": "integer", "description": "Number of headlines 1–10 (default 6)."},
                },
                "required": ["topic"],
            },
            handler=get_live_news_tool,
        )
    )

    registry.register(
        ToolDefinition(
            name="analyze_dataset",
            description=(
                "Perform statistical data analysis on CSV, TSV, JSON, or `label: value` datasets: "
                "computes exact mean, median, std, quartiles, IQR outliers, Pearson correlations, group-by breakdown, "
                "and generates a dark-mode PNG chart attachment."
            ),
            category="v4_analytics",
            risk=RiskLevel.READ,
            mutating=False,
            parameters={
                "type": "object",
                "properties": {
                    "data": {"type": "string", "description": "Raw CSV, TSV, JSON array, or `label: value` lines."},
                    "filename": {"type": "string", "description": "Optional dataset filename (e.g. 'sales.csv')."},
                    "group_by": {"type": "string", "description": "Optional categorical column name to group by."},
                    "generate_chart": {"type": "boolean", "description": "Attach an auto-generated PNG chart (default true)."},
                },
                "required": ["data"],
            },
            handler=analyze_dataset_tool,
        )
    )

    registry.register(
        ToolDefinition(
            name="generate_chart",
            description="Generate a high-contrast dark-mode PNG chart (bar, line, or histogram) and attach it directly to the Discord message.",
            category="v4_analytics",
            risk=RiskLevel.READ,
            mutating=False,
            parameters={
                "type": "object",
                "properties": {
                    "chart_type": {"type": "string", "enum": ["bar", "line", "histogram"], "description": "Type of chart to render."},
                    "title": {"type": "string", "description": "Chart title."},
                    "labels": {"type": "array", "items": {"type": "string"}, "description": "Category or x-axis labels."},
                    "values": {"type": "array", "items": {"type": "number"}, "description": "Numeric data values."},
                    "y_label": {"type": "string", "description": "Optional y-axis subtitle."},
                },
                "required": ["title", "values"],
            },
            handler=generate_chart_tool,
        )
    )

    registry.register(
        ToolDefinition(
            name="convert_data_format",
            description="Convert structured data cleanly between JSON, YAML, CSV, and Markdown tables and attach the converted file.",
            category="v4_analytics",
            risk=RiskLevel.READ,
            mutating=False,
            parameters={
                "type": "object",
                "properties": {
                    "data": {"type": "string", "description": "Source structured data text."},
                    "source_format": {"type": "string", "enum": ["json", "yaml", "csv"], "description": "Input format."},
                    "target_format": {"type": "string", "enum": ["json", "yaml", "csv", "markdown"], "description": "Target output format."},
                },
                "required": ["data", "source_format", "target_format"],
            },
            handler=convert_data_format_tool,
        )
    )

    registry.register(
        ToolDefinition(
            name="scientific_calculate",
            description=(
                "Evaluate scientific math expressions safely (`sqrt`, `sin`, `cos`, `tan`, `log`, `log10`, `factorial`, `pi`, `e`, powers) "
                "OR convert physical units (`km`↔`mi`, `C`↔`F`↔`K`, `kg`↔`lb`, `GB`↔`MB`, `km/h`↔`mph`)."
            ),
            category="v4_analytics",
            risk=RiskLevel.READ,
            mutating=False,
            parameters={
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "Math expression (e.g. 'sqrt(144) + sin(pi/2) * 10')."},
                    "amount": {"type": "number", "description": "Numeric amount for unit conversion."},
                    "from_unit": {"type": "string", "description": "Source unit (e.g. 'km', 'c', 'kg', 'gb')."},
                    "to_unit": {"type": "string", "description": "Target unit (e.g. 'mi', 'f', 'lb', 'mb')."},
                },
            },
            handler=scientific_calculate_tool,
        )
    )

    registry.register(
        ToolDefinition(
            name="text_crypto_utility",
            description=(
                "Developer encoding, hashing & generator utility: Base64/Hex/URL encode & decode, "
                "SHA-256/SHA-512/MD5 hashes, UUID v4, secure password generator, and JSON prettifier."
            ),
            category="v4_analytics",
            risk=RiskLevel.READ,
            mutating=False,
            parameters={
                "type": "object",
                "properties": {
                    "mode": {
                        "type": "string",
                        "enum": [
                            "base64_encode", "base64_decode",
                            "hex_encode", "hex_decode",
                            "url_encode", "url_decode",
                            "sha256", "sha512", "md5",
                            "uuid", "password", "json_pretty",
                        ],
                        "description": "Operation mode.",
                    },
                    "text": {"type": "string", "description": "Input text (optional for uuid/password)."},
                    "length": {"type": "integer", "description": "Password length 8–64 (default 20)."},
                },
                "required": ["mode"],
            },
            handler=text_crypto_utility_tool,
        )
    )
