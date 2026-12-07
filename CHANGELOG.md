# Xypher Changelog

All notable changes to **Xypher** are documented in this file and synced with `bot/ai_agent/release_info.py` (used by `/ai changelog`, `>changelog`, and `@Xypher changelogs`).

---

## v3.0B — Components V2, AI Agent & Reliability Upgrade (2026-12) `[LATEST]`

### Native Components V2 Experience
- Added reusable `LayoutView`, container, status, confirmation, media, and embed-conversion builders; migrated major AI, ticket, moderation, leveling, Minecraft, error, changelog, and owner-broadcast surfaces to native Components V2 layouts.
- Preserved rich text, fields, author/thumbnail/image details, and relative timestamps when converting legacy embed data.
- Added V2 regression coverage for interactive ticket actions, changelog selection, AI output, moderation feedback, Minecraft refresh, and broadcast controls.

### Safer Interactive Workflows
- Hardened ticket close/lock/unlock/claim dispatch and closed-ticket control behavior.
- Reworked `/dmall` preview, test-DM, owner confirmation, pause/resume, stop, live progress, and completion into a V2 control flow.
- Kept requester/permission guards on AI approval, report, release, and moderation controls.

### AI Agent & Runtime Reliability
- Expanded the AI Agent approval, execution-report, rollback, project-delivery, and dashboard configuration experience.
- Upgraded the dashboard to Next.js 16, React 19, TypeScript 6, and flat ESLint configuration; migrated async route params, self-hosted variable fonts, and added an npm lockfile for clean `npm ci` installs.
- Updated the Python runtime to discord.py 2.7.1 and Wavelink 3.5.2 (Lavalink v4), moved web search to the maintained `ddgs` client, removed unused/runtime-installed dependencies and an import cycle, and added a hash-locked Python dependency set.
- Full automated test suite: **195 passed, 1 skipped**; dashboard typecheck and production build pass.

---

## v2.3B — Premium Suite, Media Studio & AI Output V5 (2026-12) `[STABLE]`

### Server & User Premium System (`/premium`)
- **Two-Tier Premium Architecture:** Separate **Server Premium** (16-digit `XXXX-XXXX-XXXX-XXXX` SHA-256 salted codes & stackable slots powering 1 server each) and **User Premium** (personal perks following a user across every server).
- **Strict 2-Step Redeem → Activate Flow:**
  - Step 1: Redeem a 16-digit code via `/premium redeem <code>` or the private **Redeem a Code** modal (`RedeemCodeModal`), with automatic prefix message deletion and 5-try / 10-minute cooldown protection.
  - Step 2: Run `/premium activate` (aliases `active`, `apply`, `use`) — **zero parameters, never asks for a code** — displaying both User Premium & Server Premium status, a multi-slot picker dropdown when multiple unused slots exist, automatic plan stacking, and a one-click **Activate on This Server** button right after redeeming.
- **Per-Server Bot Profile (`/premium profile` & `>premium profile`):**
  - Customize Xypher's per-server **Nickname**, **Avatar**, and **Banner** via clean Discord Modals (`PATCH /guilds/{guild_id}/members/@me`).
  - Includes a **free `Reset to default...`** menu (`Nickname`, `Avatar`, `Banner`, `Everything`), a `[Bot Profile]` shortcut on `/premium`, and automatic profile reset on plan expiry.
- **Full Command Suite (1 top-level `/premium` hybrid group → 97/100 global slash cap):**
  - Everyone: `/premium status` (`prem`), `/premium perks`, `/premium redeem`, `/premium activate` (`active`), `/premium check` (`info`, `whois`), `/premium help`.
  - Manage Server: `/premium profile` (`botprofile`, `customize`, `appearance`).
  - User Premium: `/premium noprefix <on|off>` and `>noprefix on/off`.
  - Bot Owner: `/premium create`, `/premium grant`, `/premium add`, `/premium guilds`, `/premium users`, `/premium remove`.
- **Automated 60-Second Expiry Loop (`bot/utils/premium_tasks.py`):** Promotes stacked server plans seamlessly, reverts fully expired guilds to free limits, resets custom server profiles, sends owner/user expiry DMs (catching `discord.Forbidden`), and logs events to `LOG_CHANNEL_ID`.
- **Perk Integrations:** Wired `get_limit()` & `is_user_premium()` into Tickets (`4,000`-char panels, `25` categories, `5` staff pings, claim & close DMs), Timers/Reminders (`25`/user, `365d` horizon), AI Assistant (`1,000` req/day), Reviews (`1,050` chars), Welcome custom images, and Music (`250`-track queue, advanced filters, personal liked playlists).

### Feedback System, Groove Music & Custom Emojis
- Added Components V2 `/feedback` star-rating & review suite and 24+ Groove Music commands (`/groove`, Liked Songs, 24/7 mode, audio filters, Artist Radio, Mood/Similar, Sleep Timer & Speed).
- Upgraded Feedback, Music, Filters, and Premium UI to **100% Xypher custom emojis** and replaced the broken `<:zArrow:1448951532837015643>` ID bot-wide with `<a:ArrowRed:1448951520077811806>`.
- Consolidated slash commands safely under Discord's 100 global slash command limit (`97 / 100`).

### AI Media Studio & Output Engine V5
- Built-in PNG Banner, Logo, Animated GIF, and AI Image studio (`/ai banner`, `/ai logo`, `/ai gif`, `/ai image`).
- Xypher AI Output Engine V5 with crisp monospace tables, humanized Unicode math, interactive action bar (`Export Code (.zip)`, `TL;DR`, `Deep Dive`, `Save .md`, `Plain Text`), `/ai output`, `/ai rewrite`, `/ai compare`, and interactive `/ai changelog`.

---

## v2.2 — Live Intelligence, Honeypot & Global Broadcast (2026-11) `[STABLE]`
- Multi-provider live weather, AQI, forex, crypto, news & Wikipedia data engine.
- CSV/JSON Data Analyzer with dark-mode PNG charts (`/ai data`, `/ai chart`).
- Honeypot anti-raid security trap (`/honeypot activate`) and Owner cross-server `/dmall`.

---

## v2.1 — Autonomous Coding & Research Studio (2026-10) `[LEGACY]`
- Multi-file project & ZIP builder (`/ai create`, `/ai zip`), isolated Docker sandbox (`/ai run`), deep web research (`/ai research`), and read-only GitHub inspector (`/ai github`).

---

## v2.0 — Autonomous Server Agent (2026-09) `[LEGACY]`
- 80+ Discord server management tools with natural-language `@Xypher` routing, smart confirmations, one-click `/ai undo` rollback, and scoped guild memory.
