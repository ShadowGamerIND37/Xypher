<div align="center">

<img width="100%" src="https://capsule-render.vercel.app/api?type=waving&height=240&color=0:050816,25:101B40,55:3157A4,100:00D4FF&text=XYPHER&fontColor=FFFFFF&fontSize=76&fontAlignY=38&desc=ADVANCED%20DISCORD%20BOT%20%7C%20WEB%20DASHBOARD&descAlignY=60&descSize=16" alt="Xypher Banner"/>

# ⚡ Xypher — Advanced Discord Bot & Web Dashboard

**Next-generation Discord management, security and entertainment.**

A powerful Discord bot ecosystem featuring advanced server protection, moderation, music, automation, engagement systems and a modern web dashboard.

<a href="https://discord.com/oauth2/authorize?client_id=1569652832049832036&permissions=8&integration_type=0&scope=bot"><img src="https://img.shields.io/badge/INVITE-XYPHER%20BOT-5865F2?style=for-the-badge&logo=discord&logoColor=white" alt="Invite Xypher"/></a>
<a href="https://discord.gg/hp3Z8GZeef"><img src="https://img.shields.io/badge/DISCORD-SUPPORT%20SERVER-5865F2?style=for-the-badge&logo=discord&logoColor=white" alt="Support Server"/></a>
<a href="https://nexiohost.in"><img src="https://img.shields.io/badge/PREMIUM%20HOSTING-NexioHost-FFD700?style=for-the-badge" alt="NexioHost"/></a>

<br/>

<img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"/>
<img src="https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js"/>
<img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI"/>
<img src="https://img.shields.io/badge/Discord.py-v2-5865F2?style=flat-square&logo=discord&logoColor=white" alt="Discord.py"/>
<img src="https://img.shields.io/badge/Tailwind_CSS-UI-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS"/>
<br/>
<img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="License"/>
<img src="https://img.shields.io/badge/Status-Active-00C853?style=flat-square" alt="Status"/>
<img src="https://img.shields.io/badge/Dashboard-Next.js-black?style=flat-square" alt="Dashboard"/>

</div>

---

<a id="table-of-contents"></a>

