⚡ Xypher — Advanced Discord Bot & Web Dashboard

<div align="center"><img width="100%" src="https://capsule-render.vercel.app/api?type=waving&height=240&color=0:050816,25:101B40,55:3157A4,100:00D4FF&text=XYPHER&fontColor=FFFFFF&fontSize=76&fontAlignY=38&desc=ADVANCED%20DISCORD%20BOT%20%7C%20WEB%20DASHBOARD&descAlignY=60&descSize=16" alt="Xypher Banner"/>Next-generation Discord management, security and entertainment.

A powerful Discord bot ecosystem featuring advanced server protection, moderation, music, automation, engagement systems and a modern web dashboard.

<br/><a href="https://discord.gg/wuxVb2ajq">
  <img src="https://img.shields.io/badge/DISCORD-JOIN%20COMMUNITY-5865F2?style=for-the-badge&logo=discord&logoColor=white" alt="Discord"/>
</a>
<a href="https://nexiohost.in">
  <img src="https://img.shields.io/badge/PREMIUM%20HOSTING-NexioHost-FFD700?style=for-the-badge" alt="NexioHost"/>
</a><br/><br/>

<img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"/>
<img src="https://img.shields.io/badge/Next.js-14+-000000?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js"/>
<img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI"/>
<img src="https://img.shields.io/badge/Discord.py-v2-5865F2?style=flat-square&logo=discord&logoColor=white" alt="Discord.py"/>
<img src="https://img.shields.io/badge/Tailwind_CSS-UI-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS"/><br/><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="License"/>
<img src="https://img.shields.io/badge/Status-Active-00C853?style=flat-square" alt="Status"/>
<img src="https://img.shields.io/badge/Dashboard-Next.js-black?style=flat-square" alt="Dashboard"/></div>---

📑 Table of Contents

