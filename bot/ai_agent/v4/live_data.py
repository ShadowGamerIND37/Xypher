# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V4 — Real-Time World Data Engine                     ║
# ║   Weather • World Time • Forex • Crypto • Wikipedia • Live News  ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote
from zoneinfo import ZoneInfo, available_timezones

import aiohttp

from ..security import redact_secrets

logger = logging.getLogger("xypher.ai_agent.v4.live_data")

_USER_AGENT = "XypherAI-V4/4.0 (+https://github.com/ShadowGamerIND37/Xypher)"

# WMO Weather interpretation codes -> human description
_WMO_CODES: Dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

_CRYPTO_ALIASES: Dict[str, str] = {
    "btc": "bitcoin",
    "eth": "ethereum",
    "sol": "solana",
    "bnb": "binancecoin",
    "xrp": "ripple",
    "ada": "cardano",
    "doge": "dogecoin",
    "usdt": "tether",
    "usdc": "usd-coin",
    "ton": "the-open-network",
    "matic": "matic-network",
    "pol": "polygon-ecosystem-token",
    "dot": "polkadot",
    "ltc": "litecoin",
    "avax": "avalanche-2",
    "shib": "shiba-inu",
    "trx": "tron",
    "link": "chainlink",
}

_COMMON_TZ_ALIASES: Dict[str, str] = {
    "utc": "UTC",
    "gmt": "UTC",
    "ist": "Asia/Kolkata",
    "india": "Asia/Kolkata",
    "kolkata": "Asia/Kolkata",
    "mumbai": "Asia/Kolkata",
    "delhi": "Asia/Kolkata",
    "est": "America/New_York",
    "edt": "America/New_York",
    "pst": "America/Los_Angeles",
    "pdt": "America/Los_Angeles",
    "cst": "America/Chicago",
    "cet": "Europe/Berlin",
    "bst": "Europe/London",
    "jst": "Asia/Tokyo",
    "aest": "Australia/Sydney",
}


@dataclass
class WeatherReport:
    success: bool
    location_name: str = ""
    country: str = ""
    latitude: float = 0.0
    longitude: float = 0.0
    timezone_name: str = ""
    temperature_c: float = 0.0
    temperature_f: float = 0.0
    feels_like_c: float = 0.0
    humidity_pct: int = 0
    wind_kmh: float = 0.0
    precipitation_mm: float = 0.0
    condition: str = ""
    aqi_us: Optional[int] = None
    pm25: Optional[float] = None
    forecast: List[Dict[str, Any]] = field(default_factory=list)
    observed_at: str = ""
    source_url: str = "https://open-meteo.com/"
    error: Optional[str] = None

    @property
    def aqi_category(self) -> str:
        if self.aqi_us is None:
            return "Unknown"
        if self.aqi_us <= 50:
            return "Good"
        if self.aqi_us <= 100:
            return "Moderate"
        if self.aqi_us <= 150:
            return "Unhealthy for Sensitive Groups"
        if self.aqi_us <= 200:
            return "Unhealthy"
        if self.aqi_us <= 300:
            return "Very Unhealthy"
        return "Hazardous"


@dataclass
class WorldTimeResult:
    success: bool
    location: str = ""
    timezone_name: str = ""
    local_time: str = ""
    utc_offset: str = ""
    iso_time: str = ""
    error: Optional[str] = None


@dataclass
class CurrencyConversionResult:
    success: bool
    amount: float = 0.0
    from_currency: str = ""
    to_currency: str = ""
    converted_amount: float = 0.0
    rate: float = 0.0
    rate_date: str = ""
    source: str = ""
    error: Optional[str] = None


@dataclass
class CryptoPriceResult:
    success: bool
    coin_id: str = ""
    vs_currency: str = "usd"
    price: float = 0.0
    change_24h_pct: Optional[float] = None
    market_cap: Optional[float] = None
    source_url: str = "https://www.coingecko.com/"
    error: Optional[str] = None


@dataclass
class WikiSummaryResult:
    success: bool
    title: str = ""
    summary: str = ""
    description: str = ""
    url: str = ""
    thumbnail_url: Optional[str] = None
    error: Optional[str] = None


@dataclass
class NewsHeadline:
    title: str
    url: str
    source: str
    published: str


