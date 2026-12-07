<div align="center">

```
███████╗██╗   ██╗██████╗  ██████╗ ██╗  ██╗
╚══███╔╝╚██╗ ██╔╝██╔══██╗██╔═══██╗╚██╗██╔╝
  ███╔╝  ╚████╔╝ ██████╔╝██║   ██║ ╚███╔╝ 
 ███╔╝    ╚██╔╝  ██╔══██╗██║   ██║ ██╔██╗ 
███████╗   ██║   ██║  ██║╚██████╔╝██╔╝ ██╗
╚══════╝   ╚═╝   ╚═╝  ╚═╝ ╚═════╝ ╚═╝  ╚═╝
```

<h3>Xypher™ Bot — Python Discord Bot + FastAPI Backend</h3>

<a href="https://nexiohost.in"><img src="https://img.shields.io/badge/⭐%20PREMIUM%20HOSTING-NexioHost-FFD700?style=for-the-badge&labelColor=1a1a2e&color=FFD700&logoColor=FFD700"/></a>

<p>
  <a href="https://python.org"><img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white"/></a>
  <a href="https://fastapi.tiangolo.com"><img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white"/></a>
  <a href="https://discordpy.readthedocs.io"><img src="https://img.shields.io/badge/Discord.py-v2-5865F2?style=for-the-badge&logo=discord&logoColor=white"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-red?style=for-the-badge"/></a>
</p>
<p>
  <a href="https://discord.com/oauth2/authorize?client_id=1569652832049832036&permissions=8&integration_type=0&scope=bot"><img src="https://img.shields.io/badge/Invite-Xypher_Bot-5865F2?style=for-the-badge&logo=discord&logoColor=white"/></a>
  <a href="https://discord.gg/hp3Z8GZeef"><img src="https://img.shields.io/badge/Discord-Support_Server-5865F2?style=for-the-badge&logo=discord&logoColor=white"/></a>
  <a href="https://youtube.com/@ShadowGamerIND"><img src="https://img.shields.io/badge/YouTube-ShadowGamerIND-FF0000?style=for-the-badge&logo=youtube&logoColor=white"/></a>
  <a href="https://github.com/ShadowGamerIND"><img src="https://img.shields.io/badge/GitHub-ShadowGamerIND-181717?style=for-the-badge&logo=github&logoColor=white"/></a>
</p>

</div>

---

## ✦ Overview

This folder contains the Xypher™ Discord bot built on `discord.py v2` alongside a `FastAPI` backend that powers the web dashboard. Everything runs from a single `python Xypher.py` command.

```
bot/
├── ai_agent/              AI Agent V2 (autonomous planner, tools, memory, approvals, audit)
│   └── tools/             inspection, channels, categories, roles, permissions, messages, moderation, server
├── api/                   FastAPI backend (routes, schemas, db manager)
│   └── routes/            /bot  /guilds (incl. /ai-agent*)  /admin
├── cogs/
│   ├── antinuke/          Antinuke protection event listeners
│   ├── automod/           Automod enforcement event listeners
│   ├── commands/          All slash & prefix command modules (incl. upgraded ai.py)
│   ├── events/            General Discord event listeners
│   ├── moderation/        Moderation action modules
│   └── xypher/            Core Xypher™ feature cogs
├── core/                  Bot client, context, cog base classes
├── games/                 Standalone game logic + button views
├── utils/                 Emoji, AI utils, config loader, tools, sync, Cloudflare tunnel
├── assets/                Fonts, backgrounds, GIFs
├── config.yml             Bot + AI_AGENT default configuration
└── Xypher.py              Entry point
```

---

## ✦ Features

<table>
<tr>
<td width="50%">

**🛡️ Antinuke**
- Mass ban, kick, channel & role flood detection
- Webhook abuse, bot add, prune protection
- Anti-member update
- Whitelist / unwhitelist system
- Emergency lockdown mode

</td>
<td width="50%">

**🤖 Automod**
- Anti-spam, anti-caps, anti-links
- Anti-invites, mass mention, emoji spam
- Fully configurable per server
- Works alongside Discord's native automod