## 📑 Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Requirements](#requirements)
- [Installation](#installation)
- [Bot Configuration](#bot-configuration)
- [Xypher AI Agent V2](#xypher-ai-agent-v2)
- [Dashboard Configuration](#dashboard-configuration)
- [Discord OAuth2 Setup](#discord-oauth2-setup)
- [Cloudflare Tunnel](#cloudflare-tunnel)
- [Deployment](#deployment)
- [Emoji Synchronization](#emoji-synchronization)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)
- [Developer & Community](#developer--community)

---

<a id="overview"></a>

## ✨ Overview

Xypher is an advanced Discord bot ecosystem designed to bring powerful server management, security, entertainment and automation into one unified platform.

Built using modern technologies, Xypher combines:

- **Python & discord.py v2** — Discord bot functionality.
- **FastAPI** — Backend REST API.
- **Next.js 16 & React 19** — Modern, async-request-compatible web dashboard.
- **Tailwind CSS 3** — Responsive dashboard styling.
- **Lavalink v4** — Music playback infrastructure.
- **Cloudflare Tunnel** — Remote HTTPS connectivity.

Xypher provides both Discord-based controls and a dedicated web dashboard, allowing administrators to manage supported server features from one place.

### 🎯 Core Objectives

- Advanced server security and protection.
- Centralized server management.
- Powerful moderation tools.
- Music and entertainment systems.
- Dashboard-based configuration.
- Modular and maintainable architecture.
- Flexible self-hosted deployment.

---

<a id="features"></a>

## 🚀 Features

### 🛡️ Security & AntiNuke

- Core Antinuke protection with free enable/disable controls.
- Server Premium-only advanced per-protection switches.
- Owner-managed `/antinuke extraos add <user>` and `/antinuke extraos remove <user>` delegates for configuration access (no event-protection immunity).
- Anti-ban flood and anti-kick flood.
- Channel and role deletion protection.
- Webhook abuse protection.
- Unauthorized bot-add protection.
- Anti-member update protection.
- Whitelist / unwhitelist.
- Emergency lockdown.
- Spam and mass-mention protection.
- Caps and link filters.

### 🎵 Music System

- Lavalink v4 integration.
- YouTube search and SoundCloud support.
- JioSaavn search.
- Queue management.
- Loop and autoplay.
- Shuffle controls.
- Seek, rewind and forward controls.
- Configurable Lavalink connection.
- Advanced playback controls.

### ⚙️ Server Management

- Ban, kick, mute and warn.
- Channel locking.
- Jail system and moderation logs.
- Reaction roles and vanity roles.
- Invite tracker.
- Ticket management.
- Giveaways.
- Verification system.
- Join-to-create voice channels.

### 🤖 AI Agent V2 — Autonomous Server Management

- Natural-language Discord server administration via Groq native tool calling.
- Live server inspection (categories, channels, roles, permissions and settings).
- Multi-step planning and execution across 40+ validated Discord tools.
- Smart Confirmation policy with interactive Approve / Cancel Discord buttons.
- Guild- and user-isolated persistent conversation and entity memory.
- Operation history, audit trail, and safe Undo / Rollback for reversible actions.
- Discord permission, role hierarchy, anti-privilege-escalation and prompt-injection guards.
- Full Next.js dashboard configuration, policy controls, history and approvals viewer.

### 🌐 Web Dashboard

- Discord OAuth2 login.
- Per-server configuration.
- AI Agent V2 policy, model, tool toggles, memory and audit management.
- Live bot statistics.
- Dashboard management interface and custom branding.
- FastAPI integration.
- Cloudflare Tunnel and HTTPS support.
- Vercel deployment support.

### 🎮 Engagement & Fun

- XP and leveling.
- Leaderboards.
- Birthday tracker.
- AFK system.
- Autorole and autoresponder.
- Sticky messages.
- Counting system.
- Blackjack and slots.
- Booster perks.
- 12+ mini-games, including Chess, Battleship, Wordle and 2048.

### 🔧 Developer Tools

- Application emoji synchronization.
- Jishaku evaluation support.
- Slash commands and prefix commands.
- FastAPI REST API.
- API key authentication and rate limiting.
- Cloudflare Tunnel integration.
- Modular cog architecture.
- Automated `pytest` test suite for AI Agent V2.

---

<a id="architecture"></a>

## 🏗️ Architecture

Xypher uses a separated backend and frontend architecture.

```mermaid
flowchart TD
    A[Discord Users] --> B[Discord Gateway]
    B --> C[Xypher Bot]
    C --> D[Python Cogs]

    D --> E[Security & Moderation]
    D --> F[Music System]
    D --> G[Management & Games]

    C --> H[FastAPI Backend]
    H --> I[Cloudflare Tunnel]
    I --> J[Next.js Dashboard]

    J --> K[Discord OAuth2]
    J --> L[Admin Interface]

    F --> M[Lavalink v4]
```

### Technology Stack

| Component      | Technology        | Purpose             |
| -------------- | ----------------- | ------------------- |
| Bot            | Python            | Core functionality  |
| Framework      | discord.py v2     | Discord integration |
| Backend        | FastAPI           | REST API            |
| Frontend       | Next.js 16 / React 19 | Web dashboard   |
| Styling        | Tailwind CSS 3       | UI design        |
| Authentication | Discord OAuth2    | Dashboard login     |
| Music          | Lavalink v4       | Audio playback      |
| Connectivity   | Cloudflare Tunnel | HTTPS connectivity  |

---

<a id="project-structure"></a>

## 📂 Project Structure

```text
Xypher/
├── bot/
│   ├── ai_agent/          # AI Agent V2 (agent, planner, context, memory, approvals, audit, tools/)
│   ├── api/
│   ├── cogs/
│   │   ├── security/
│   │   ├── moderation/
│   │   ├── music/
│   │   ├── management/
│   │   ├── games/
│   │   └── events/
│   ├── core/
│   ├── utils/
│   ├── games/
│   ├── assets/
│   ├── config.yml
│   ├── requirements.txt
│   └── .env.example
├── dashboard/
│   ├── app/
│   ├── components/
│   ├── hooks/
│   ├── lib/
│   ├── types/
│   ├── public/
│   ├── package.json
│   ├── package-lock.json
│   └── .env.example
├── tests/                 # Automated pytest suite for AI Agent V2
├── pytest.ini
├── requirements.lock     # Hash-pinned Python environment
├── LICENSE
└── README.md
```

> This is an architectural overview. Actual directories and entry-point filenames may differ depending on the repository version.

---

<a id="requirements"></a>

## 💻 Requirements

| Requirement                | Version / Notes              |
| -------------------------- | ---------------------------- |
| Python                     | 3.11+                        |
| Node.js                    | 20.9+ (Next.js 16 dashboard) |
| npm                        | 10+                          |
| Lavalink                   | v4                           |
| Discord Bot Application    | Required                     |
| Discord OAuth2 Application | Required for dashboard login |
| Cloudflare Account         | Optional                     |
| Git                        | Recommended                  |

---

<a id="installation"></a>

## 📥 Installation

### 1. Clone the Repository

```bash
git clone https://github.com/ShadowGamerIND37/Xypher.git
cd Xypher
```

### 2. Navigate to Bot Directory

```bash
cd bot
```

### 3. Create a Virtual Environment

**Windows**

```powershell
python -m venv .venv
.venv\Scripts\activate
```

**Linux / macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 4. Install Dependencies

```bash
pip install --require-hashes -r ../requirements.lock
```

`requirements.txt` at the repository root is the editable dependency input; `requirements.lock` pins and hashes the tested Python environment.

`bot/requirements.txt` mirrors the package constraints as a self-contained manifest for hosts that deploy only the bot directory, so it does not depend on a parent `requirements.txt` being present.

### 5. Configure Environment

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Configure your Discord token, owner IDs and Lavalink credentials.

### 6. Start Xypher

Run the bot using the Python entry-point file provided in your `bot/` directory:

```bash
python <your-bot-entry-file>.py
```

---

<a id="bot-configuration"></a>

## ⚙️ Bot Configuration

**Location:** `bot/.env`

```dotenv
# CORE CONFIGURATION
TOKEN=YOUR_DISCORD_BOT_TOKEN
brand_name=Xypher

# OWNER CONFIGURATION
OWNER_IDS=YOUR_DISCORD_USER_ID

# LAVALINK CONFIGURATION
LAVALINK_HOST=your-lavalink-host
LAVALINK_PASSWORD=your-lavalink-password
LAVALINK_SECURE=true
LAVALINK_PORT=

# EMOJI SYNCHRONIZATION
EMOJI_SYNC=true

# FASTAPI CONFIGURATION
API_ENABLED=true
API_PORT=8000
DASHBOARD_API_KEY=YOUR_STRONG_SECRET
CORS_ORIGINS=https://your-dashboard-domain.com

# CLOUDFLARE TUNNEL
TUNNEL_ENABLED=true
CF_TUNNEL_TOKEN=YOUR_CLOUDFLARE_TUNNEL_TOKEN
CF_TUNNEL_URL=https://api.yourdomain.com

# AI AGENT V2 CONFIGURATION (GROQ)
GROQ_API_KEY=YOUR_GROQ_API_KEY
GROQ_MODEL=openai/gpt-oss-120b
AI_AGENT_ENABLED=true
AI_AGENT_POLICY=smart
INTERNET_ACCESS=true

# WEBHOOK CONFIGURATION
WEBHOOK_URL=https://discord.com/api/webhooks/YOUR_WEBHOOK
```

### Configuration Reference

| Variable            | Description                                                                                          |
| ------------------- | ---------------------------------------------------------------------------------------------------- |
| `TOKEN`             | Discord bot token                                                                                    |
| `brand_name`        | Bot display name                                                                                     |
| `OWNER_IDS`         | Authorized owner IDs                                                                                 |
| `LAVALINK_HOST`     | Lavalink hostname                                                                                    |
| `LAVALINK_PASSWORD` | Lavalink password                                                                                    |
| `LAVALINK_SECURE`   | Secure Lavalink connection                                                                           |
| `LAVALINK_PORT`     | Lavalink port when required                                                                          |
| `EMOJI_SYNC`        | Emoji synchronization                                                                                |
| `API_ENABLED`       | Enables FastAPI                                                                                      |
| `API_PORT`          | Backend listening port                                                                               |
| `DASHBOARD_API_KEY` | Backend authentication secret                                                                        |
| `CORS_ORIGINS`      | Allowed dashboard origins                                                                            |
| `TUNNEL_ENABLED`    | Enables Cloudflare Tunnel                                                                            |
| `CF_TUNNEL_TOKEN`   | Cloudflare tunnel token                                                                              |
| `CF_TUNNEL_URL`     | Public API URL                                                                                       |
| `GROQ_API_KEY`      | Groq API key for AI chat and AI Agent V2                                                             |
| `GROQ_MODEL`        | Default Groq model, e.g. `openai/gpt-oss-120b` or `llama-3.3-70b-versatile`                          |
| `AI_AGENT_ENABLED`  | Enable / disable AI Agent V2 globally                                                                |
| `AI_AGENT_POLICY`   | Execution policy: `smart`, `always_confirm`, `auto_safe` or `read_only`                              |
| `INTERNET_ACCESS`   | Allow AI web search tool (`true` / `false`)                                                          |
| `WEBHOOK_URL`       | Discord logging webhook                                                                              |

---

<a id="xypher-ai-agent-v2"></a>

## 🤖 Xypher AI Agent V2

Xypher includes **AI Agent V2** (`bot/ai_agent/`), an autonomous Discord server management engine built directly onto the existing bot, Groq integration, FastAPI backend and Next.js dashboard.

### Key Capabilities

- **Dynamic Multi-Step Tool Calling:** Uses Groq's OpenAI-compatible native function calling with automatic structured fallback, retries, and live Discord state inspection across 40+ validated tools (channels, categories, roles, permissions, messages, moderation, webhooks, invites, emojis and server settings).
- **Smart Confirmation Policy (`smart`):** Low-risk reversible operations (creating channels/categories, renaming, topics, slowmode and safe role creation) execute automatically. Destructive or sensitive actions (deletes, bulk purges, bans/kicks, elevated role/permission changes and server setting edits) pause with interactive **Approve / Cancel** buttons bound to the exact plan hash, guild and requester, with expiration, replay protection and permission revalidation.
- **Persistent Guild + User Memory:** Remembers conversation context and recently referenced channels/categories/roles, strictly isolated per `(guild_id, user_id)`.
- **Operation History & Undo:** Records before/after state for mutations in `bot/db/ai_agent.db` and supports safe rollback via `ai undo` for reversible operations.

### Discord Commands

| Command                                                      | Description                                                                                   |
| ------------------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| `@Xypher <instruction>`                                      | Send a natural-language instruction, or use natural language in the configured AI channel     |
| `ai agent <instruction>`                                     | Run an autonomous server management request                                                  |
| `ai policy [smart\|always_confirm\|auto_safe\|read_only]`    | Configure server execution policy                                                             |
| `ai history [limit]`                                         | View recent agent operations and IDs                                                          |
| `ai undo [operation_id]`                                     | Safely roll back a reversible operation                                                       |
| `ai memory [show\|clear]`                                    | Inspect or clear guild + user agent memory                                                    |
| `ai status`                                                  | View agent model, policy, tool count and memory status                                        |

### Dashboard & FastAPI Integration

Manage provider/model, execution policy, limits, per-tool toggles, memory clearing, operation history, pending approvals and audit logs under **Dashboard → Guild → AI Agent**.

API route family: `/api/v1/guilds/{guild_id}/ai-agent*`

### Running Tests

Run the automated mocked unit and API test suite from the repository root. These tests are designed not to touch production guilds.

```bash
pytest -v
```

Optional live test-guild integration tests remain skipped unless both `XYPHER_TEST_BOT_TOKEN` and `XYPHER_TEST_GUILD_ID` are set for a dedicated sandbox server.

---

<a id="dashboard-configuration"></a>

## 🌐 Dashboard Configuration

**Location:** `dashboard/.env.local`

### 1. Install Dependencies

From the repository root:

```bash
cd dashboard
npm ci
```

### 2. Configure Environment Variables

Create a `.env.local` file:

```dotenv
# API CONFIGURATION
NEXT_PUBLIC_API_URL=https://api.yourdomain.com/api/v1

# Server-side only
DASHBOARD_API_KEY=YOUR_BACKEND_SHARED_SECRET

# NEXTAUTH CONFIGURATION
NEXTAUTH_URL=http://localhost:3000
NEXTAUTH_SECRET=YOUR_LONG_RANDOM_SECRET

# DISCORD OAUTH2
DISCORD_CLIENT_ID=YOUR_DISCORD_CLIENT_ID
DISCORD_CLIENT_SECRET=YOUR_DISCORD_CLIENT_SECRET

# DASHBOARD BRANDING
NEXT_PUBLIC_ADMIN_IDS=YOUR_DISCORD_USER_ID
NEXT_PUBLIC_BRAND_NAME=Xypher
NEXT_PUBLIC_BRAND_NAME_WORD=XY
```

> **Security:** Keep shared API credentials server-side. Never expose the backend API key to browser JavaScript. `DASHBOARD_API_KEY` must **not** use the `NEXT_PUBLIC_` prefix.

### 3. Start Dashboard

```bash
npm run dev
```

Open <http://localhost:3000>.

---

<a id="discord-oauth2-setup"></a>

## 🔐 Discord OAuth2 Setup

1. Visit the [Discord Developer Portal](https://discord.com/developers/applications).
2. Select your Discord application.
3. Open **OAuth2** settings.
4. Copy your Client ID.
5. Generate or copy your Client Secret.
6. Configure both credentials in `dashboard/.env.local`.
7. Add the appropriate redirect URI.

**Local development**

```text
http://localhost:3000/api/auth/callback/discord
```

**Production**

```text
https://your-dashboard-domain.com/api/auth/callback/discord
```

Make sure the redirect URI configured in the Discord Developer Portal exactly matches the callback URL used by your authentication implementation.

---

<a id="cloudflare-tunnel"></a>

## ☁️ Cloudflare Tunnel

Xypher supports Cloudflare Tunnel for exposing the FastAPI backend through HTTPS.

### Benefits

- No inbound port forwarding required.
- HTTPS connectivity.
- Stable hostname with named tunnels.
- Suitable for supported VPS and container environments.
- Backend can remain inaccessible through direct public port access.

### Setup Guide

**Step 1 — Create a Tunnel**

Visit [Cloudflare Zero Trust](https://one.dash.cloudflare.com/) and navigate to:

```text
Networks → Tunnels → Create Tunnel
```

**Step 2 — Configure Public Hostname**

| Setting      | Value            |
| ------------ | ---------------- |
| Subdomain    | `api`            |
| Domain       | `yourdomain.com` |
| Service Type | HTTP             |
| Service URL  | `localhost:8000` |

**Step 3 — Configure Bot**

```dotenv
TUNNEL_ENABLED=true
CF_TUNNEL_TOKEN=YOUR_CLOUDFLARE_TOKEN
CF_TUNNEL_URL=https://api.yourdomain.com
```

**Step 4 — Configure Dashboard**

```dotenv
NEXT_PUBLIC_API_URL=https://api.yourdomain.com/api/v1
```

Restart the bot and verify backend connectivity.

---

<a id="deployment"></a>

## 🚀 Deployment

### 🤖 Bot Deployment

Compatible environments include:

- Linux VPS.
- Pterodactyl.
- Render.
- Railway.
- Fly.io.
- Other compatible Python hosting platforms.

Configure your hosting startup command to run the actual bot entry-point file.

**Deployment checklist**

- [ ] Upload the `bot/` directory.
- [ ] Install Python dependencies.
- [ ] Configure environment variables.
- [ ] Set the correct startup command.
- [ ] Configure Lavalink.
- [ ] Enable FastAPI if required.
- [ ] Configure Cloudflare Tunnel if required.
- [ ] Start the bot and inspect logs.

### 🌐 Dashboard Deployment — Vercel

1. Visit [Vercel](https://vercel.com/).
2. Import your GitHub repository.
3. Set the root directory to `dashboard/`.
4. Add the required environment variables.
5. Configure the Discord OAuth2 production redirect URI.
6. Deploy your dashboard.

After deployment, verify authentication and backend connectivity.

---

<a id="emoji-synchronization"></a>

## 😀 Emoji Synchronization

Enable synchronization:

```dotenv
EMOJI_SYNC=true
```

The synchronization process compares emoji templates against the application's available emojis.

### Synchronization Operations

| Operation        | Description                           |
| ---------------- | ------------------------------------- |
| New emoji        | Uploads missing application emojis    |
| Stale ID         | Updates outdated emoji references     |
| No changes       | Completes without unnecessary updates |
| Successful patch | Updates emoji mapping                 |
| Restart          | Reloads updated emoji references      |

### Example Console Output

```text
★ Starting Application Emoji Sync

◈ Found emoji templates

↑ Uploading missing emoji

✔ Emoji uploaded successfully

✔ Emoji mapping updated

★ Synchronization completed
```

Actual output depends on the application's emoji state and synchronization implementation.

---

<a id="security"></a>

## 🛡️ Security

Security is essential when operating a Discord bot with server management permissions and an external dashboard.

### Environment Protection

- Never commit `.env` files.
- Never publish Discord bot tokens.
- Use unique API authentication secrets.
- Keep OAuth2 credentials private.
- Rotate exposed credentials immediately.

### API Protection

- Require authentication for protected endpoints.
- Keep shared API keys server-side.
- Configure CORS for trusted origins.
- Use rate limiting.
- Validate incoming requests.
- Restrict administrative operations.
- Use HTTPS in production.

### Discord Permissions

- Grant only necessary bot permissions.
- Avoid unnecessary Administrator permissions. The invite link above requests Administrator (`permissions=8`) for full AntiNuke and AI Agent functionality; self-hosters can generate a narrower invite in the Developer Portal.
- Protect owner-only commands.
- Review bot role hierarchy.
- Configure security whitelists carefully.

---

<a id="troubleshooting"></a>

## 🔧 Troubleshooting

| Problem                       | Possible Solution                            |
| ----------------------------- | -------------------------------------------- |
| Bot does not start            | Verify Python dependencies and token         |
| Discord connection fails      | Check token and gateway intents              |
| Music does not work           | Verify Lavalink configuration                |
| Music queue fails             | Check Lavalink availability                  |
| Dashboard login fails         | Check OAuth2 credentials and redirect URI    |
| Dashboard cannot load data    | Check API status and URL                     |
| Dashboard API errors          | Inspect backend logs                         |
| API authentication fails      | Verify server-side API key configuration     |
| CORS errors                   | Configure `CORS_ORIGINS` correctly           |
| Emojis appear as text         | Check emoji synchronization                  |
| Tunnel fails to start         | Check Cloudflare token and tunnel configuration |

### Useful Diagnostic Commands

**Python**

```bash
python --version
```

**Node.js**

```bash
node --version
npm --version
```

**Install Bot Dependencies** (from the repository root)

```bash
pip install --require-hashes -r requirements.lock
```

**Install Dashboard Dependencies** (from the repository root)

```bash
cd dashboard
npm ci
```

---

## 🤖 Xypher AI V3 & No-Prefix System

Xypher AI V3 extends `bot/ai_agent/` with autonomous coding, multi-file & ZIP generation, hardened Docker sandbox execution, live internet & GitHub research, multimodal document/image analysis, and scoped Server/User/Project memory — while preserving all V2 Discord server management tools (70 total registered tools), Smart Confirmation approvals, rollback/undo, audit logs, and the cached No-Prefix (`np`) system.

- **`bot/ai_agent/generators/`** — Multi-file project builder, syntax validator + auto-repair, unified Git patch debugger, and Zip-Slip/zip-bomb protected ZIP engine.
- **`bot/ai_agent/sandbox/`** — Isolated non-root Docker sandbox (`python:3.11-alpine`, `node:20-alpine`, `--cap-drop=ALL`, `no-new-privileges:true`, `--network none`, `--read-only`, CPU/RAM/PID/timeout limits).
- **`bot/ai_agent/tools/`** — SSRF-safe web & docs research (`research.py`), read-only GitHub analyzer (`github_tools.py`), and Vision/OCR/PDF/CSV/JSON/ZIP document analyzer (`documents.py`).
- **`bot/ai_agent/v3/`** — Concurrent `TaskManager` with cancellation, live progress embeds, action/pagination views, and `XypherV3Orchestrator`.
- **`bot/cogs/commands/np.py`** — Fixed Global No-Prefix (`np add/remove/list/status/reset`, `autonp`) with instant cached live-expiry prefix resolution.

```bash
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements.lock
.venv/bin/pytest -v
```

See `bot/.env.example`, `bot/config.yml`, and `bot/README.md` for full setup and command docs.

---

<a id="contributing"></a>

## 🧑‍💻 Contributing

Contributions, bug reports and suggestions are welcome.

### Contribution Guidelines

1. Fork the repository.
2. Create a feature branch.
3. Implement your changes.
4. Test your changes.
5. Commit your work.
6. Open a pull request.

**Example**

```bash
git checkout -b feature/new-feature
git add .
git commit -m "feat: add new feature"
git push origin feature/new-feature
```

Please keep contributions organized and never commit credentials or generated files.

---

<a id="license"></a>

## 📜 License

This project is distributed under the MIT License.

See the [`LICENSE`](LICENSE) file for details.

---

<a id="developer--community"></a>

## 🌟 Developer & Community

<div align="center">

<img width="100%" src="https://capsule-render.vercel.app/api?type=waving&height=190&color=0:050816,35:14213D,70:3157A4,100:00D4FF&text=SHADOW%20GAMER%20IND&fontColor=FFFFFF&fontSize=54&fontAlignY=40&desc=DEVELOPER%20%7C%20CREATOR&descAlignY=65&descSize=17" alt="ShadowGamerIND Developer Banner"/>

**Developed by ShadowGamerIND**

*Designed for protection. Built for performance.*

<a href="https://discord.com/oauth2/authorize?client_id=1569652832049832036&permissions=8&integration_type=0&scope=bot"><img src="https://img.shields.io/badge/Invite-Xypher%20Bot-5865F2?style=for-the-badge&logo=discord&logoColor=white" alt="Invite Xypher"/></a>
<a href="https://discord.gg/hp3Z8GZeef"><img src="https://img.shields.io/badge/Discord-Support%20Server-5865F2?style=for-the-badge&logo=discord&logoColor=white" alt="Support Server"/></a>
<a href="https://github.com/ShadowGamerIND37"><img src="https://img.shields.io/badge/GitHub-ShadowGamerIND-181717?style=for-the-badge&logo=github&logoColor=white" alt="GitHub Profile"/></a>
<a href="https://nexiohost.in"><img src="https://img.shields.io/badge/Premium%20Hosting-NexioHost-FFD700?style=for-the-badge" alt="NexioHost"/></a>

**Developer:** ShadowGamerIND

© 2026 ShadowGamerIND — MIT License.

</div>