- "Overview" (#-overview)
- "Features" (#-features)
- "Architecture" (#-architecture)
- "Project Structure" (#-project-structure)
- "Requirements" (#-requirements)
- "Installation" (#-installation)
- "Bot Configuration" (#-bot-configuration)
- "Dashboard Configuration" (#-dashboard-configuration)
- "Discord OAuth2" (#-discord-oauth2-setup)
- "Cloudflare Tunnel" (#-cloudflare-tunnel)
- "Deployment" (#-deployment)
- "Emoji Synchronization" (#-emoji-synchronization)
- "Security" (#-security)
- "Troubleshooting" (#-troubleshooting)
- "Contributing" (#-contributing)
- "Developer & Community" (#-developer--community)

---

✨ Overview

Xypher is an advanced Discord bot ecosystem designed to bring powerful server management, security, entertainment and automation into one unified platform.

Built using modern technologies, Xypher combines:

- Python & discord.py v2 — Discord bot functionality.
- FastAPI — Backend REST API.
- Next.js 14 — Modern web dashboard.
- Tailwind CSS — Responsive dashboard styling.
- Lavalink v4 — Music playback infrastructure.
- Cloudflare Tunnel — Remote HTTPS connectivity.

Xypher provides both Discord-based controls and a dedicated web dashboard, allowing administrators to manage supported server features from one place.

🎯 Core Objectives

- Advanced server security and protection.
- Centralized server management.
- Powerful moderation tools.
- Music and entertainment systems.
- Dashboard-based configuration.
- Modular and maintainable architecture.
- Flexible self-hosted deployment.

---

🚀 Features

<table>
<tr>
<td width="50%" valign="top">🛡️ Security & AntiNuke

- AntiNuke protection.
- Anti-ban flood.
- Anti-kick flood.
- Channel deletion protection.
- Role deletion protection.
- Webhook abuse protection.
- Unauthorized bot-add protection.
- Anti-member update protection.
- Whitelist / unwhitelist.
- Emergency lockdown.
- Spam protection.
- Mass-mention protection.
- Caps and link filters.

</td>
<td width="50%" valign="top">🎵 Music System

- Lavalink v4 integration.
- YouTube search.
- SoundCloud support.
- JioSaavn search.
- Queue management.
- Loop and autoplay.
- Shuffle controls.
- Seek and rewind.
- Forward controls.
- Configurable Lavalink connection.
- Advanced playback controls.

</td>
</tr>
<tr>
<td width="50%" valign="top">⚙️ Server Management

- Ban and kick.
- Mute and warn.
- Channel locking.
- Jail system.
- Moderation logs.
- Reaction roles.
- Vanity roles.
- Invite tracker.
- Ticket management.
- Giveaways.
- Verification system.
- Join-to-create voice channels.

</td>
<td width="50%" valign="top">🌐 Web Dashboard

- Discord OAuth2 login.
- Per-server configuration.
- Live bot statistics.
- Dashboard management interface.
- Custom branding.
- FastAPI integration.
- Cloudflare Tunnel support.
- HTTPS connectivity.
- Vercel deployment support.

</td>
</tr>
<tr>
<td width="50%" valign="top">🎮 Engagement & Fun

- XP and leveling.
- Leaderboards.
- Birthday tracker.
- AFK system.
- Autorole.
- Autoresponder.
- Sticky messages.
- Counting system.
- Blackjack.
- Slots.
- Booster perks.
- 12+ mini-games.
- Chess, Battleship, Wordle and 2048.

</td>
<td width="50%" valign="top">🔧 Developer Tools

- Application emoji synchronization.
- Jishaku evaluation support.
- Slash commands.
- Prefix commands.
- FastAPI REST API.
- API key authentication.
- Rate limiting.
- Cloudflare Tunnel integration.
- Modular cog architecture.
- Shared utility modules.

</td>
</tr>
</table>---

🏗️ Architecture

Xypher uses a separated backend and frontend architecture.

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

Technology Stack

Component| Technology| Purpose
Bot| Python| Core functionality
Framework| discord.py v2| Discord integration
Backend| FastAPI| REST API
Frontend| Next.js 14| Web dashboard
Styling| Tailwind CSS| UI design
Authentication| Discord OAuth2| Dashboard login
Music| Lavalink v4| Audio playback
Connectivity| Cloudflare Tunnel| HTTPS connectivity

---

📂 Project Structure

Xypher/
│
├── bot/
│   ├── api/
│   ├── cogs/
│   │   ├── security/
│   │   ├── moderation/
│   │   ├── music/
│   │   ├── management/
│   │   ├── games/
│   │   └── events/
│   │
│   ├── core/
│   ├── utils/
│   ├── games/
│   ├── assets/
│   ├── requirements.txt
│   └── .env.example
│
├── dashboard/
│   ├── app/
│   ├── components/
│   ├── hooks/
│   ├── lib/
│   ├── types/
│   ├── public/
│   ├── package.json
│   └── .env.example
│
├── LICENSE
└── README.md

This is an architectural overview. Actual directories and entry-point filenames may differ depending on the repository version.

---

💻 Requirements

Requirement| Version
Python| 3.10+
Node.js| 18+
npm| Compatible with Node.js
Lavalink| v4
Discord Bot Application| Required
Discord OAuth2 Application| Dashboard login
Cloudflare Account| Optional
Git| Recommended

---

📥 Installation

1. Clone the Repository

git clone https://github.com/ShadowGamerIND37/Xypher.git

cd Xypher

2. Navigate to Bot Directory

cd bot

3. Create Virtual Environment

Windows

python -m venv .venv
.venv\Scripts\activate

Linux / macOS

python3 -m venv .venv
source .venv/bin/activate

4. Install Dependencies

pip install -r requirements.txt

5. Configure Environment

Copy ".env.example" to ".env".

cp .env.example .env

Configure your Discord token, owner IDs and Lavalink credentials.

6. Start Xypher

Run the bot using the Python entry-point file provided in your "bot/" directory.

python <your-bot-entry-file>.py

---

⚙️ Bot Configuration

Location: "bot/.env"

# ==========================================
# CORE CONFIGURATION
# ==========================================

TOKEN=YOUR_DISCORD_BOT_TOKEN
brand_name=Xypher

# ==========================================
# OWNER CONFIGURATION
# ==========================================

OWNER_IDS=YOUR_DISCORD_USER_ID

# ==========================================
# LAVALINK CONFIGURATION
# ==========================================

LAVALINK_HOST=your-lavalink-host
LAVALINK_PASSWORD=your-lavalink-password
LAVALINK_SECURE=true
LAVALINK_PORT=

# ==========================================
# EMOJI SYNCHRONIZATION
# ==========================================

EMOJI_SYNC=true

# ==========================================
# FASTAPI CONFIGURATION
# ==========================================

API_ENABLED=true
API_PORT=8000
DASHBOARD_API_KEY=YOUR_STRONG_SECRET
CORS_ORIGINS=https://your-dashboard-domain.com

# ==========================================
# CLOUDFLARE TUNNEL
# ==========================================

TUNNEL_ENABLED=true
CF_TUNNEL_TOKEN=YOUR_CLOUDFLARE_TUNNEL_TOKEN
CF_TUNNEL_URL=https://api.yourdomain.com

# ==========================================
# WEBHOOK CONFIGURATION
# ==========================================

WEBHOOK_URL=https://discord.com/api/webhooks/YOUR_WEBHOOK

Configuration Reference

Variable| Description
"TOKEN"| Discord bot token
"brand_name"| Bot display name
"OWNER_IDS"| Authorized owner IDs
"LAVALINK_HOST"| Lavalink hostname
"LAVALINK_PASSWORD"| Lavalink password
"LAVALINK_SECURE"| Secure Lavalink connection
"LAVALINK_PORT"| Lavalink port when required
"EMOJI_SYNC"| Emoji synchronization
"API_ENABLED"| Enables FastAPI
"API_PORT"| Backend listening port
"DASHBOARD_API_KEY"| Backend authentication secret
"CORS_ORIGINS"| Allowed dashboard origins
"TUNNEL_ENABLED"| Enables Cloudflare Tunnel
"CF_TUNNEL_TOKEN"| Cloudflare tunnel token
"CF_TUNNEL_URL"| Public API URL
"WEBHOOK_URL"| Discord logging webhook

---

🌐 Dashboard Configuration

Location: "dashboard/.env.local"

1. Install Dependencies

cd dashboard
npm install

2. Configure Environment Variables

Create a ".env.local" file.

# ==========================================
# API CONFIGURATION
# ==========================================

NEXT_PUBLIC_API_URL=https://api.yourdomain.com/api/v1

# Server-side only
DASHBOARD_API_KEY=YOUR_BACKEND_SHARED_SECRET

# ==========================================
# NEXTAUTH CONFIGURATION
# ==========================================

NEXTAUTH_URL=http://localhost:3000
NEXTAUTH_SECRET=YOUR_LONG_RANDOM_SECRET

# ==========================================
# DISCORD OAUTH2
# ==========================================

DISCORD_CLIENT_ID=YOUR_DISCORD_CLIENT_ID
DISCORD_CLIENT_SECRET=YOUR_DISCORD_CLIENT_SECRET

# ==========================================
# DASHBOARD BRANDING
# ==========================================

NEXT_PUBLIC_ADMIN_IDS=YOUR_DISCORD_USER_ID
NEXT_PUBLIC_BRAND_NAME=Xypher
NEXT_PUBLIC_BRAND_NAME_WORD=XY

Security: Keep shared API credentials server-side. Never expose the backend API key to browser JavaScript.

3. Start Dashboard

npm run dev

Open:

http://localhost:3000

---

🔐 Discord OAuth2 Setup

1. Visit the "Discord Developer Portal" (https://discord.com/developers/applications).
2. Select your Discord application.
3. Open OAuth2 settings.
4. Copy your Client ID.
5. Generate or copy your Client Secret.
6. Configure both credentials in ".env.local".
7. Add your redirect URI.

Local development:

http://localhost:3000/api/auth/callback/discord

Production:

https://your-dashboard-domain.com/api/auth/callback/discord

Make sure the configured redirect URI matches your authentication implementation.

---

☁️ Cloudflare Tunnel

Xypher supports Cloudflare Tunnel for exposing the FastAPI backend through HTTPS.

Benefits

- No inbound port forwarding required.
- HTTPS connectivity.
- Stable hostname with named tunnels.
- Suitable for supported VPS and container environments.
- Backend can remain inaccessible through direct public port access.

Setup Guide

Step 1 — Create Tunnel

Visit "Cloudflare Zero Trust" (https://one.dash.cloudflare.com/).

Navigate to:

Networks → Tunnels → Create Tunnel

Step 2 — Configure Public Hostname

Setting| Value
Subdomain| api
Domain| yourdomain.com
Service Type| HTTP
Service URL| localhost:8000

Step 3 — Configure Bot

TUNNEL_ENABLED=true
CF_TUNNEL_TOKEN=YOUR_CLOUDFLARE_TOKEN
CF_TUNNEL_URL=https://api.yourdomain.com

Step 4 — Configure Dashboard

NEXT_PUBLIC_API_URL=https://api.yourdomain.com/api/v1

Restart the bot and verify backend connectivity.

---

🚀 Deployment

🤖 Bot Deployment

Compatible environments include:

- Linux VPS.
- Pterodactyl.
- Render.
- Railway.
- Fly.io.
- Other compatible Python hosting platforms.

Configure your hosting startup command to run the actual bot entry-point file.

Deployment checklist:

- Upload the "bot/" directory.
- Install Python dependencies.
- Configure environment variables.
- Set the correct startup command.
- Configure Lavalink.
- Enable FastAPI if required.
- Configure Cloudflare Tunnel if required.
- Start the bot and inspect logs.

🌐 Dashboard Deployment — Vercel

1. Visit "Vercel" (https://vercel.com/).
2. Import your GitHub repository.
3. Set the root directory to "dashboard/".
4. Add the required environment variables.
5. Configure the Discord OAuth2 production redirect URI.
6. Deploy your dashboard.

After deployment, verify authentication and backend connectivity.

---

😀 Emoji Synchronization

Enable synchronization:

EMOJI_SYNC=true

The synchronization process compares emoji templates against the application's available emojis.

Synchronization Operations

Operation| Description
New emoji| Uploads missing application emojis
Stale ID| Updates outdated emoji references
No changes| Completes without unnecessary updates
Successful patch| Updates emoji mapping
Restart| Reloads updated emoji references

Example Console Output

★ Starting Application Emoji Sync

◈ Found emoji templates

↑ Uploading missing emoji

✔ Emoji uploaded successfully

✔ Emoji mapping updated

★ Synchronization completed

Actual output depends on the application's emoji state and synchronization implementation.

---

🛡️ Security

Security is essential when operating a Discord bot with server management permissions and an external dashboard.

Environment Protection

- Never commit ".env" files.
- Never publish Discord bot tokens.
- Use unique API authentication secrets.
- Keep OAuth2 credentials private.
- Rotate exposed credentials immediately.

API Protection

- Require authentication for protected endpoints.
- Keep shared API keys server-side.
- Configure CORS for trusted origins.
- Use rate limiting.
- Validate incoming requests.
- Restrict administrative operations.
- Use HTTPS in production.

Discord Permissions

- Grant only necessary bot permissions.
- Avoid unnecessary Administrator permissions.
- Protect owner-only commands.
- Review bot role hierarchy.
- Configure security whitelists carefully.

---

🔧 Troubleshooting

Problem| Possible Solution
Bot does not start| Verify Python dependencies and token
Discord connection fails| Check token and gateway intents
Music does not work| Verify Lavalink configuration
Dashboard login fails| Check OAuth2 credentials and redirect URI
Dashboard cannot load data| Check API status and URL
API authentication fails| Verify server-side API key configuration
CORS errors| Configure "CORS_ORIGINS" correctly
Emojis appear as text| Check emoji synchronization
Tunnel fails to start| Check Cloudflare token and tunnel configuration
Dashboard API errors| Inspect backend logs
Music queue fails| Check Lavalink availability

Useful Diagnostic Commands

Python

python --version

Node.js

node --version
npm --version

Install Bot Dependencies

pip install -r requirements.txt

Install Dashboard Dependencies

cd dashboard
npm install

---

🧑‍💻 Contributing

Contributions, bug reports and suggestions are welcome.

Contribution Guidelines

1. Fork the repository.
2. Create a feature branch.
3. Implement your changes.
4. Test your changes.
5. Commit your work.
6. Open a pull request.

Example:

git checkout -b feature/new-feature

git add .

git commit -m "feat: add new feature"

git push origin feature/new-feature

Please keep contributions organized and never commit credentials or generated files.

---

📜 License

This project is distributed under the MIT License.

See the "LICENSE" (LICENSE) file for details.

---

🌟 Developer & Community

<div align="center"><img width="100%" src="https://capsule-render.vercel.app/api?type=waving&height=190&color=0:050816,35:14213D,70:3157A4,100:00D4FF&text=SHADOW%20GAMER%20IND&fontColor=FFFFFF&fontSize=54&fontAlignY=40&desc=DEVELOPER%20%7C%20CREATOR&descAlignY=65&descSize=17" alt="ShadowGamerIND Developer Banner"/>Developed by ShadowGamerIND

Designed for protection. Built for performance.

<br/><a href="https://discord.gg/wuxVb2ajq">
  <img src="https://img.shields.io/badge/Discord-Join%20Community-5865F2?style=for-the-badge&logo=discord&logoColor=white" alt="Discord Community"/>
</a><a href="https://github.com/ShadowGamerIND37">
  <img src="https://img.shields.io/badge/GitHub-ShadowGamerIND-181717?style=for-the-badge&logo=github&logoColor=white" alt="GitHub Profile"/>
</a><a href="https://nexiohost.in">
  <img src="https://img.shields.io/badge/Premium%20Hosting-NexioHost-FFD700?style=for-the-badge" alt="NexioHost"/>
</a><br/><br/>

Developer: ShadowGamerIND

© 2026 ShadowGamerIND — MIT License.

</div>