class LiveDataEngine:
    """Zero-API-key real-time data engine (weather, world time, forex, crypto, Wikipedia, news)."""

    def __init__(self, timeout_seconds: float = 10.0):
        self.timeout_seconds = timeout_seconds

    async def _get_json(self, url: str, params: Optional[Dict[str, Any]] = None) -> tuple[int, Any, Optional[str]]:
        timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
        headers = {"User-Agent": _USER_AGENT, "Accept": "application/json"}
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url, params=params, headers=headers) as resp:
                    if resp.status != 200:
                        text = await resp.text()
                        return resp.status, None, f"HTTP {resp.status}: {text[:160]}"
                    return resp.status, await resp.json(), None
        except Exception as exc:
            return 0, None, redact_secrets(str(exc))[:180]

    async def _geocode_city(self, location: str) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
        clean = (location or "").strip()
        if not clean:
            return None, "Location cannot be empty."
        status, data, err = await self._get_json(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": clean, "count": 3, "language": "en", "format": "json"},
        )
        if err or not isinstance(data, dict):
            return None, f"Geocoding failed: {err or 'unavailable'}"
        results = data.get("results") or []
        if not results:
            return None, f"Could not find location `{clean}`."
        return results[0], None

    async def get_live_weather(self, location: str, days: int = 3) -> WeatherReport:
        """Fetch live weather, air quality (US AQI), and multi-day forecast via Open-Meteo."""
        place, err = await self._geocode_city(location)
        if err or not place:
            return WeatherReport(success=False, error=err or "Location not found.")

        lat = float(place["latitude"])
        lon = float(place["longitude"])
        city_name = str(place.get("name") or location)
        admin = str(place.get("admin1") or "")
        country = str(place.get("country") or "")
        full_name = ", ".join(p for p in (city_name, admin, country) if p)
        forecast_days = max(1, min(int(days or 3), 7))

        status, data, werr = await self._get_json(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "timezone": "auto",
                "forecast_days": forecast_days,
            },
        )
        if werr or not isinstance(data, dict) or not data.get("current"):
            return WeatherReport(success=False, location_name=full_name, error=f"Weather API error: {werr or 'no data'}")

        cur = data["current"]
        temp_c = float(cur.get("temperature_2m", 0.0))
        feels_c = float(cur.get("apparent_temperature", temp_c))
        humidity = int(cur.get("relative_humidity_2m", 0))
        wind = float(cur.get("wind_speed_10m", 0.0))
        precip = float(cur.get("precipitation", 0.0))
        code = int(cur.get("weather_code", 0))
        condition = _WMO_CODES.get(code, f"Weather code {code}")

        # Best-effort Air Quality fetch (never fails main weather report)
        aqi_us: Optional[int] = None
        pm25: Optional[float] = None
        _, aq_data, _ = await self._get_json(
            "https://air-quality-api.open-meteo.com/v1/air-quality",
            params={"latitude": lat, "longitude": lon, "current": "us_aqi,pm2_5", "timezone": "auto"},
        )
        if isinstance(aq_data, dict) and isinstance(aq_data.get("current"), dict):
            if aq_data["current"].get("us_aqi") is not None:
                aqi_us = int(aq_data["current"]["us_aqi"])
            if aq_data["current"].get("pm2_5") is not None:
                pm25 = float(aq_data["current"]["pm2_5"])

        daily = data.get("daily") or {}
        dates = daily.get("time") or []
        maxs = daily.get("temperature_2m_max") or []
        mins = daily.get("temperature_2m_min") or []
        codes = daily.get("weather_code") or []
        rain_probs = daily.get("precipitation_probability_max") or []

        forecast: List[Dict[str, Any]] = []
        for idx, day_str in enumerate(dates):
            forecast.append(
                {
                    "date": day_str,
                    "max_c": maxs[idx] if idx < len(maxs) else None,
                    "min_c": mins[idx] if idx < len(mins) else None,
                    "condition": _WMO_CODES.get(int(codes[idx]), "Unknown") if idx < len(codes) and codes[idx] is not None else "Unknown",
                    "rain_chance_pct": rain_probs[idx] if idx < len(rain_probs) else None,
                }
            )

        return WeatherReport(
            success=True,
            location_name=full_name,
            country=country,
            latitude=lat,
            longitude=lon,
            timezone_name=str(data.get("timezone") or place.get("timezone") or "UTC"),
            temperature_c=round(temp_c, 1),
            temperature_f=round(temp_c * 9.0 / 5.0 + 32.0, 1),
            feels_like_c=round(feels_c, 1),
            humidity_pct=humidity,
            wind_kmh=round(wind, 1),
            precipitation_mm=round(precip, 1),
            condition=condition,
            aqi_us=aqi_us,
            pm25=round(pm25, 1) if pm25 is not None else None,
            forecast=forecast,
            observed_at=str(cur.get("time") or ""),
        )

    async def get_world_time(self, location_or_tz: str) -> WorldTimeResult:
        """Resolve any IANA timezone, common alias, or city name to exact live local time."""
        raw = (location_or_tz or "").strip()
        if not raw:
            return WorldTimeResult(success=False, error="Provide a city or timezone (e.g. `Kolkata`, `Asia/Tokyo`, `UTC`).")

        tz_name: Optional[str] = None
        display_loc = raw

        low = raw.lower()
        if low in _COMMON_TZ_ALIASES:
            tz_name = _COMMON_TZ_ALIASES[low]
        elif raw in available_timezones():
            tz_name = raw
        else:
            # Case-insensitive match against IANA timezones
            for candidate in available_timezones():
                if candidate.lower() == low or candidate.lower().endswith("/" + low.replace(" ", "_")):
                    tz_name = candidate
                    break

        if tz_name is None:
            place, err = await self._geocode_city(raw)
            if place and place.get("timezone"):
                tz_name = str(place["timezone"])
                display_loc = ", ".join(p for p in (place.get("name"), place.get("country")) if p)
            else:
                return WorldTimeResult(success=False, error=err or f"Could not resolve timezone for `{raw}`.")

        try:
            tz = ZoneInfo(tz_name)
            now_local = datetime.now(timezone.utc).astimezone(tz)
            offset = now_local.strftime("%z")
            offset_fmt = f"UTC{offset[:3]}:{offset[3:]}" if len(offset) == 5 else "UTC"
            return WorldTimeResult(
                success=True,
                location=display_loc,
                timezone_name=tz_name,
                local_time=now_local.strftime("%A, %B %d, %Y • %I:%M:%S %p"),
                utc_offset=offset_fmt,
                iso_time=now_local.isoformat(),
            )
        except Exception as exc:
            return WorldTimeResult(success=False, error=f"Timezone lookup failed: {exc}")

    async def convert_currency(self, amount: float, from_currency: str, to_currency: str) -> CurrencyConversionResult:
        """Convert currencies using live exchange rates (Frankfurter + Open ER-API fallback)."""
        src = (from_currency or "").strip().upper()
        dst = (to_currency or "").strip().upper()
        if len(src) != 3 or len(dst) != 3 or not src.isalpha() or not dst.isalpha():
            return CurrencyConversionResult(success=False, error="Currency codes must be 3-letter ISO codes (e.g. `USD`, `INR`, `EUR`).")
        if src == dst:
            return CurrencyConversionResult(
                success=True,
                amount=amount,
                from_currency=src,
                to_currency=dst,
                converted_amount=round(amount, 4),
                rate=1.0,
                rate_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                source="identity",
            )

        # Primary: Frankfurter (ECB official rates)
        _, data, _ = await self._get_json(
            "https://api.frankfurter.app/latest",
            params={"amount": amount, "from": src, "to": dst},
        )
        if isinstance(data, dict) and isinstance(data.get("rates"), dict) and dst in data["rates"]:
            converted = float(data["rates"][dst])
            rate = (converted / amount) if amount else 0.0
            return CurrencyConversionResult(
                success=True,
                amount=amount,
                from_currency=src,
                to_currency=dst,
                converted_amount=round(converted, 4),
                rate=round(rate, 6),
                rate_date=str(data.get("date") or ""),
                source="Frankfurter (ECB)",
            )

        # Fallback: Open Exchange Rates (covers 160+ global currencies)
        _, data2, err2 = await self._get_json(f"https://open.er-api.com/v6/latest/{src}")
        if isinstance(data2, dict) and data2.get("result") == "success":
            rates = data2.get("rates") or {}
            if dst in rates:
                rate = float(rates[dst])
                return CurrencyConversionResult(
                    success=True,
                    amount=amount,
                    from_currency=src,
                    to_currency=dst,
                    converted_amount=round(amount * rate, 4),
                    rate=round(rate, 6),
                    rate_date=str(data2.get("time_last_update_utc") or ""),
                    source="Open ER-API",
                )

        return CurrencyConversionResult(
            success=False,
            error=f"Could not fetch live exchange rate for `{src}` → `{dst}` ({err2 or 'unsupported currency'}).",
        )

    async def get_crypto_price(self, coin: str, vs_currency: str = "usd") -> CryptoPriceResult:
        """Fetch live cryptocurrency price, 24h change, and market cap via CoinGecko."""
        raw = (coin or "").strip().lower()
        if not raw:
            return CryptoPriceResult(success=False, error="Coin symbol or name is required (e.g. `btc`, `eth`, `solana`).")
        coin_id = _CRYPTO_ALIASES.get(raw, raw)
        vs = (vs_currency or "usd").strip().lower()

        _, data, err = await self._get_json(
            "https://api.coingecko.com/api/v3/simple/price",
            params={
                "ids": coin_id,
                "vs_currencies": vs,
                "include_24hr_change": "true",
                "include_market_cap": "true",
            },
        )
        if err or not isinstance(data, dict) or coin_id not in data or vs not in data[coin_id]:
            return CryptoPriceResult(
                success=False,
                coin_id=coin_id,
                vs_currency=vs,
                error=f"Could not fetch live crypto data for `{coin}` in `{vs.upper()}` ({err or 'not found'}).",
            )

        entry = data[coin_id]
        return CryptoPriceResult(
            success=True,
            coin_id=coin_id,
            vs_currency=vs,
            price=float(entry[vs]),
            change_24h_pct=round(float(entry[f"{vs}_24h_change"]), 2) if entry.get(f"{vs}_24h_change") is not None else None,
            market_cap=float(entry[f"{vs}_market_cap"]) if entry.get(f"{vs}_market_cap") is not None else None,
            source_url=f"https://www.coingecko.com/en/coins/{coin_id}",
        )

    async def get_wikipedia_summary(self, topic: str) -> WikiSummaryResult:
        """Fetch verified Wikipedia summary & link via official Wikipedia REST API."""
        clean = (topic or "").strip()
        if not clean:
            return WikiSummaryResult(success=False, error="Topic cannot be empty.")

        slug = quote(clean.replace(" ", "_"))
        status, data, _ = await self._get_json(f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}")

        # If exact title misses, resolve top search hit first
        if status != 200 or not isinstance(data, dict) or data.get("type") == "https://mediawiki.org/wiki/HyperSwitch/errors/not_found":
            _, sdata, serr = await self._get_json(
                "https://en.wikipedia.org/w/api.php",
                params={"action": "query", "list": "search", "srsearch": clean, "srlimit": "1", "format": "json"},
            )
            hits = ((sdata or {}).get("query") or {}).get("search") or [] if isinstance(sdata, dict) else []
            if not hits:
                return WikiSummaryResult(success=False, error=f"No Wikipedia article found for `{clean}` ({serr or 'no matches'}).")
            best_title = str(hits[0]["title"])
            status, data, err2 = await self._get_json(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(best_title.replace(' ', '_'))}"
            )
            if status != 200 or not isinstance(data, dict):
                return WikiSummaryResult(success=False, error=f"Wikipedia fetch failed: {err2 or f'HTTP {status}'}")

        page_url = ((data.get("content_urls") or {}).get("desktop") or {}).get("page") or ""
        thumb = (data.get("thumbnail") or {}).get("source")
        return WikiSummaryResult(
            success=True,
            title=str(data.get("title") or clean),
            description=str(data.get("description") or ""),
            summary=str(data.get("extract") or "")[:2500],
            url=str(page_url),
            thumbnail_url=str(thumb) if thumb else None,
        )

    async def _get_text(self, url: str, params: Optional[Dict[str, Any]] = None) -> tuple[int, str, Optional[str]]:
        timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
        headers = {"User-Agent": _USER_AGENT}
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url, params=params, headers=headers) as resp:
                    text = await resp.text()
                    if resp.status != 200:
                        return resp.status, "", f"HTTP {resp.status}: {text[:160]}"
                    return resp.status, text, None
        except Exception as exc:
            return 0, "", redact_secrets(str(exc))[:180]

    async def get_live_news(self, topic: str, limit: int = 5) -> tuple[List[NewsHeadline], Optional[str]]:
        """Fetch real-time news headlines via Google News RSS."""
        clean = (topic or "").strip()
        if not clean:
            return [], "Topic cannot be empty."
        count = max(1, min(int(limit or 5), 10))
        params = {"q": clean, "hl": "en-US", "gl": "US", "ceid": "US:en"}
        try:
            status, xml_text, err = await self._get_text("https://news.google.com/rss/search", params=params)
            if err or status != 200 or not xml_text:
                return [], f"News feed unavailable ({err or f'HTTP {status}'})"
            root = ET.fromstring(xml_text)
            items: List[NewsHeadline] = []
            for item in root.findall(".//item")[:count]:
                title = (item.findtext("title") or "").strip()[:160]
                url = (item.findtext("link") or "").strip()
                pub = (item.findtext("pubDate") or "").strip()
                src_el = item.find("source")
                src = src_el.text.strip() if src_el is not None and src_el.text else "News"
                if title and url:
                    items.append(NewsHeadline(title=title, url=url, source=src, published=pub))
            if not items:
                return [], f"No recent headlines found for `{clean}`."
            return items, None
        except Exception as exc:
            return [], f"News lookup failed: {redact_secrets(str(exc))[:160]}"