</td>
</tr>
<tr>
<td>

**🎵 Music**
- Lavalink v4 powered playback
- YouTube, SoundCloud, JioSaavn support
- Queue, loop, shuffle, autoplay
- Seek, rewind, forward controls

</td>
<td>

**⚙️ Moderation**
- Ban, kick, mute, warn, lock, jail
- Snipe, message management
- Full logging system
- Reaction roles, vanity roles, invite tracker

</td>
</tr>
<tr>
<td>

**🎉 Engagement**
- Leveling & XP with leaderboard
- Birthday tracker
- Counting, AFK, autorole, autoresponder
- Sticky messages, booster perks, giveaways

</td>
<td>

**🎮 Games**
- Chess, Battleship, Connect Four
- Wordle, Typeracer, 2048, Memory
- Reaction test, RPS, Tic-tac-toe
- Country guess, Number slider, Lights out

</td>
</tr>
<tr>
<td>

**🌐 API Backend**
- FastAPI with API key auth
- SlowAPI rate limiting
- Structured JSON request logging
- CORS configured for your dashboard domain
- `CORS_ORIGINS` env var for extra domains

</td>
<td>

**🔧 Developer**
- Jishaku eval support
- Application emoji auto-sync
- Slash + prefix commands
- Cloudflare Tunnel via pycloudflared — zero system installs, unlimited traffic
- Single `OWNER_IDS` env var controls all permission checks
- ShadowGamerIND watermark on every source file

</td>
</tr>
</table>

---

## ✦ Prerequisites

| Requirement | Notes |
|---|---|
| Python 3.11+ | — |
| Lavalink v4 node | for music features |
| Discord bot token | from Developer Portal |
| Cloudflare account (free) | for HTTPS tunnel — browser setup only |

---

## ✦ Setup

### 1 — Install dependencies

```bash
python -m venv .venv

# Windows (from the repository root)
.venv\Scripts\activate
python -m pip install --require-hashes -r requirements.lock

# Linux / macOS (from the repository root)
source .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
```

For container panels that install `requirements.txt` from a bot-only deployment, use the standalone `bot/requirements.txt`; it does not reference a parent-directory requirements file.

### 2 — Configure environment

Create a `.env` file (copy from `.env.example`):

```env
# ── Core ──────────────────────────────────────────────────────────
TOKEN              = your_discord_bot_token
brand_name         = 'Xypher™'

# ── Owner IDs (comma-separated — no code changes needed) ──────────
OWNER_IDS          = YOUR_DISCORD_USER_ID

# ── Lavalink ──────────────────────────────────────────────────────
LAVALINK_HOST      = "your-lavalink-host"
LAVALINK_PASSWORD  = "your_password"
LAVALINK_SECURE    = "true"
LAVALINK_PORT      = ""

# ── Emoji Sync ────────────────────────────────────────────────────
EMOJI_SYNC         = "true"

# ── API / Dashboard Backend ───────────────────────────────────────
API_ENABLED        = "true"
API_PORT           = "8000"
DASHBOARD_API_KEY  = "change_this_to_a_strong_secret"
CORS_ORIGINS       = ""

# ── Cloudflare Tunnel ─────────────────────────────────────────────
TUNNEL_ENABLED     = "true"
CF_TUNNEL_TOKEN    = "your_tunnel_token"
CF_TUNNEL_URL      = "https://api.yourdomain.com"

# ── Webhooks ──────────────────────────────────────────────────────
WEBHOOK_URL        = "https://discord.com/api/webhooks/..."
```

### 3 — Run

```bash
python Xypher.py
```

---

## ✦ Environment Reference

| Variable | Default | Description |
|---|---|---|
| `TOKEN` | — | Discord bot token |
| `OWNER_IDS` | — | Comma-separated owner Discord user IDs |
| `LAVALINK_HOST` | — | Lavalink server hostname (no protocol) |
| `LAVALINK_PASSWORD` | — | Lavalink password |
| `LAVALINK_SECURE` | `true` | `true` = HTTPS, `false` = HTTP |
| `LAVALINK_PORT` | _(empty)_ | Port — only when `LAVALINK_SECURE=false` |
| `EMOJI_SYNC` | `true` | Auto-sync application emojis on startup |
| `API_ENABLED` | `true` | Start the FastAPI dashboard backend |
| `API_PORT` | `8000` | Port the backend listens on |
| `DASHBOARD_API_KEY` | — | Shared secret between bot API and dashboard |
| `CORS_ORIGINS` | _(empty)_ | Extra CORS-allowed origins, comma-separated |
| `WEBHOOK_URL` | — | Discord webhook for command logs |
| `TUNNEL_ENABLED` | `true` | Expose API over HTTPS via Cloudflare Tunnel |
| `CF_TUNNEL_TOKEN` | — | Token from Cloudflare Zero Trust dashboard |
| `CF_TUNNEL_URL` | — | Your permanent public URL |
| `GROQ_API_KEY` | — | Groq API key for AI chat and AI Agent V2 |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Default Groq model for AI Agent V2 |
| `AI_AGENT_ENABLED` | `true` | Enable/disable AI Agent V2 globally |
| `AI_AGENT_POLICY` | `smart` | Default execution policy (`smart`, `always_confirm`, `auto_safe`, `read_only`) |
| `AI_AGENT_MAX_TOOL_CALLS` | `15` | Max tool invocations per user request |
| `AI_AGENT_MAX_PLAN_STEPS` | `20` | Max queued actions in a confirmation plan |
| `AI_AGENT_MAX_EXECUTION_SECONDS` | `90` | Hard timeout per agent request |
| `AI_AGENT_APPROVAL_TTL_SECONDS` | `300` | Pending confirmation expiration window |
| `AI_AGENT_RATE_LIMIT_PER_MINUTE` | `15` | Per-user agent request rate limit per guild |
| `AI_AGENT_MEMORY_ENABLED` | `true` | Enable guild+user isolated agent memory |
| `INTERNET_ACCESS` | `true` | Allow AI web search tool |

---

## ✦ AI Agent V2 Architecture & Testing

`bot/ai_agent/` provides autonomous Discord server management with:
- **Groq native tool calling** (`provider.py`) with retries, capability fallback, and malformed JSON recovery
- **40+ validated Discord tools** (`tools/`) covering inspection, channels, categories, roles, permissions, messages, moderation (integrated with `db/warn.db`), webhooks, emojis, invites, and server settings
- **Smart Confirmation & Approval Security** (`approvals.py`, `permissions.py`, `security.py`) enforcing Discord user/bot permissions, role hierarchy, anti-privilege-escalation, prompt-injection isolation, plan hashing, expiry, and single-use execution
- **SQLite Persistence & Rollback** (`database.py`, `memory.py`, `audit.py`) storing guild settings, isolated conversation/entity memory, approvals, audit logs, and undoable operation snapshots in `db/ai_agent.db` (separate from `db/ai_data.db`)

Run the automated test suite from the repository root:

```bash
pytest -v
```

---

## ✦ HTTPS Tunnel (Cloudflare)

Uses **pycloudflared** — downloads the `cloudflared` binary automatically on first run. No system installs, no CLI, works on Pterodactyl and any Python host.

**Why Cloudflare over ngrok:**

| | Cloudflare Tunnel | ngrok free |
|---|---|---|
| Bandwidth | Unlimited | 1 GB/month |
| Requests | Unlimited | 10k/month |
| URL stability | Permanent | Permanent (1 domain) |
| System install | ❌ Not needed | ❌ Not needed |
| Cost | Free | Free |

**Setup (browser only — no CLI needed):**

1. Go to [one.dash.cloudflare.com](https://one.dash.cloudflare.com) → **Networks → Tunnels → Create a tunnel**
2. Choose **Cloudflared**, name it (e.g. `xypher-api`), save
3. On **Install connector**, copy the token from the command shown:
   ```
   cloudflared tunnel run --token <COPY_THIS_TOKEN>
   ```
4. On **Public Hostname** tab → add a hostname:
   - Subdomain: `api` · Domain: `yourdomain.com` · Service: `http://localhost:8000`
5. Add to `.env`:
   ```env
   CF_TUNNEL_TOKEN = "eyJhIjoiXXXX..."
   CF_TUNNEL_URL   = "https://api.yourdomain.com"
   ```

On every startup the console prints:
```
◈ Tunnel: cloudflared binary ready — starting tunnel on port 8000…
◈ Tunnel: API is live at  https://api.yourdomain.com
  ↳ NEXT_PUBLIC_API_URL = https://api.yourdomain.com/api/v1
```

Set `TUNNEL_ENABLED=false` to disable.

---

## ✦ Emoji Sync

When `EMOJI_SYNC=true`, the bot syncs application emojis on every startup:

| Event | Action |
|---|---|
| New emoji found | Uploaded to application, ID written to `emoji.py` |
| Stale ID detected | `emoji.py` patched automatically |
| No changes | Sync completes instantly, no restart |
| After any patch | Bot restarts so fresh IDs are live |

---

## ✦ Deployment

Upload the entire `bot/` folder to your host and set the start command to:

```bash
python Xypher.py
```

`pycloudflared` downloads the binary on first run — no extra steps on any host.

> Recommended free hosts: Render · Railway · Fly.io · Pterodactyl
>
> ⭐ **[NexioHost](https://nexiohost.in)** — Premium bot hosting, built for Discord bots. Fast, reliable, and affordable.

---

## ✦ Troubleshooting

| Problem | Fix |
|---|---|
| Bot fails to start | Check `TOKEN` and gateway intents in Developer Portal |
| Music not working | Verify `LAVALINK_HOST`, `LAVALINK_SECURE`, `LAVALINK_PORT` |
| Dashboard can't reach API | Check `API_ENABLED=true` and `NEXT_PUBLIC_API_URL` in dashboard |
| CORS errors | Add your Vercel URL to `CORS_ORIGINS` in `.env` |
| Emojis showing as plain text | Keep `EMOJI_SYNC=true`, restart the bot, and check its startup logs; the sync repairs the emoji ID/name/animation markup and Premium uses the synced catalog IDs. |

---

## ✦ Xypher AI V3 (Autonomous Coding, Files, Research, Sandbox & Discord Management)

Xypher AI V3 extends AI Agent V2 (`bot/ai_agent/`) with an autonomous software engineering, file/ZIP generation, safe Docker execution, internet research, read-only GitHub analysis, multimodal document understanding, and scoped Server/User/Project memory system — while keeping all V2 server management tools (70 total registered tools), Smart Confirmation approvals, rollback/undo, and audit logs fully intact.

### V3 Commands

| Command | Description |
|---|---|
| `ai` | Open the Xypher AI V3 Command Hub |
| `ai code <lang> <description>` | Generate syntax-validated code + Discord file attachment + **Run in Sandbox** / **Save to Project Memory** buttons |
| `ai create <project prompt>` | Multi-step autonomous project builder (plan → generate → AST/JSON/YAML/XML validate → auto-repair → ZIP) with live progress embed |
| `ai zip <prompt or upload ZIP>` | Generate a complete project packaged as a ZIP, or safely inspect an uploaded `.zip` archive |
| `ai debug [traceback/problem]` | Diagnose tracebacks, pasted code, uploaded source files, or uploaded ZIP projects; outputs root cause, fixed files & `.patch` |
| `ai run <python\|node> <code>` | Execute Python or Node.js code strictly inside an isolated non-root Docker container |
| `ai research <query or URL>` | Live internet, documentation & GitHub research with real cited source links and pagination |
| `ai github <owner/repo> [mode]` | Read-only public GitHub analyzer (`explain`, `bugs`, `docs`, `patch`) — never pushes or mutates remote repos |
| `ai analyze [question]` | Analyze uploaded images/screenshots (Vision AI + optional OCR), PDFs, ZIPs, CSV, JSON, TXT/MD, and source code |
| `ai memory [show\|projects\|server\|search\|set\|clear]` | Inspect, search, update, or clear strictly isolated Server, User, and Project AI memory |
| `ai agent <instruction>` / `@Xypher <instruction>` | Autonomous Discord server management + V3 tools in **any** channel (plus reply follow-ups & attachment context) |
| `ai status` | View provider, model, 70 registered tools, Docker sandbox health, active tasks & guild policy |
| `ai cancel [task_id]` | Cancel a running AI V3 task immediately |

### V3 Configuration (`bot/.env` & `bot/config.yml`)

- **Providers**: Set `AI_PROVIDER` (`groq`, `openai`, `openrouter`, `ollama`, or `custom`), corresponding API key (`GROQ_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, or `AI_API_KEY`), `AI_MODEL`, `AI_VISION_MODEL`, and optional `AI_AGENT_FALLBACK_MODELS`.
- **GitHub (Optional)**: Set `GITHUB_TOKEN` (read-only) to raise GitHub API rate limits from 60 to 5,000 req/hr.
- **Safe Docker Sandbox**:
  1. Install Docker Engine on the bot host and pull the sandbox base images:
     ```bash
     docker pull python:3.11-alpine
     docker pull node:20-alpine
     ```
  2. Configure limits in `.env` (`AI_SANDBOX_ENABLED=true`, `AI_SANDBOX_TIMEOUT=20`, `AI_SANDBOX_MEMORY_MB=256`, `AI_SANDBOX_CPUS=0.5`, `AI_SANDBOX_PIDS_LIMIT=64`, `AI_SANDBOX_NETWORK_DISABLED=true`).
  3. Every container runs non-root (`65534:65534`), `--cap-drop=ALL`, `--security-opt no-new-privileges:true`, `--read-only`, `--network none`, `--rm`, with read-only workspace mount and zero host secrets or Docker socket exposure. If Docker is unavailable, Xypher **never** executes AI-generated code on the host.
- **Concurrency & Upload Limits**: `AI_MAX_CONCURRENT_TASKS`, `AI_MAX_USER_CONCURRENT_TASKS`, `AI_MAX_ATTACHMENT_MB`, `AI_MAX_UPLOAD_MB`.

### Testing

```bash
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements.lock
.venv/bin/pytest -v
```
| Tunnel not starting | Check `CF_TUNNEL_TOKEN` is valid and `pycloudflared` is installed |
| Want to add an owner | Add their ID to `OWNER_IDS` in `.env` — no code changes needed |

---

<div align="center">

## ✦ ShadowGamerIND

*Built for protection. Designed for style.*

<a href="https://discord.gg/hp3Z8GZeef"><img src="https://discord.com/api/guilds/1301573144817045524/widget.png?style=banner2" alt="Xypher Development Discord Server" width="480"/></a>

<p>
  <a href="https://discord.com/oauth2/authorize?client_id=1569652832049832036&permissions=8&integration_type=0&scope=bot"><img src="https://img.shields.io/badge/Invite-Xypher_Bot-5865F2?style=for-the-badge&logo=discord&logoColor=white"/></a>
  <a href="https://discord.gg/hp3Z8GZeef"><img src="https://img.shields.io/badge/Discord-Support_Server-5865F2?style=for-the-badge&logo=discord&logoColor=white"/></a>
  <a href="https://youtube.com/@ShadowGamerIND"><img src="https://img.shields.io/badge/YouTube-ShadowGamerIND-FF0000?style=for-the-badge&logo=youtube&logoColor=white"/></a>
  <a href="https://github.com/ShadowGamerIND"><img src="https://img.shields.io/badge/GitHub-ShadowGamerIND-181717?style=for-the-badge&logo=github&logoColor=white"/></a>
  <a href="https://nexiohost.in"><img src="https://img.shields.io/badge/⭐%20PREMIUM%20HOSTING-NexioHost-FFD700?style=for-the-badge&labelColor=1a1a2e&color=FFD700&logoColor=FFD700"/></a>
</p>

© 2026 ShadowGamerIND — MIT License

</div>
