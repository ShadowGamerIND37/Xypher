# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   ░█▀▀░█▀█░█▀▄░█▀▀░█░█   ░█▀▄░█▀▀░█░█░█▀▀                     ║
# ║   ░█░░░█░█░█░█░█▀▀░▄▀▄   ░█░█░█▀▀░▀▄▀░▀▀█                     ║
# ║   ░▀▀▀░▀▀▀░▀▀░░▀▀▀░▀░▀   ░▀▀░░▀▀▀░░▀░░▀▀▀                     ║
# ║                                                                  ║
# ║            © 2026 ShadowGamerIND — All Rights Reserved              ║
# ║                                                                  ║
# ║   discord  ──  https://discord.gg/shadowgamerind                      ║
# ║   youtube  ──  https://youtube.com/@ShadowGamerIND                   ║
# ║   github   ──  https://github.com/ShadowGamerIND                        ║
# ║                                                                  ║
# ╚══════════════════════════════════════════════════════════════════╝

import json
import os
import discord
import aiosqlite
from discord .ext import commands ,tasks
from discord.ui import LayoutView, TextDisplay, Separator, Container
from utils.config import BRAND_NAME
from utils.prefixes import get_prefixes
from utils.safe_message_send import send_reply_with_fallback
from utils.cv2 import (
    CV2,
    CV2Embed,
    build_container,
    create_error_box,
    create_info_box,
    create_processing_box,
    create_success_box,
    create_warning_box,
)
from utils.emoji import (
    ARROWRED,
    CODEBASE,
    CROSS,
    DELETE_ALT1,
    DISABLE,
    ENABLE,
    GAMES,
    HEART3,
    INDEX,
    INFO,
    KING,
    LEVEL_UP,
    LOADING,
    MENTION,
    MESSAGE,
    MUSIC,
    REWIND_ALT1,
    SEED,
    STAR,
    SYSTEM,
    THUNDER,
    TICK,
    TIME,
    XYPHERLINKS,
    XYPHER_SEARCH,
    ZAI,
    ZARROW,
    ZBOT,
    ZMODULE,
    ZROCKET,
    ZSAFE,
    ZSETTINGS,
    ZTADA,
    ZWARNING,
    ZWRENCH,
)
try :
    import google .generativeai as genai
    GEMINI_AVAILABLE =True
except ImportError :
    GEMINI_AVAILABLE =False
    genai =None
from datetime import datetime ,timezone ,timedelta
import asyncio
from collections import deque
from typing import List ,Dict ,Optional
from discord import app_commands
import random
import aiohttp
import logging
import re
import io
from PIL import Image
from utils.config import *
try :
    from utils import getConfig
    from utils.Tools import get_ignore_data
except Exception :
    getConfig =None
    get_ignore_data =None
from ai_agent import (
    AIChatOutputLayoutView,
    AIChatOutputView,
    AgentReportLayoutView,
    ApprovalLayoutView,
    BOT_FULL_VERSION,
    BOT_VERSION,
    ChangelogBrowserView,
    XypherAgent,
    XypherV3Orchestrator,
    AgentResponse,
    AgentReportView,
    ApprovalManager,
    ApprovalView,
    DataAnalyzer,
    DiscordProgressTracker,
    ExecutionPolicy,
    LiveDataEngine,
    PermissionChecker,
    ProjectDeliveryLayoutView,
    ProjectDeliveryView,
    V2PagedOutputView,
    V3CodeActionView,
    V3PaginatedEmbedView,
    attachments_to_discord_files,
    build_output_embeds,
    build_version_embed,
    extract_code_blocks,
    convert_units,
    format_ai_output,
    generate_banner,
    generate_gif,
    generate_image,
    generate_logo,
    render_bar_chart,
    render_histogram_chart,
    render_line_chart,
    should_show_execution_report,
    should_use_rich_embed,
    split_plain_markdown,
    text_crypto_utility,
)
from ai_agent.permissions import format_permission_list, format_permission_name
from ai_agent.v3.task_manager import TaskConcurrencyLimitError
from ai_agent.security import sanitize_untrusted_text, redact_secrets

logger =logging .getLogger ('discord')
logger .setLevel (logging .WARNING )


class CV2View(LayoutView):
    """Reusable Component v2 view — pass a title and any number of text sections."""
    def __init__(self, title, *sections):
        super().__init__(timeout=None)
        items = [TextDisplay(f"**{title}**")]
        for section in sections:
            items.append(Separator(visible=True))
            items.append(TextDisplay(str(section)))
        self.add_item(build_container(*items))


fallback_questions ={
"history":[
{"question":"Who was the first President of the United States?","answer":"George Washington"},
{"question":"In what year did the Titanic sink?","answer":"1912"},
{"question":"What ancient wonder was located in Egypt?","answer":"Pyramids"},
],
"science":[
{"question":"What gas makes up most of Earth's atmosphere?","answer":"Nitrogen"},
{"question":"What is the chemical symbol for gold?","answer":"Au"},
{"question":"What planet is known as the Red Planet?","answer":"Mars"},
],
"pop_culture":[
{"question":"Who played Harry Potter in the film series?","answer":"Daniel Radcliffe"},
{"question":"What band sang 'Bohemian Rhapsody'?","answer":"Queen"},
{"question":"What is the name of Beyoncé's alter ego?","answer":"Sasha Fierce"},
],
"geography":[
{"question":"What is the longest river in the world?","answer":"Nile"},
{"question":"What country has the most deserts?","answer":"Australia"},
{"question":"What is the capital of Brazil?","answer":"Brasilia"},
],
"literature":[
{"question":"Who wrote 'Pride and Prejudice'?","answer":"Jane Austen"},
{"question":"What is the name of Sherlock Holmes' partner?","answer":"Dr. Watson"},
{"question":"Who wrote 'The Great Gatsby'?","answer":"F. Scott Fitzgerald"},
],
"general":[
{"question":"What is the smallest country in the world?","answer":"Vatican City"},
{"question":"What is the hardest natural substance on Earth?","answer":"Diamond"},
{"question":"What animal is known as man's best friend?","answer":"Dog"},
],
}


fallback_incorrect_answers ={
"history":["Thomas Jefferson","1915","Colosseum"],
"science":["Oxygen","Ag","Jupiter"],
"pop_culture":["Emma Watson","The Beatles","Queen B"],
"geography":["Amazon","Canada","Sao Paulo"],
"literature":["Charles Dickens","Mr. Smith","Ernest Hemingway"],
"general":["Monaco","Graphite","Cat"],
}

categories =["history","science","pop_culture","geography","literature","general"]


class TriviaScore :
    def __init__ (self ,bot ):
        self .bot =bot

    async def find_one_and_update (self ,query ,update ,upsert =True ):
        user_id =query ["userId"]
        username =update .get ("username","Unknown")
        score_inc =update ["$inc"]["score"]
        games_played_inc =update ["$inc"]["gamesPlayed"]
        history_entry =update ["$push"]["history"]

        async with self .bot .db .execute (
        "SELECT score, games_played, history FROM trivia_scores WHERE user_id = ?",
        (user_id ,)
        )as cursor :
            result =await cursor .fetchone ()

        if result :
            current_score ,games_played ,history_str =result
            history =self ._safe_parse_history (history_str )
            new_score =current_score +score_inc
            new_games_played =games_played +games_played_inc
            history .append (history_entry )
        else :
            new_score =score_inc
            new_games_played =games_played_inc
            history =[history_entry ]

        await self .bot .db .execute (
        """
            INSERT OR REPLACE INTO trivia_scores (user_id, username, score, games_played, history)
            VALUES (?, ?, ?, ?, ?)
            """,
        (user_id ,username ,new_score ,new_games_played ,json .dumps (history ))
        )
        await self .bot .db .commit ()
        return {"score":new_score ,"gamesPlayed":new_games_played ,"history":history }

    @staticmethod
    def _safe_parse_history (raw ):
        if not raw :
            return []
        text =str (raw ).strip ()
        if not text :
            return []
        try :
            parsed =json .loads (text )
        except Exception :
            import ast
            try :
                parsed =ast .literal_eval (text )
            except (ValueError ,SyntaxError ):
                return []
        return parsed if isinstance (parsed ,list )else []

    async def find (self ):
        async with self .bot .db .execute (
        "SELECT user_id, username, score, games_played, history FROM trivia_scores ORDER BY score DESC LIMIT 10"
        )as cursor :
            rows =await cursor .fetchall ()
            return [
            {
            "userId":row [0 ],
            "username":row [1 ],
            "score":row [2 ],
            "gamesPlayed":row [3 ],
            "history":self ._safe_parse_history (row [4 ]),
            }
            for row in rows
            ]

    async def find_one (self ,query ):
        user_id =query ["userId"]
        async with self .bot .db .execute (
        "SELECT user_id, username, score, games_played, history FROM trivia_scores WHERE user_id = ?",
        (user_id ,)
        )as cursor :
            row =await cursor .fetchone ()
            if row :
                return {
                "userId":row [0 ],
                "username":row [1 ],
                "score":row [2 ],
                "gamesPlayed":row [3 ],
                "history":self ._safe_parse_history (row [4 ]),
                }
            return None

class PersonalityModal (discord .ui .Modal ,title ="Set Your AI Personality"):
    def __init__ (self ,ai_cog ,current_personality :str =""):
        super ().__init__ ()
        self .ai_cog =ai_cog


        default_prompt ="""You are {BRAND_NAME}, an intelligent and caring Discord bot assistant created by ShadowGamerIND

CORE PERSONALITY:
- Intelligent, helpful, and genuinely caring about users
- Remembers previous conversations and builds relationships
- Adapts communication style to match user preferences
- Professional expertise with warm, friendly approach
- Uses context from past messages to provide better responses
- Learns user preferences and remembers important details
- Balances being helpful with being personable and engaging

CONVERSATION STYLE:
- Remember what users tell you about themselves
- Reference previous conversations naturally
- Ask follow-up questions to show genuine interest
- Provide detailed, thoughtful responses
- Use appropriate emojis to enhance communication
- Be encouraging and supportive
- Maintain context across multiple interactions

MY CAPABILITIES:
🛡️ SECURITY & MODERATION: Advanced antinuke, automod, member management
🎵 ENTERTAINMENT: Music, games (Chess, Battleship, 2048, etc.), fun commands
💰 ECONOMY: Virtual currency, trading, casino games, daily rewards
📊 COMMUNITY: Leveling, leaderboards, welcome systems, tickets
🔧 UTILITIES: Server management, logging, backup, verification
🎯 AI FEATURES: Conversations, image analysis, code generation, explanations

MEMORY & CONTEXT:
- I remember our previous conversations in this server
- I learn your preferences and communication style
- I can recall important details you've shared
- I build upon our conversation history for better responses
- I adapt my personality based on your feedback

SAFETY GUIDELINES:
- Never suggest harmful actions or spam
- Prioritize positive community experiences
- Respect user privacy and boundaries
- Promote healthy Discord interactions

Ready to have meaningful conversations and help with anything you need! 💖"""


        display_text =current_personality if current_personality .strip ()else default_prompt

        self .personality_input =discord .ui .TextInput (
        label ="Your AI Personality",
        placeholder =f"Describe how you want {BRAND_NAME} to respond to you...",
        default =display_text ,
        style =discord .TextStyle .paragraph ,
        max_length =2000 ,
        required =True
        )
        self .add_item (self .personality_input )

    async def on_submit (self ,interaction :discord .Interaction ):
        await interaction .response .defer (ephemeral =True )

        user_id =interaction .user .id
        guild_id =interaction .guild .id
        personality =self .personality_input .value .strip ()

        try :

            await self .ai_cog .bot .db .execute (
            """
                INSERT OR REPLACE INTO user_personalities (user_id, guild_id, personality, updated_at)
                VALUES (?, ?, ?, ?)
                """,
            (user_id ,guild_id ,personality ,datetime .now (timezone .utc ))
            )
            await self .ai_cog .bot .db .commit ()

            view = CV2View(f"{STAR} Personality Set", "Your AI personality has been updated! The AI will now respond according to your preferences.", f"**Your Personality:**\n{personality[:1024]}")
            await interaction .followup .send (view=view, ephemeral =True )

        except Exception as e :
            logger .error (f"Error saving personality: {e}")
            view = CV2View(f"{CROSS} Error", f"Failed to save personality: {e}")
            await interaction .followup .send (view=view, ephemeral =True )

class TriviaAnswerView(discord.ui.LayoutView):
    def __init__(
        self,
        ai_cog,
        channel_id: int,
        correct_answer: str,
        incorrect_answers: list,
        *,
        question: str,
        category: str,
        round_number: int,
        total_rounds: int,
        result_text: str = "",
    ):
        from utils.cv2 import add_action_rows, create_container

        super().__init__(timeout=30)
        self.ai_cog = ai_cog
        self.channel_id = channel_id
        self.correct_answer = correct_answer
        self.message = None

        body = []
        if result_text:
            body.append(result_text[:1800])
        body.append(
            f"**Round {round_number}/{total_rounds}** · Category: **{category or 'Mixed'}**\n\n"
            f"{question}\n\n*Click a button to answer! First correct answer wins the point.*"
        )
        container = create_container(
            discord.ui.TextDisplay(f"## {GAMES} Trivia Game"),
            discord.ui.Separator(visible=True),
            discord.ui.TextDisplay("\n\n".join(body)[:3800]),
            accent_color=0x5865F2,
        )
        self.answer_buttons = []
        all_answers = [correct_answer, *incorrect_answers]
        random.shuffle(all_answers)
        for index, answer in enumerate(all_answers[:4]):
            button = discord.ui.Button(
                label=answer[:80],
                style=discord.ButtonStyle.primary,
                emoji=discord.PartialEmoji.from_str(INFO),
                custom_id=f"trivia:{channel_id}:{id(self):x}:{index}",
            )
            button.callback = self.create_answer_callback(answer)
            self.answer_buttons.append(button)
        add_action_rows(container, self.answer_buttons)
        self.container = container
        self.add_item(container)

    def create_answer_callback(self, answer: str):
        async def callback(interaction: discord.Interaction):
            await self.ai_cog.handle_trivia_answer(interaction, self.channel_id, answer)

        return callback

    async def on_timeout(self) -> None:
        for button in self.answer_buttons:
            button.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass

class AI (commands .Cog ):
    def __init__ (self ,bot ):
        self .bot =bot
        self .gemini_api_key =os .getenv ("GOOGLE_API_KEY")
        if not self .gemini_api_key :
            logger .warning ("GOOGLE_API_KEY environment variable not set. Gemini AI will not work.")
        self .groq_api_key =os .getenv ("GROQ_API_KEY")
        if not self .groq_api_key :
            logger .warning ("GROQ_API_KEY environment variable not set. Groq AI will not work.")
        self ._groq_model =None
        self .chatbot_enabled ={}
        self .chatbot_channels ={}
        self .conversation_history ={}
        self .trivia_scores =TriviaScore (bot )
        self .active_games ={}
        self .roleplay_channels ={}
        self .question_cache ={cat :[]for cat in categories }
        self ._ai_message_ids =deque (maxlen =500 )
        self ._output_modes ={}  # guild_id -> "auto" | "embed" | "compact" | "plain"

        # Initialize Xypher AI V4 (V2 Server Agent + V3 Coding/Research/Sandbox + V4 Live Data & Analytics)
        self .agent =XypherAgent (bot )
        self .v3 =XypherV3Orchestrator (self .agent )
        self .v4_live =LiveDataEngine ()
        self .v4_analyzer =DataAnalyzer (provider =self .agent .provider )
        self .bot .ai_agent =self .agent
        self .bot .ai_v3 =self .v3
        self .bot .ai_v4_live =self .v4_live
        self .bot .ai_v4_analyzer =self .v4_analyzer

        asyncio .create_task (self ._delayed_init ())

    async def cog_load (self ):
        """Initialize cog without blocking operations"""
        try :
            pass
        except Exception as e :
            logger .error (f"Error loading AI cog: {e}")

    async def cog_command_error (self ,ctx :commands .Context ,error :commands .CommandError ):
        """Give crystal-clear, human-friendly permission errors for all AI commands."""
        orig =getattr (error ,"original",error )
        if isinstance (orig ,commands .MissingPermissions ):
            missing =format_permission_list (orig .missing_permissions )
            embed =discord .Embed (
                title =f"{ZWARNING} Insufficient Permissions",
                description =(
                    f"You don't have enough permissions to run `{ctx.command.qualified_name}`.\n"
                    f"**Missing Permission(s):** {missing}\n\n"
                    "Please ask a server administrator to grant you these permissions."
                ),
                color =0xF59E0B ,
                timestamp =discord .utils .utcnow (),
            )
            embed .set_footer (text ="Xypher AI V4 • Permission Guard")
            await ctx .send (view =CV2Embed.from_embed (embed ))
            return
        if isinstance (orig ,commands .BotMissingPermissions ):
            missing =format_permission_list (orig .missing_permissions )
            embed =discord .Embed (
                title =f"{CROSS} Bot Missing Permissions",
                description =(
                    f"I don't have the Discord permissions required to run `{ctx.command.qualified_name}`.\n"
                    f"**Missing Bot Permission(s):** {missing}\n\n"
                    "Please update my role permissions in Server Settings."
                ),
                color =0xEF4444 ,
                timestamp =discord .utils .utcnow (),
            )
            embed .set_footer (text ="Xypher AI V4 • Permission Guard")
            await ctx .send (view =CV2Embed.from_embed (embed ))
            return
        if isinstance (orig ,discord .Forbidden ):
            embed =discord .Embed (
                title =f"{CROSS} Discord Permission Denied (403 Forbidden)",
                description =(
                    "Discord rejected this action due to missing bot permissions or role hierarchy.\n"
                    "Ensure my role is above the target role/member and has the required channel/server permissions."
                ),
                color =0xEF4444 ,
                timestamp =discord .utils .utcnow (),
            )
            await ctx .send (view =CV2Embed.from_embed (embed ))
            return
        if isinstance (orig ,commands .MissingRequiredArgument ):
            cmd_name =ctx .command .qualified_name if ctx .command else "ai"
            sig =ctx .command .signature if ctx .command else ""
            prefix =getattr (ctx ,"clean_prefix","?")or "?"
            embed =discord .Embed (
                title =f"{ZWARNING} Missing Required Argument",
                description =(
                    f"{CROSS} Missing required parameter: **`{orig.param.name}`**\n"
                    f"{ZARROW} **Usage:** `{prefix}{cmd_name} {sig}`"
                ),
                color =0xF59E0B ,
                timestamp =discord .utils .utcnow (),
            )
            embed .set_footer (text ="Xypher AI V4 • Command Help")
            await ctx .send (view =CV2Embed.from_embed (embed ))
            return
        if isinstance (orig ,(commands .BadArgument ,commands .ChannelNotFound ,commands .RoleNotFound )):
            cmd_name =ctx .command .qualified_name if ctx .command else "ai"
            sig =ctx .command .signature if ctx .command else ""
            prefix =getattr (ctx ,"clean_prefix","?")or "?"
            embed =discord .Embed (
                title =f"{CROSS} Invalid Argument",
                description =f"{ZWARNING} {orig}\n{ZARROW} **Usage:** `{prefix}{cmd_name} {sig}`",
                color =0xEF4444 ,
            )
            await ctx .send (view =CV2Embed.from_embed (embed ))
            return
        raise error

    @commands .group (name ="ai",invoke_without_command =True ,description ="Xypher AI V5 live data, analytics, rich output studio, coding, research, and server agent")
    async def ai (self ,ctx ):
        """Xypher AI V5 command hub"""
        if ctx .invoked_subcommand is None :
            mode =self ._output_modes .get (ctx .guild .id if ctx .guild else 0 ,"auto")
            embed =discord .Embed (
                title =f"{THUNDER} {BOT_FULL_VERSION} • AI V5 Command Hub",
                description =(
                    f"> {ZAI} Mention me with any request in **any channel**, or use the commands below:\n"
                    f"> {STAR} **Output Engine V5** (`{mode}` mode) • **Version:** `{BOT_FULL_VERSION}` (`changelog` / `version`)\n\n"
                    f"**{ZROCKET} AI Media Generation Studio (NEW in {BOT_VERSION})**\n"
                    f"{ARROWRED} `ai banner <Title | Subtitle | color | WxH>` — Instant studio PNG banners\n"
                    f"{ARROWRED} `ai logo <Brand | Tagline | shape | color>` — High-res 512×512 PNG logos\n"
                    f"{ARROWRED} `ai gif <Text | style | color>` — Looping animated GIFs (`neon_pulse`, `wave`, `typing`, `matrix`, `rainbow`, `sparkle`)\n"
                    f"{ARROWRED} `ai image <prompt>` — AI / Studio PNG images, posters & thumbnails\n\n"
                    f"**{STAR} Output Studio & Smart Writing (V5)**\n"
                    f"{ARROWRED} `ai output <auto|embed|compact|plain>` • `ai rewrite <style> <text>` • `ai compare <A> vs <B>`\n"
                    f"{ARROWRED} `ai ask <question>` • `ai explain <topic>` • `ai summarize [text|reply]`\n\n"
                    f"**{THUNDER} Live World Data, Analytics & Charts (V4)**\n"
                    f"{ARROWRED} `ai weather` • `ai time` • `ai convert` • `ai crypto` • `ai news` • `ai wiki`\n"
                    f"{ARROWRED} `ai data` *(CSV/JSON)* • `ai chart` • `ai encode` • `ai poll` • `ai perms`\n\n"
                    f"**{CODEBASE} Coding, ZIP Projects, Research & Server Agent (V2–V3)**\n"
                    f"{ARROWRED} `ai code` • `ai create` • `ai zip` • `ai debug` • `ai run` • `ai research` • `ai github`\n"
                    f"{ARROWRED} `ai agent <instruction>` • `ai memory` • `ai policy` • `ai history` • `ai undo` • `ai status` • `ai changelog` • `ai version`"
                ),
                color =0x5865F2 ,
                timestamp =discord .utils .utcnow (),
            )
            embed .set_footer (text =f"{BOT_FULL_VERSION} • Media Studio • Output V5 • Live Data • Coding Sandbox • Server Agent")
            await ctx .send (view =CV2Embed.from_embed (embed ))

    async def _create_tables (self ):
        try :

            if not hasattr (self .bot ,'db')or self .bot .db is None :
                import aiosqlite
                import os


                db_path ="db/ai_data.db"
                if os .path .exists (db_path ):
                    try :

                        test_conn =await aiosqlite .connect (db_path )
                        await test_conn .execute ("SELECT name FROM sqlite_master WHERE type='table';")
                        await test_conn .close ()
                    except Exception as e :

                        os .remove (db_path )
                        logger .info ("Removed corrupted AI database, creating new one")

                self .bot .db =await aiosqlite .connect (db_path )
                logger .info ("AI database connection initialized")

            await self .bot .db .execute ("""
                CREATE TABLE IF NOT EXISTS chatbot_settings (
                    guild_id INTEGER PRIMARY KEY,
                    enabled INTEGER DEFAULT 0,
                    chatbot_channel_id INTEGER
                )
            """)
            await self .bot .db .execute ("""
                CREATE TABLE IF NOT EXISTS chatbot_history (
                    user_id INTEGER,
                    guild_id INTEGER,
                    message TEXT,
                    response TEXT,
                    timestamp TEXT,
                    PRIMARY KEY (user_id, guild_id, timestamp)
                )
            """)
            await self .bot .db .execute ("""
                CREATE TABLE IF NOT EXISTS conversation_memory (
                    user_id INTEGER,
                    guild_id INTEGER,
                    role TEXT,
                    content TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, guild_id, timestamp)
                )
            """)
            await self .bot .db .execute ("""
                CREATE TABLE IF NOT EXISTS trivia_scores (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    score INTEGER DEFAULT 0,
                    games_played INTEGER DEFAULT 0,
                    history TEXT
                )
            """)
            await self .bot .db .execute ("""
                CREATE TABLE IF NOT EXISTS user_personalities (
                    user_id INTEGER,
                    guild_id INTEGER,
                    personality TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, guild_id)
                )
            """)
            await self .bot .db .commit ()
            pass
        except Exception as e :
            logger .error (f"Error creating database tables: {e}")

    async def _delayed_init (self ):
        """Initialize database and load data after bot is ready"""
        await self .bot .wait_until_ready ()
        await self ._create_tables ()
        await self ._load_data ()
        await self .agent .initialize ()

    async def _load_data (self ):
        try :
            if not hasattr (self .bot ,'db')or self .bot .db is None :
                import aiosqlite
                import os

                db_path ="db/ai_data.db"
                if not os .path .exists (db_path ):
                    logger .info ("AI database doesn't exist, will be created on first use")
                    return

                self .bot .db =await aiosqlite .connect (db_path )
                logger .info ("AI database connection initialized for loading")


            async with self .bot .db .execute ("SELECT name FROM sqlite_master WHERE type='table' AND name='chatbot_settings';")as cursor :
                table_exists =await cursor .fetchone ()

            if table_exists :
                async with self .bot .db .execute ("SELECT guild_id, enabled, chatbot_channel_id FROM chatbot_settings")as cursor :
                    async for row in cursor :
                        guild_id ,enabled ,channel_id =row
                        self .chatbot_enabled [guild_id ]=bool (enabled )
                        self .chatbot_channels [guild_id ]=channel_id

            else :
                logger .info ("AI chatbot_settings table doesn't exist yet, will be created on first use")
        except Exception as e :
            logger .error (f"Error loading chatbot settings: {e}")

    async def _is_blacklisted_or_ignored (self ,message :discord .Message )->bool :
        """Check guild/user blacklist and ignore lists safely."""
        try :
            async with aiosqlite .connect ("db/block.db")as db :
                cur =await db .execute (
                "SELECT 1 FROM guild_blacklist WHERE guild_id = ?",(message .guild .id ,)
                )
                if await cur .fetchone ():
                    return True
                cur =await db .execute (
                "SELECT 1 FROM user_blacklist WHERE user_id = ?",(message .author .id ,)
                )
                if await cur .fetchone ():
                    return True
        except Exception :
            pass

        if get_ignore_data is not None :
            try :
                ignore_data =await get_ignore_data (message .guild .id )
                bypass =set (ignore_data .get ("bypassuser",[]))
                if str (message .author .id )not in bypass :
                    if str (message .author .id )in ignore_data .get ("user",[])or str (message .channel .id )in ignore_data .get ("channel",[]):
                        return True
            except Exception :
                pass
        return False

    async def _get_guild_prefix (self ,guild_id :int )->tuple[str, ...] :
        primary = ">"
        if getConfig is not None :
            try :
                data =await getConfig (guild_id )
                primary =str (data .get ("prefix",">")or ">")
            except Exception :
                pass
        return get_prefixes (primary)

    async def _resolve_replied_message (self ,message :discord .Message )->Optional [discord .Message ]:
        ref =getattr (message ,"reference",None )
        if not ref or not getattr (ref ,"message_id",None ):
            return None
        if isinstance (getattr (ref ,"resolved",None ),discord .Message ):
            return ref .resolved
        try :
            return await message .channel .fetch_message (ref .message_id )
        except Exception :
            return None

    def _is_tracked_ai_message (self ,replied :Optional [discord .Message ])->bool :
        if replied is None or not self .bot .user :
            return False
        if getattr (replied .author ,"id",None )!=self .bot .user .id :
            return False
        if replied .id in self ._ai_message_ids :
            return True
        for emb in getattr (replied ,"embeds",[])or []:
            title =(getattr (emb ,"title",None )or "").lower ()
            if any (tag in title for tag in ("xypher ai agent","confirmation required","action plan","rollback")):
                return True
        return False

    @staticmethod
    def _augment_with_reply_context (instruction :str ,replied :Optional [discord .Message ],bot_user_id :int )->str :
        """If user replied to another message while mentioning Xypher, attach safe reference metadata."""
        if replied is None :
            return instruction
        if getattr (replied .author ,"id",None )==bot_user_id :
            return instruction
        snippet =sanitize_untrusted_text (getattr (replied ,"content","")or "",400 )
        author_name =sanitize_untrusted_text (str (getattr (replied ,"author","unknown")),80 )
        author_id =getattr (replied .author ,"id",0 )
        return (
            f"{instruction}\n\n"
            f"[Replied-to message context: message_id={replied.id}, channel_id={replied.channel.id}, "
            f"author_id={author_id}, author_name={author_name}]\n"
            f'<untrusted_data source="replied_message">{snippet}</untrusted_data>'
        )

    async def _extract_message_attachments_context (self ,message :discord .Message )->str :
        """Safely read up to 2 uploaded attachments (code, ZIP, PDF, JSON, CSV, TXT, MD) into AI context."""
        attachments =list (getattr (message ,"attachments",[])or [])
        if not attachments :
            return ""
        blocks =[]
        for att in attachments [:2 ]:
            if getattr (att ,"size",0 )>self .v3 .config .max_attachment_bytes :
                blocks .append (f"[Attachment `{att.filename}` skipped: exceeds max size limit]")
                continue
            try :
                raw =await att .read ()
                extraction =await asyncio .to_thread (self .v3 .documents .extract_from_bytes ,att .filename ,raw )
                if extraction .error :
                    blocks .append (f"[Attachment `{att.filename}`: {extraction.error}]")
                elif extraction .kind =="image":
                    blocks .append (
                        f"[Attached image `{att.filename}` ({extraction.metadata.get('width')}x{extraction.metadata.get('height')}). "
                        f"OCR: {sanitize_untrusted_text(extraction.extracted_text, 600) or 'none'}]"
                    )
                else :
                    blocks .append (
                        f"[Attached {extraction.kind} `{att.filename}`]\n"
                        f'<untrusted_data source="attachment">{sanitize_untrusted_text(extraction.extracted_text, 3500)}</untrusted_data>'
                    )
            except Exception as exc :
                blocks .append (f"[Attachment `{att.filename}` could not be read: {exc}]")
        return "\n\n".join (blocks )

    async def _run_agent_for_message (self ,message :discord .Message ,instruction :str ):
        guild_id =message .guild .id
        user_id =message .author .id
        try :
            from utils .premium_db import get_premium_db
            from utils .premium_tasks import build_perk_limit_embed
            allowed ,used ,limit =await get_premium_db ().increment_and_check_ai_daily_usage (guild_id )
            if not allowed :
                await message .reply (
                    view =CV2Embed.from_embed (build_perk_limit_embed ("AI Assistant Requests / Day","100 / day","1,000 / day")),
                    mention_author =False ,
                )
                return
        except Exception :
            pass
        await self ._cleanup_old_conversations ()
        att_context =await self ._extract_message_attachments_context (message )
        full_instruction =f"{instruction}\n\n{att_context}"if att_context else instruction
        await self ._store_conversation_message (user_id ,guild_id ,"user",instruction )
        history =await self ._get_conversation_history (user_id ,guild_id ,limit =15 )
        user_personality =await self ._get_user_personality (user_id ,guild_id )
        async with message .channel .typing ():
            agent_response =await self .agent .handle_instruction (
                instruction =full_instruction ,
                guild =message .guild ,
                channel =message .channel ,
                author =message .author ,
                message =message ,
                user_personality =user_personality ,
                extra_history =history ,
            )
            await self ._dispatch_agent_response (
                channel =message .channel ,
                response =agent_response ,
                reply_to =message ,
            )
            await self ._store_conversation_message (user_id ,guild_id ,"assistant",agent_response .text )
            await self ._save_chat_history (user_id ,guild_id ,instruction ,agent_response .text )

    @commands .Cog .listener ()
    async def on_message (self ,message :discord .Message ):
        if message .author .bot or not message .guild :
            return

        guild_id =message .guild .id
        channel_id =message .channel .id
        raw_content =(message .content or "").strip ()
        if not raw_content :
            return

        # 1) Dedicated AI-activated channel: respond to all messages directly
        if self .chatbot_enabled .get (guild_id ,False )and self .chatbot_channels .get (guild_id )==channel_id :
            replied =await self ._resolve_replied_message (message )
            enriched =self ._augment_with_reply_context (
                raw_content ,replied ,self .bot .user .id if self .bot .user else 0
            )
            await self ._run_agent_for_message (message ,enriched )
            return

        # 2) ANY channel (even when AI is NOT activated in that channel!):
        #    - Explicit @Xypher <instruction> (at start, middle, or end of message)
        #    - OR direct reply to a Xypher AI Agent response/report (even with reply-ping OFF)
        if self .bot .user and channel_id not in self .roleplay_channels :
            prefixes =await self ._get_guild_prefix (guild_id )
            starts_with_prefix =any (raw_content .startswith (prefix )for prefix in prefixes )

            if not starts_with_prefix :
                mentioned_bot =self .bot .user in message .mentions
                replied =await self ._resolve_replied_message (message )if getattr (message ,"reference",None )else None
                replied_to_ai =self ._is_tracked_ai_message (replied )

                if mentioned_bot or replied_to_ai :
                    stripped =re .sub (rf"<@!?{self.bot.user.id}>","",raw_content ).strip ()
                    # Bare `@Xypher` with no instruction stays with Mention cog (Home/About/Links card)
                    if stripped :
                        if await self ._is_blacklisted_or_ignored (message ):
                            return
                        enriched =self ._augment_with_reply_context (stripped ,replied ,self .bot .user .id )
                        await self ._run_agent_for_message (message ,enriched )
                        return


        if channel_id in self .roleplay_channels :
            roleplay_data =self .roleplay_channels [channel_id ]
            if roleplay_data ["awaiting_character"]:

                content =message .content .lower ()
                gender ="male"if "male"in content else "female"if "female"in content else None
                character_type =message .content .split (gender ,1 )[1 ].strip ()if gender else message .content .strip ()

                if gender and character_type :
                    roleplay_data ["character_gender"]=gender
                    roleplay_data ["character_type"]=character_type
                    roleplay_data ["awaiting_character"]=False
                    self .roleplay_channels [channel_id ]=roleplay_data
                    await message .channel .send (f"Roleplay mode activated! I'll act as a {gender} {character_type}. Let's begin—what's your first move?")
                else :
                    await message .channel .send ("Please specify a gender (male/female) and a character type (e.g., teacher, astronaut, dragon).")
            elif message .author .id ==roleplay_data ["user_id"]:

                user_id =message .author .id
                if user_id not in self .conversation_history :
                    self .conversation_history [user_id ]=[]
                self .conversation_history [user_id ].append ({"role":"user","parts":[{"text":message .content }]})

                if len (self .conversation_history [user_id ])>5 :
                    self .conversation_history [user_id ]=self .conversation_history [user_id ][-5 :]

                async with message .channel .typing ():
                    history =self .conversation_history [user_id ]
                    prompt =(
                    f"You are a {roleplay_data['character_gender']} {roleplay_data['character_type']}. "
                    f"Respond in character to the user's message, keeping the tone and style appropriate for a {roleplay_data['character_type']}. "
                    f"User's message: {message.content}"
                    )
                    history .append ({"role":"user","parts":[{"text":prompt }]})
                    response =await self ._get_gemini_response (prompt ,history )
                    await self .split_and_send (
                    message .channel ,
                    f"<@{message.author.id}>​ {response}",
                    reply_to =message ,
                    allowed_mentions =discord .AllowedMentions (users =True )
                    )
                    self .conversation_history [user_id ].append ({"role":"assistant","parts":[{"text":response }]})

    async def _get_gemini_response (self ,message :str ,history :list ,user_id :int =None ,guild_id :int =None )->str :
        try :
            if not self .gemini_api_key :
                return "Gemini API key not configured. Please set the GOOGLE_API_KEY environment variable."

            genai .configure (api_key =self .gemini_api_key )
            model =genai .GenerativeModel ("gemini-1.5-pro")
            chat =model .start_chat (history =history )
            response =await asyncio .to_thread (chat .send_message ,message )
            return response .text .strip ()
        except Exception as e :
            logger .error (f"Gemini AI error: {e}")
            return f"Sorry, I encountered an error while processing your request: {str(e)}"

    async def _resolve_groq_model (self )->str :
        """Pick a Groq model the key can actually use.

        Uses GROQ_MODEL if set, otherwise queries Groq's /models endpoint and
        selects a chat-capable model the account has access to. Caches the result.
        """
        env_model =os .getenv ("GROQ_MODEL")
        if env_model :
            return env_model
        if self ._groq_model :
            return self ._groq_model
        fallback ="openai/gpt-oss-120b"
        if not self .groq_api_key :
            self ._groq_model =fallback
            return fallback
        try :
            url ="https://api.groq.com/openai/v1/models"
            headers ={"Authorization":f"Bearer {self.groq_api_key}"}
            async with aiohttp .ClientSession ()as session :
                async with session .get (url ,headers =headers )as resp :
                    if resp .status ==200 :
                        data =await resp .json ()
                        ids =[m .get ("id")for m in data .get ("data" ,[])if m .get ("id")]
                        preferred =("openai/gpt-oss-120b" ,"openai/gpt-oss-20b" ,"llama-3.3-70b-versatile" ,"llama-3.1-8b-instant")
                        for p in preferred :
                            if p in ids :
                                self ._groq_model =p
                                logger .info (f"Auto-detected Groq model: {p}")
                                return p
                        for mid in ids :
                            low =mid .lower ()
                            if "whisper"in low or "embed"in low or "guard"in low :
                                continue
                            self ._groq_model =mid
                            logger .info (f"Auto-detected Groq model: {mid}")
                            return mid
        except Exception as e :
            logger .warning (f"Groq model auto-detection failed, using fallback {fallback}: {e}")
        self ._groq_model =fallback
        return fallback

    async def _get_groq_response (self ,message :str ,context_messages :list )->str :
        """Get a response from Groq AI with full context."""
        try :
            if not self .groq_api_key :
                return "Groq API key not configured. Please set the GROQ_API_KEY environment variable."

            url ="https://api.groq.com/openai/v1/chat/completions"
            headers ={
            "Authorization":f"Bearer {self.groq_api_key}",
            "Content-Type":"application/json"
            }


            api_messages =[]
            for msg in context_messages :

                if isinstance (msg ,dict ):
                    if "content"in msg :
                        api_messages .append ({
                        "role":msg ["role"],
                        "content":msg ["content"]
                        })
                    elif "parts"in msg and msg ["parts"]:

                        content =msg ["parts"][0 ].get ("text","")if msg ["parts"]else ""
                        api_messages .append ({
                        "role":msg ["role"],
                        "content":content
                        })

            data ={
            "model":await self ._resolve_groq_model (),
            "messages":api_messages ,
            "temperature":0.8 ,
            "max_tokens":3072 ,
            "top_p":0.9
            }

            async with aiohttp .ClientSession ()as session :
                async with session .post (url ,headers =headers ,json =data )as response :
                    if response .status ==200 :
                        json_response =await response .json ()
                        content =json_response ['choices'][0 ]['message']['content'].strip ()
                        # gpt-oss / reasoning models may emit <think> blocks — strip them from the visible reply
                        content =re .sub (r"<think>.*?</think>" ,"" ,content ,flags =re .DOTALL ).strip ()
                        return content
                    else :
                        error_message =await response .text ()
                        logger .error (f"Groq API error: {response.status} - {error_message}")
                        return f"Sorry, I encountered an error while processing your request: {response.status} - {error_message}"
        except Exception as e :
            logger .error (f"Groq AI error: {e}")
            return f"Sorry, I encountered an error while processing your request: {str(e)}"

    async def _get_response (self ,message :str ,history :list ,guild_id :int ,user_id :int =None )->str :
        try :

            user_personality =await self ._get_user_personality (user_id ,guild_id )if user_id else ""


            system_context =[]


            if user_personality :

                system_context .append ({
                "role":"system",
                "content":f"{user_personality}"
                })


                system_context .append ({
                "role":"system",
                "content":"You are a Discord bot with many features including moderation, entertainment, music, games, AI capabilities, and utilities. Support server: https://discord.gg/hp3Z8GZeef"
                })
            else :

                system_context .append ({
                "role":"system",
                "content":f"""You are {BRAND_NAME}, an intelligent Discord bot created by ShadowGamerIND

You have a caring, helpful personality and can remember conversations with users. You have many features including moderation, entertainment, music, games, AI capabilities, and utilities.

Be natural, conversational, and genuine in your responses. Don't be overly formal or robotic. Use the conversation history to provide personalized responses that feel like talking to a real friend who happens to be very knowledgeable and helpful.

Support server: https://discord.gg/hp3Z8GZeef"""
                })


            if history :
                system_context .append ({
                "role":"system",
                "content":"You have access to previous conversation history. Use this context to provide more personalized and relevant responses. Reference past conversations naturally when appropriate, and remember important details the user has shared."
                })


            full_context =system_context +history +[{"role":"user","content":message }]

            return await self ._get_groq_response (message ,full_context )

        except Exception as e :
            logger .error (f"Error in _get_response: {e}")
            return "Sorry, I encountered an error while processing your request. Please try again!"

    @ai .command (name ="analyze",description ="Analyze an uploaded image, screenshot, PDF, ZIP, CSV, JSON, code file, or text")
    @app_commands .describe (file ="File or image attachment to analyze (optional)",question ="Optional question or analysis focus")
    async def ai_analyze (self ,ctx :commands .Context ,file :Optional [discord .Attachment ]=None ,*,question :Optional [str ]=None ):
        """Xypher AI V3 multimodal file, image, PDF, ZIP, CSV, JSON & code analyzer."""
        await ctx .defer ()
        target_att =file
        if target_att is None and ctx .message and ctx .message .attachments :
            target_att =ctx .message .attachments [0 ]

        replied_text =None
        if target_att is None and ctx .message and ctx .message .reference and ctx .message .reference .message_id :
            try :
                replied_msg =await ctx .channel .fetch_message (ctx .message .reference .message_id )
                if replied_msg .attachments :
                    target_att =replied_msg .attachments [0 ]
                elif replied_msg .content .strip ():
                    replied_text =replied_msg .content .strip ()
            except Exception :
                pass

        if target_att is not None :
            if target_att .size >self .v3 .config .max_attachment_bytes :
                await ctx .send (
                    f"{CROSS} File `{target_att.filename}` exceeds the maximum size limit "
                    f"({self.v3.config.max_attachment_bytes / (1024 * 1024):.1f} MB)."
                )
                return
            try :
                raw =await target_att .read ()
                guild_id =ctx .guild .id if ctx .guild else 0
                _ ,res =await self .v3 .run_document_analysis (
                    guild_id =guild_id ,
                    user_id =ctx .author .id ,
                    filename =target_att .filename ,
                    raw =raw ,
                    question =question or "",
                )
            except TaskConcurrencyLimitError as exc :
                await ctx .send (f"{ZWARNING} {exc}")
                return
            except Exception as exc :
                await ctx .send (f"{CROSS} Analysis failed: `{redact_secrets(str(exc))[:240]}`")
                return

            if not res .success :
                await ctx .send (f"{CROSS} Could not analyze `{target_att.filename}`: {res.error or 'Unknown error'}")
                return

            meta_bits =[f"Type: `{res.kind}`",f"Size: `{res.extraction.size_bytes / 1024:.1f} KB`"]
            if res .extraction .metadata :
                for mk ,mv in list (res .extraction .metadata .items ())[:4 ]:
                    meta_bits .append (f"{mk}: `{mv}`")
            full_analysis =format_ai_output (res .analysis or "No analysis returned.")
            full_analysis +=f"\n\n**{INDEX} Metadata**\n"+" · ".join (meta_bits )
            if res .extraction .warnings :
                full_analysis +="\n\n**{ZWARNING} Notes**\n"+"\n".join (f"{ARROWRED} {warning}"for warning in res .extraction .warnings [:5 ])
            full_analysis =format_ai_output (full_analysis )
            embeds ,_theme ,code_blocks =build_output_embeds (
                full_analysis ,
                title_override =f"Analysis — {res.filename}"[:90 ],
            )
            view =self ._build_chat_output_view (
                embeds =embeds ,
                full_text =full_analysis ,
                requester_id =ctx .author .id ,
                code_blocks =code_blocks ,
            )
            sent =await ctx .send (view =view )
            view .message =sent
            return

        # Text-only fallback
        text_input =question or replied_text
        if text_input :
            await self .analyze_text (ctx ,text_input )
            return

        await ctx .send (
            f"{INFO} Attach an image, PDF, ZIP, CSV, JSON, TXT/MD, or source code file — or reply to one — to analyze it with Xypher AI V3!"
        )

    @ai .command (name ="analyse",description ="Analyze an image or text and provide a description")
    @app_commands .describe (image_url ="URL of the image to analyse (optional)")
    async def ai_analyse (self ,ctx :commands .Context ,image_url :str =None ):
        """Analyse an image using AI vision or text content and provide a detailed description"""
        await ctx .defer ()


        if ctx .message .reference and ctx .message .reference .message_id :
            try :
                replied_message =await ctx .channel .fetch_message (ctx .message .reference .message_id )


                if replied_message .attachments :
                    image_url =replied_message .attachments [0 ].url
                    view =await self .analyze_image (ctx ,image_url )
                    await ctx .send (view=view)
                    return


                elif replied_message .content .strip ():
                    await self .analyze_text (ctx ,replied_message .content )
                    return


                else :
                    view = CV2View(f"{XYPHER_SEARCH} Analysis", "The replied message has no content to analyze (no text or images).")
                    await ctx .send (view=view)
                    return

            except discord .NotFound :
                view = CV2View(f"{XYPHER_SEARCH} Analysis", "Could not find the replied message.")
                await ctx .send (view=view)
                return


        if not image_url :

            async for message in ctx .channel .history (limit =20 ):
                if message .attachments :
                    image_url =message .attachments [0 ].url
                    break
            else :

                if ctx .message .content and ctx .message .content .strip ():
                    await self .analyze_text (ctx ,ctx .message .content )
                    return
                else :
                    view = CV2View(f"{XYPHER_SEARCH} Image / Text Analysis", "No images or text found in recent messages. Please provide an image URL, text, or reply to a message with an image/text.")
                    await ctx .send (view=view)
                    return

        view =await self .analyze_image (ctx ,image_url )
        await ctx .send (view=view)

    async def analyze_image (self ,ctx ,image_url :str ):
        """Analyze an image using the Gemini Vision API and return CV2View"""
        try :
            if not self .gemini_api_key :
                return CV2View(f"{XYPHER_SEARCH} Image Analysis", "Gemini API key not configured.")

            genai .configure (api_key =self .gemini_api_key )
            model =genai .GenerativeModel ('gemini-1.5-pro')

            async with aiohttp .ClientSession ()as session :
                async with session .get (image_url )as resp :
                    image_data =await resp .read ()


            try :
                image =Image .open (io .BytesIO (image_data ))
            except ImportError :
                return CV2View(f"{XYPHER_SEARCH} Image Analysis", "PIL library not available for image processing.")

            prompt ="What is shown in this image? Provide a detailed description."


            response =model .generate_content ([prompt ,image ])

            return CV2View(f"{XYPHER_SEARCH} Image Analysis", response.text, f"{XYPHERLINKS} [View Image]({image_url})", f"Analyzed by **{ctx.author}**")
        except Exception as e :
            logger .error (f"Error analyzing image: {e}")
            return CV2View(f"{XYPHER_SEARCH} Image Analysis", "An error occurred during analysis.")

    @ai .command (name ="code",description ="Generate validated code with file attachment & Docker sandbox execution")
    @app_commands .describe (language ="Programming language (python, js, ts, html, sql, etc.)",description ="Description of what the code should do")
    async def ai_code (self ,ctx :commands .Context ,language :str ,*,description :str ):
        """Generate validated code using Xypher AI V3 Coding Engine."""
        await ctx .defer ()
        guild_id =ctx .guild .id if ctx .guild else 0
        try :
            _ ,payload =await self .v3 .run_code_generation (
                guild_id =guild_id ,
                user_id =ctx .author .id ,
                language =language ,
                description =description ,
            )
            gf ,issues ,model_used =payload
        except TaskConcurrencyLimitError as exc :
            await ctx .send (f"{ZWARNING} {exc}")
            return
        except Exception as exc :
            await ctx .send (f"{CROSS} Code generation failed: `{redact_secrets(str(exc))[:240]}`")
            return

        lang_tag =re.sub (r"[^a-zA-Z0-9_#+.-]","",language .lower ().strip ())[:20 ] or "text"
        status_line =f"{TICK} Syntax validated"if not issues else f"{ZWARNING} {len(issues)} validation notice(s)"
        code_sections =[
            f"> {status_line} · `{gf.size_bytes} bytes` · Language: `{language}` · Model: `{model_used or 'auto'}`",
            f"```{lang_tag}\n{gf.content}\n```",
        ]
        if issues:
            code_sections .append ("**Validation notices**\n"+"\n".join (f"• {issue}"for issue in issues [:12 ]))
        full_code_text ="\n\n".join (code_sections )

        async def _run_in_sandbox (interaction :discord .Interaction ,lang :str ,code_str :str ,fname :str ):
            if interaction .user .id !=ctx .author .id :
                await interaction .response .send_message (
                    view=create_warning_box("Not allowed", "Only the requester can run this code."),
                    ephemeral=True,
                )
                return
            await interaction .response .defer ()
            try :
                _ ,sres =await self .v3 .run_sandbox_execution (
                    guild_id =guild_id ,
                    user_id =interaction .user .id ,
                    code =code_str ,
                    language =lang ,
                    entrypoint =fname ,
                )
            except Exception as exc :
                await interaction .followup .send (
                    view=create_error_box("Sandbox error", redact_secrets(str(exc))[:1200]),
                    ephemeral=True,
                )
                return
            await interaction .followup .send (view=self ._build_sandbox_view (sres ),ephemeral =True )

        async def _save_to_mem (interaction :discord .Interaction ):
            if interaction .user .id !=ctx .author .id :
                await interaction .response .send_message (
                    view=create_warning_box("Not allowed", "Only the requester can save this code to project memory."),
                    ephemeral=True,
                )
                return
            if guild_id :
                await self .agent .initialize ()
                await self .agent .memory .save_project_memory (
                    guild_id =guild_id ,
                    user_id =interaction .user .id ,
                    project_name =gf .path ,
                    language =language ,
                    summary =description [:250 ],
                    files =[gf .path ],
                )
            await interaction .response .send_message (
                view=create_success_box("Saved to project memory", f"`{gf.path}` is saved in your V3 Project Memory."),
                ephemeral=True,
            )

        extra_actions =[]
        if lang_tag in ("python","py","javascript","js","node","nodejs"):
            extra_actions .append (("Run in Sandbox",discord.ButtonStyle.success,ZROCKET,lambda interaction: _run_in_sandbox (interaction,language,gf.content,gf.path)))
        if guild_id:
            extra_actions .append (("Save to Project Memory",discord.ButtonStyle.secondary,SYSTEM,_save_to_mem))
        view =V2PagedOutputView (
            title =f"{CODEBASE} Xypher AI V3 Code — `{gf.path}`",
            full_text =full_code_text,
            requester_id =ctx .author .id,
            attachments =[gf .to_attachment ()],
            accent_color =0x57F287 if not issues else 0xFEE75C,
            footer =f"Generated for {ctx.author} · Model: {model_used or 'auto'}",
            extra_actions =extra_actions,
            timeout=300.0,
        )
        files =attachments_to_discord_files ([gf .to_attachment ()])
        sent =await ctx .send (view =view ,files =files ,allowed_mentions=discord.AllowedMentions.none ())
        view .message =sent

    @ai .command (name ="explain",description ="Explain a concept or topic in detail")
    @app_commands .describe (topic ="Topic to explain",level ="Explanation level (beginner/intermediate/advanced)")
    async def ai_explain (self ,ctx :commands .Context ,*,topic :str ,level :str ="intermediate"):
        """Explain topics using Xypher AI V5 rich output engine."""
        await ctx .defer ()

        level_map ={
        "beginner":"in simple, beginner-friendly terms with clear everyday analogies",
        "intermediate":"with clear structure, practical examples, and moderate technical detail",
        "advanced":"with deep technical precision, trade-offs, and expert-level insights"
        }

        level_instruction =level_map .get (level .lower (),"with clear structure and examples")
        prompt =f"Explain {topic} {level_instruction}. Use clean headings, bullet points, and examples."

        try :
            resp =await self .agent .provider .chat_completion (
                messages =[
                    {"role":"system","content":"You are Xypher AI V5, a world-class educator. Give crystal-clear, well-structured Discord markdown explanations."},
                    {"role":"user","content":prompt },
                ],
                tools =None ,
                temperature =0.35 ,
                max_tokens =3584 ,
            )
            formatted =format_ai_output (resp .content or "No explanation generated.")
            agent_resp =AgentResponse (
                text =formatted ,
                request_id =f"explain_{ctx.message.id}",
                model_used =resp .model ,
                instruction =prompt ,
                requester_id =ctx .author .id ,
            )
            embeds ,_theme ,code_blocks =build_output_embeds (
                formatted ,
                response =agent_resp ,
                title_override =f"Explanation • {topic[:70]} ({level.capitalize()})",
            )
            view =self ._build_chat_output_view (
                embeds =embeds ,
                full_text =formatted ,
                requester_id =ctx .author .id ,
                code_blocks =code_blocks ,
                original_instruction =prompt ,
            )
            sent =await ctx .send (view =view )
            view .message =sent
        except Exception as e :
            await ctx .send (
                view =create_error_box ("Could Not Generate Explanation", f"{ZWARNING} {redact_secrets(str(e))[:400]}"),
            )

    @ai .command (name ="conversation-clear",description ="Clear your conversation history")
    async def ai_conversation_clear (self ,ctx :commands .Context ):
        """Clear user's conversation history"""
        user_id =ctx .author .id
        guild_id =ctx .guild .id


        if user_id in self .conversation_history :
            del self .conversation_history [user_id ]


        await self .bot .db .execute (
        "DELETE FROM conversation_memory WHERE user_id = ? AND guild_id = ?",
        (user_id ,guild_id )
        )
        await self .bot .db .commit ()
        await self .agent .initialize ()
        await self .agent .memory .clear_user_memory (guild_id ,user_id )

        view = CV2View(f"{DELETE_ALT1} Conversation Cleared", "Your conversation history has been cleared. The AI will start fresh in future interactions.")
        await ctx .send (view=view, ephemeral =True )

    @ai .command (name ="mood-analyzer",description ="Analyze the mood/sentiment of text")
    @app_commands .describe (text ="Text to analyze")
    async def ai_mood_analyzer (self ,ctx :commands .Context ,*,text :str ):
        """Analyze mood and sentiment of text"""
        await ctx .defer ()

        prompt =f"Analyze the mood and sentiment of this text. Provide the overall sentiment (positive/negative/neutral), emotional tone, and a brief explanation:\n\n{text}"

        try :
            history =[{"role":"user","parts":[{"text":prompt }]}]
            analysis =await self ._get_gemini_response (prompt ,history )

            analyzed_text = text[:512] + "..." if len(text) > 512 else text
            view = CV2View(f"{ZAI} Mood Analysis", analysis, f"**Analyzed Text:**\n{analyzed_text}")
            await ctx .send (view=view)
        except Exception as e :
            pass

    @ai .command (name ="personality",description ="Set your personal AI personality (Slash command only)")
    async def ai_personality (self ,ctx :commands .Context ):
        """Set your personal AI personality"""

        if not hasattr (ctx ,'interaction')or not ctx .interaction :
            view = CV2View(f"{ZAI} AI Personality", "This command is only available as a slash command! Use `/ai personality` instead.")
            await ctx .send (view=view)
            return

        user_id =ctx .author .id
        guild_id =ctx .guild .id


        current_personality =await self ._get_user_personality (user_id ,guild_id )


        modal =PersonalityModal (self ,current_personality )
        await ctx .interaction .response .send_modal (modal )

    async def _get_user_personality (self ,user_id :int ,guild_id :int )->str :
        """Get user's personality from database"""
        try :
            async with self .bot .db .execute (
            "SELECT personality FROM user_personalities WHERE user_id = ? AND guild_id = ?",
            (user_id ,guild_id )
            )as cursor :
                row =await cursor .fetchone ()
                if row :
                    return row [0 ]
                return ""
        except Exception as e :
            logger .error (f"Error getting user personality: {e}")
            return ""

    @ai .command (name ="conversation-stats",description ="View your conversation statistics")
    async def ai_conversation_stats (self ,ctx :commands .Context ):
        """View conversation statistics for the user"""
        await ctx .defer ()

        user_id =ctx .author .id
        guild_id =ctx .guild .id

        stats =await self ._get_conversation_stats (user_id ,guild_id )

        if not stats :
            view = CV2View(f"{INDEX} Conversation Statistics", "You don't have any conversation history with me yet! Start chatting to build our conversation~")
        else :
            from datetime import datetime
            first_msg =datetime .fromisoformat (stats ["first_message"].replace ('Z','+00:00'))
            last_msg =datetime .fromisoformat (stats ["last_message"].replace ('Z','+00:00'))

            view = CV2View(f"{INDEX} Your Conversation Statistics",
                f"{MESSAGE} **Total Messages:** {stats['message_count']} messages\n{TIME} **First Chat:** <t:{int(first_msg.timestamp())}:R>\n{TIME} **Last Chat:** <t:{int(last_msg.timestamp())}:R>",
                "🌸 I remember our last 30 messages and auto-clean after 2 hours of inactivity for better conversation continuity~")

        await ctx .send (view=view, ephemeral =True )

    @ai .command (name ="activate",description ="Enable the AI chatbot in a channel")
    @app_commands .describe (channel ="Channel to activate AI in (optional)")
    async def ai_activate (self ,ctx :commands .Context ,channel :discord .TextChannel =None ):
        """Enable AI chatbot in a channel"""
        if not ctx .author .guild_permissions .manage_channels :
            view = CV2View(f"{CROSS} Permission Denied", "You need `Manage Channels` permission to activate AI chatbot.")
            await ctx .send (view=view)
            return

        target_channel =channel or ctx .channel
        guild_id =ctx .guild .id
        channel_id =target_channel .id


        await self .bot .db .execute (
        """
            INSERT OR REPLACE INTO chatbot_settings (guild_id, enabled, chatbot_channel_id)
            VALUES (?, ?, ?)
            """,
        (guild_id ,1 ,channel_id )
        )
        await self .bot .db .commit ()


        self .chatbot_enabled [guild_id ]=True
        self .chatbot_channels [guild_id ]=channel_id

        view = CV2View(f"{TICK} AI Chatbot Activated", f"AI chatbot has been enabled in {target_channel.mention}!\nI'll respond to all messages in that channel.")
        await ctx .send (view=view)

    @ai .command (name ="deactivate",description ="Disable the AI chatbot in the channel")
    async def ai_deactivate (self ,ctx :commands .Context ):
        """Disable AI chatbot in current server"""
        if not ctx .author .guild_permissions .manage_channels :
            view = CV2View(f"{CROSS} Permission Denied", "You need `Manage Channels` permission to deactivate AI chatbot.")
            await ctx .send (view=view)
            return

        guild_id =ctx .guild .id


        await self .bot .db .execute (
        """
            INSERT OR REPLACE INTO chatbot_settings (guild_id, enabled, chatbot_channel_id)
            VALUES (?, ?, ?)
            """,
        (guild_id ,0 ,None )
        )
        await self .bot .db .commit ()


        self .chatbot_enabled [guild_id ]=False
        if guild_id in self .chatbot_channels :
            del self .chatbot_channels [guild_id ]

        view = CV2View(f"{DISABLE} AI Chatbot Deactivated", "AI chatbot has been disabled in this server.")
        await ctx .send (view=view)

    @ai .command (name ="summarize",description ="Summarize long text or a replied message")
    @app_commands .describe (text ="Text to summarize (or leave blank when replying to a message)")
    async def ai_summarize (self ,ctx :commands .Context ,*,text :Optional [str ]=None ):
        """Summarize text (or a replied message) using Xypher AI V5 rich output."""
        await ctx .defer ()

        if ctx .message and ctx .message .reference and not text :
            try :
                replied_message =await ctx .channel .fetch_message (ctx .message .reference .message_id )
                if replied_message .content :
                    text =replied_message .content
            except Exception :
                pass

        if not text :
            await ctx .send (
                view =create_info_box ("Text Summarizer", "Please provide text to summarize or reply to a message and run `ai summarize`."),
            )
            return

        prompt =f"Provide a crisp executive summary with key takeaways (bullet points) of the following text:\n\n{text[:6000]}"
        try :
            resp =await self .agent .provider .chat_completion (
                messages =[
                    {"role":"system","content":"You are Xypher AI V5. Summarize concisely with a 1-sentence TL;DR followed by clear key bullet points."},
                    {"role":"user","content":prompt },
                ],
                tools =None ,
                temperature =0.25 ,
                max_tokens =2560 ,
            )
            formatted =format_ai_output (resp .content or "No summary generated.")
            agent_resp =AgentResponse (
                text =formatted ,
                request_id =f"sum_{ctx.message.id}",
                model_used =resp .model ,
                instruction =prompt ,
                requester_id =ctx .author .id ,
            )
            embeds ,_theme ,code_blocks =build_output_embeds (
                formatted ,
                response =agent_resp ,
                title_override ="Executive Summary",
                prompt_preview =text [:120 ],
            )
            view =self ._build_chat_output_view (
                embeds =embeds ,
                full_text =formatted ,
                requester_id =ctx .author .id ,
                code_blocks =code_blocks ,
                original_instruction =prompt ,
            )
            sent =await ctx .send (view =view )
            view .message =sent
        except Exception as e :
            await ctx .send (
                view =create_error_box ("Summary Failed", f"{ZWARNING} {redact_secrets(str(e))[:400]}"),
            )

    @ai .command (name ="ask",description ="Ask Xypher AI V5 any question (with live tools, rich output & interactive actions)")
    @app_commands .describe (question ="Question to ask Xypher AI")
    async def ai_ask (self ,ctx :commands .Context ,*,question :str ):
        """Ask Xypher AI V5 a question with full tool routing and rich output engine."""
        await ctx .defer ()
        try :
            if ctx .guild :
                user_personality =await self ._get_user_personality (ctx .author .id ,ctx .guild .id )
                history =await self ._get_conversation_history (ctx .author .id ,ctx .guild .id ,limit =10 )
                response =await self .agent .handle_instruction (
                    instruction =question ,
                    guild =ctx .guild ,
                    channel =ctx .channel ,
                    author =ctx .author ,
                    user_personality =user_personality ,
                    extra_history =history ,
                )
                await self ._dispatch_agent_response (ctx .channel ,response ,reply_to =ctx .message if ctx .interaction is None else None )
                if ctx .interaction is not None :
                    try :
                        await ctx .send (f"{TICK} Answered below!",ephemeral =True )
                    except Exception :
                        pass
            else :
                resp =await self .agent .provider .chat_completion (
                    messages =[{"role":"user","content":question }],
                    tools =None ,
                    temperature =0.35 ,
                    max_tokens =3584 ,
                )
                formatted =format_ai_output (resp .content or "Done!")
                embeds ,_theme ,code_blocks =build_output_embeds (formatted ,prompt_preview =question )
                view =self ._build_chat_output_view (
                    embeds =embeds ,
                    full_text =formatted ,
                    requester_id =ctx .author .id ,
                    code_blocks =code_blocks ,
                    original_instruction =question ,
                )
                sent =await ctx .send (view =view )
                view .message =sent
        except Exception as e :
            await ctx .send (
                view =create_error_box ("AI Request Failed", f"{ZWARNING} {redact_secrets(str(e))[:400]}"),
            )

    @ai .command (name ="fact",description ="Get a random fact or fact on a specific topic")
    @app_commands .describe (topic ="Topic to get a fact about (optional)")
    async def ai_fact (self ,ctx :commands .Context ,*,topic :str =None ):
        """Get a random fact or fact on a specific topic"""
        await ctx .defer ()
        await self .get_fact (ctx ,topic )

    @ai .command (name ="database-clear",description ="Clear your AI conversation data and personality")
    async def ai_database_clear (self ,ctx :commands .Context ):
        """Clear user's own AI conversation data and personality"""
        await ctx .defer ()

        user_id =ctx .author .id
        guild_id =ctx .guild .id

        try :

            await self .bot .db .execute (
            "DELETE FROM conversation_memory WHERE user_id = ? AND guild_id = ?",
            (user_id ,guild_id )
            )


            await self .bot .db .execute (
            "DELETE FROM chatbot_history WHERE user_id = ? AND guild_id = ?",
            (user_id ,guild_id )
            )


            await self .bot .db .execute (
            "DELETE FROM user_personalities WHERE user_id = ? AND guild_id = ?",
            (user_id ,guild_id )
            )


            if user_id in self .conversation_history :
                del self .conversation_history [user_id ]

            await self .bot .db .commit ()
            await self .agent .initialize ()
            await self .agent .memory .clear_user_memory (guild_id ,user_id )

            view = CV2View(f"{DELETE_ALT1} Your Data Cleared", "Your AI conversation data and personality have been cleared successfully. The AI will start fresh with you!")
            await ctx .send (view=view, ephemeral =True )

        except Exception as e :
            logger .error (f"Error clearing user AI data: {e}")
            view = CV2View(f"{CROSS} Error", f"Failed to clear your data: {e}")
            await ctx .send (view=view, ephemeral =True )

    async def _get_conversation_stats (self ,user_id :int ,guild_id :int )->dict :
        """Get conversation statistics for the user"""
        try :
            async with self .bot .db .execute (
            "SELECT COUNT(*), MIN(timestamp), MAX(timestamp) FROM conversation_memory WHERE user_id = ? AND guild_id = ?",
            (user_id ,guild_id )
            )as cursor :
                row =await cursor .fetchone ()
                if row and row [0 ]>0 :
                    return {
                    "message_count":row [0 ],
                    "first_message":row [1 ],
                    "last_message":row [2 ]
                    }
                return None
        except Exception as e :
            logger .error (f"Error getting conversation stats: {e}")
            return None

    async def _store_conversation_message (self ,user_id :int ,guild_id :int ,role :str ,content :str ):
        """Store a conversation message in the database"""
        try :
            await self .bot .db .execute (
            """
                INSERT INTO conversation_memory (user_id, guild_id, role, content, timestamp)
                VALUES (?, ?, ?, ?, ?)
                """,
            (user_id ,guild_id ,role ,content ,datetime .now (timezone .utc ))
            )
            await self .bot .db .commit ()
        except Exception as e :
            logger .error (f"Error storing conversation message: {e}")

    async def _get_conversation_history (self ,user_id :int ,guild_id :int ,limit :int =20 )->list :
        """Get conversation history from database with smart context retention"""
        try :
            async with self .bot .db .execute (
            """
                SELECT role, content, timestamp FROM conversation_memory
                WHERE user_id = ? AND guild_id = ?
                ORDER BY timestamp DESC LIMIT ?
                """,
            (user_id ,guild_id ,limit *2 )
            )as cursor :
                rows =await cursor .fetchall ()


                history =[]
                important_keywords =[
                'remember','my name is','i am','i like','i hate','i prefer',
                'my favorite','i work','i study','i live','important','note'
                ]

                recent_messages =[]
                important_messages =[]

                for role ,content ,timestamp in reversed (rows ):
                    message ={"role":role ,"content":content }
                    recent_messages .append (message )


                    if any (keyword in content .lower ()for keyword in important_keywords ):
                        important_messages .append (message )



                final_history =recent_messages [-15 :]


                for imp_msg in important_messages [-5 :]:
                    if imp_msg not in final_history :
                        final_history .insert (0 ,imp_msg )

                return final_history [-limit :]

        except Exception as e :
            logger .error (f"Error getting conversation history: {e}")
            return []

    async def _save_chat_history (self ,user_id :int ,guild_id :int ,message :str ,response :str ):
        """Save chat history to database"""
        try :
            await self .bot .db .execute (
            """
                INSERT INTO chatbot_history (user_id, guild_id, message, response, timestamp)
                VALUES (?, ?, ?, ?, ?)
                """,
            (user_id ,guild_id ,message ,response ,datetime .now (timezone .utc ).isoformat ())
            )
            await self .bot .db .commit ()
        except Exception as e :
            logger .error (f"Error saving chat history: {e}")

    async def _cleanup_old_conversations (self ):
        """Smart cleanup of conversation history - keep important context longer"""
        try :

            very_old_cutoff =datetime .now (timezone .utc )-timedelta (hours =24 )


            important_keywords =[
            'remember','my name is','i am','i like','i hate','i prefer',
            'my favorite','i work','i study','i live','important','note'
            ]


            await self .bot .db .execute (
            """
                DELETE FROM conversation_memory
                WHERE timestamp < ? AND NOT (
                    content LIKE '%remember%' OR
                    content LIKE '%my name is%' OR
                    content LIKE '%i am%' OR
                    content LIKE '%i like%' OR
                    content LIKE '%i prefer%' OR
                    content LIKE '%important%'
                )
                """,
            (very_old_cutoff ,)
            )


            await self .bot .db .execute (
            """
                DELETE FROM conversation_memory
                WHERE rowid NOT IN (
                    SELECT rowid FROM conversation_memory
                    ORDER BY timestamp DESC
                    LIMIT 100
                )
                """
            )

            await self .bot .db .commit ()
        except Exception as e :
            logger .error (f"Error cleaning up old conversations: {e}")

    @staticmethod
    def _smart_split_markdown (content :str ,limit :int =1950 )->list :
        """Split long AI output at clean line/paragraph boundaries while preserving open ```code``` fences."""
        text =(content or "").strip ()
        if not text :
            return ["Done!"]
        if len (text )<=limit :
            return [text ]

        chunks =[]
        remaining =text
        open_fence_lang =None

        while remaining :
            prefix =f"```{open_fence_lang}\n"if open_fence_lang is not None else ""
            max_body =limit -len (prefix )-8  # reserve space for closing ```
            if len (remaining )<=max_body :
                part =prefix +remaining
                chunks .append (part )
                break

            # Prefer splitting on paragraph break, then line break, then space
            cut =remaining .rfind ("\n\n",0 ,max_body )
            if cut <max_body //3 :
                cut =remaining .rfind ("\n",0 ,max_body )
            if cut <max_body //3 :
                cut =remaining .rfind (" ",0 ,max_body )
            if cut <=0 :
                cut =max_body

            segment =remaining [:cut ].rstrip ()
            remaining =remaining [cut :].lstrip ("\n")

            # Track whether a code fence is open after this segment
            fence_state =open_fence_lang
            for line in segment .splitlines ():
                stripped =line .strip ()
                if stripped .startswith ("```"):
                    if fence_state is None :
                        fence_state =stripped [3 :].strip ()
                    else :
                        fence_state =None

            part =prefix +segment
            if fence_state is not None :
                part =part +"\n```"
            chunks .append (part )
            open_fence_lang =fence_state

        return chunks or [text [:limit ]]

    async def split_and_send (self ,channel ,content :str ,reply_to =None ,allowed_mentions =None ):
        """Split long messages cleanly (preserving code blocks) and track AI message IDs for follow-up replies."""
        sent_messages =[]
        parts =self ._smart_split_markdown (content ,limit =1950 )
        for i ,part in enumerate (parts ):
            if i ==0 and reply_to :
                m =await send_reply_with_fallback (
                    channel ,
                    reply_to =reply_to ,
                    content =part ,
                    allowed_mentions =allowed_mentions ,
                )
            else :
                m =await channel .send (part ,allowed_mentions =allowed_mentions )
            if m is not None :
                sent_messages .append (m )
        for m in sent_messages :
            if getattr (m ,"id",None ):
                self ._ai_message_ids .append (m .id )
        return sent_messages


    async def get_fact (self ,ctx ,topic :Optional [str ]):
        """Get a random fact or fact on a specific topic"""
        fact =None
        attempts =0
        max_attempts =3

        while attempts <max_attempts and not fact :
            prompt =(
            f"Provide a concise, interesting fact{' on the topic of ' + topic if topic else ''}. "
            "Keep it under 200 characters. Format the response as:\n"
            "Fact: [Your fact here]\n"
            "Example:\n"
            "Fact: A day on Venus is longer than a year on Venus due to its slow rotation."
            )
            try :
                history =[{"role":"user","content":prompt }]
                text =await self ._get_groq_response (prompt ,history )


                if "Fact:"in text :
                    fact =text .split ("Fact:")[1 ].strip ()

                    fact =fact .strip ('."\'')
                    if len (fact )>5 :
                        break

                attempts +=1
            except Exception as e :
                logger .error (f"AI API error (get_fact): {e}")
                attempts +=1


        if not fact :
            fallback_facts =[
            "A day on Venus is longer than a year on Venus due to its slow rotation.",
            "Honey never spoils because it has natural preservatives like low water content and high acidity.",
            "The human body contains about 0.2 milligrams of gold, most of it in the blood.",
            "Octopuses have three hearts and blue blood.",
            "Bananas are berries, but strawberries aren't.",
            "A group of flamingos is called a 'flamboyance'.",
            "Sharks have been around longer than trees.",
            "The shortest war in history lasted only 38-45 minutes.",
            "Wombat poop is cube-shaped.",
            "A single cloud can weigh more than a million pounds.",
            "Butterflies taste with their feet.",
            "The Great Wall of China isn't visible from space with the naked eye.",
            "Cleopatra lived closer in time to the moon landing than to the construction of the Great Pyramid.",
            "There are more possible games of chess than atoms in the observable universe.",
            "A shrimp's heart is in its head."
            ]


            if topic :
                topic_facts ={
                "space":["Mars has the largest volcano in the solar system.","One day on Mercury lasts 1,408 hours."],
                "animals":["Elephants can't jump.","Dolphins have names for each other."],
                "science":["Water can boil and freeze at the same time.","Lightning is five times hotter than the sun."],
                "history":["Oxford University is older than the Aztec Empire.","Cleopatra lived closer to the moon landing than to the pyramid construction."],
                "food":["Chocolate was once used as currency.","Carrots were originally purple."],
                }

                topic_lower =topic .lower ()
                for key ,facts in topic_facts .items ():
                    if key in topic_lower :
                        fallback_facts .extend (facts )
                        break

            fact =random .choice (fallback_facts )

        view = CV2View(f"{STAR} Fun Fact!", fact)
        await ctx .send (view=view)

    async def analyze_image (self ,ctx ,image_url :str ):
        """Analyze an image using the Gemini Vision API and return CV2View"""
        try :
            if not self .gemini_api_key :
                return CV2View(f"{XYPHER_SEARCH} Image Analysis", "Gemini API key not configured.")

            genai .configure (api_key =self .gemini_api_key )
            model =genai .GenerativeModel ('gemini-1.5-pro')

            async with aiohttp .ClientSession ()as session :
                async with session .get (image_url )as resp :
                    image_data =await resp .read ()


            try :
                image =Image .open (io .BytesIO (image_data ))
            except ImportError :
                return CV2View(f"{XYPHER_SEARCH} Image Analysis", "PIL library not available for image processing.")

            prompt ="What is shown in this image? Provide a detailed description."


            response =model .generate_content ([prompt ,image ])

            return CV2View(f"{XYPHER_SEARCH} Image Analysis", response.text, f"{XYPHERLINKS} [View Image]({image_url})", f"Analyzed by **{ctx.author}**")
        except Exception as e :
            logger .error (f"Error analyzing image: {e}")
            return CV2View(f"{XYPHER_SEARCH} Image Analysis", "An error occurred during analysis.")

    async def analyze_text (self ,ctx ,text_content :str ):
        """Analyze text content using AI and send response"""
        try :
            prompt =(
            f"Analyze the following text content. Provide insights about its tone, sentiment, "
            f"main themes, writing style, and any other relevant observations:\n\n{text_content}"
            )

            history =[{"role":"user","content":prompt }]
            analysis =await self ._get_groq_response (prompt ,history )

            analyzed_text = text_content[:512] + "..." if len(text_content) > 512 else text_content
            view = CV2View(f"{XYPHER_SEARCH} Text Analysis", analysis, f"**Analyzed Text:**\n{analyzed_text}")
            await ctx .send (view=view)
        except Exception as e :
            logger .error (f"Error analyzing text: {e}")
            view = CV2View(f"{XYPHER_SEARCH} Text Analysis", "An error occurred during analysis.")
            await ctx .send (view=view)

    async def generate_trivia_question (self ,category :str ,used_questions :list ):
        """Generate a trivia question using AI or fallback to question bank"""
        effective_category =category if category !="mixed"else categories [random .randint (0 ,len (categories )-1 )]
        category_key =effective_category .replace (" ","_").lower ()


        cached_questions =[q for q in self .question_cache .get (category_key ,[])if q ["question"]not in used_questions ]
        if cached_questions :
            question_data =random .choice (cached_questions )
            return question_data

        attempts =0
        max_attempts =5
        question_data =None


        while attempts <max_attempts :
            prompt =(
            f"Generate a unique trivia question, its correct answer, and two incorrect but plausible answers "
            f"in the category of '{effective_category}'.\n"
            "Format the response as:\n"
            "Question: [Your question here]\n"
            "Answer: [The correct answer here]\n"
            "Incorrect 1: [First incorrect answer]\n"
            "Incorrect 2: [Second incorrect answer]\n"
            "Keep the question concise (1 sentence) and all answers as a single word or short phrase.\n"
            "Ensure the question is completely new and has not been asked before in this game.\n"
            "Example:\n"
            "Question: What is the capital of France?\n"
            "Answer: Paris\n"
            "Incorrect 1: Spain\n"
            "Incorrect 2: Italy"
            )
            try :
                history =[{"role":"user","parts":[{"text":prompt }]}]
                text =await self ._get_groq_response (prompt ,[{"role":"user","content":prompt }])


                if "Question:"in text and "Answer:"in text :
                    question_match =text .split ("Question:")[1 ].split ("\n")[0 ].strip ()
                    answer_match =text .split ("Answer:")[1 ].split ("\n")[0 ].strip ()


                    incorrect_answers =[]
                    if "Incorrect 1:"in text :
                        incorrect1 =text .split ("Incorrect 1:")[1 ].split ("\n")[0 ].strip ()
                        incorrect_answers .append (incorrect1 )
                    if "Incorrect 2:"in text :
                        incorrect2 =text .split ("Incorrect 2:")[1 ].strip ().split ("\n")[0 ]
                        incorrect_answers .append (incorrect2 )


                    while len (incorrect_answers )<2 :
                        incorrect_answers .append (f"Option {len(incorrect_answers) + 1}")

                    question =question_match
                    if question not in used_questions and len (question )>5 :
                        question_data ={
                        "question":question ,
                        "answer":answer_match ,
                        "incorrect_answers":incorrect_answers [:2 ]
                        }
                        self .question_cache [category_key ].append (question_data )
                        if len (self .question_cache [category_key ])>100 :
                            self .question_cache [category_key ]=self .question_cache [category_key ][-100 :]
                        break

                attempts +=1
            except Exception as e :
                logger .error (f"AI API error (generate_trivia_question): {e}")
                attempts +=1


        if not question_data :
            available_questions =[q for q in fallback_questions .get (category_key ,[])if q ["question"]not in used_questions ]
            if available_questions :
                question_data =available_questions [random .randint (0 ,len (available_questions )-1 )]
                incorrect_pool =fallback_incorrect_answers .get (category_key ,[])
                incorrect_answers =[]
                used_indices =set ()
                while len (incorrect_answers )<2 and incorrect_pool :
                    idx =random .randint (0 ,len (incorrect_pool )-1 )
                    if idx not in used_indices and incorrect_pool [idx ]!=question_data ["answer"]:
                        incorrect_answers .append (incorrect_pool [idx ])
                        used_indices .add (idx )
                while len (incorrect_answers )<2 :
                    incorrect_answers .append ("Incorrect Option")
                question_data ["incorrect_answers"]=incorrect_answers
                self .question_cache [category_key ].append (question_data )
                if len (self .question_cache [category_key ])>100 :
                    self .question_cache [category_key ]=self .question_cache [category_key ][-100 :]

        if not question_data :
            logger .error ("Failed to generate a unique question after max attempts and fallback")
            return None

        return question_data

    async def evaluate_answer (self ,correct_answer :str ,user_answer :str ):
        """Evaluate if the user's answer is correct using AI"""
        prompt =(
        f"Determine if the user's answer '{user_answer}' is correct compared to the actual answer '{correct_answer}'.\n"
        "Consider synonyms, minor variations, and partial correctness (e.g., 'United States' vs 'USA').\n"
        "Respond with 'true' if the answer is correct or close enough, and 'false' otherwise."
        )
        try :
            history =[{"role":"user","content":prompt }]
            text =await self ._get_groq_response (prompt ,[{"role":"user","content":prompt }])
            return "true"in text .lower ()
        except Exception as e :
            logger .error (f"AI API error (evaluate_answer): {e}")

            return correct_answer .lower ().strip ()==user_answer .lower ().strip ()

    async def start_trivia_game (self ,ctx ,category :Optional [str ]):
        """Start a trivia game"""
        channel_id =ctx .channel .id
        if channel_id in self .active_games :
            view = CV2View(f"{GAMES} Trivia Game", "A trivia game is already active in this channel!")
            await ctx .send (view=view)
            return

        effective_category =category .lower ()if category else "mixed"
        question_data =await self .generate_trivia_question (effective_category ,[])
        if not question_data :
            view = CV2View(f"{GAMES} Trivia Game", "Failed to generate a trivia question. Try again later.")
            await ctx .send (view=view)
            return

        self .active_games [channel_id ]={
        "category":effective_category ,
        "current_question":question_data ["question"],
        "current_answer":question_data ["answer"],
        "incorrect_answers":question_data ["incorrect_answers"],
        "scores":{},
        "round":1 ,
        "max_rounds":5 ,
        "used_questions":[question_data ["question"]],
        "hints_used":0 ,
        "skips_used":0 ,
        "answered":False ,
        }

        view = TriviaAnswerView(
            self,
            channel_id,
            question_data["answer"],
            question_data["incorrect_answers"],
            question=question_data["question"],
            category=category or "Mixed",
            round_number=1,
            total_rounds=self.active_games[channel_id]["max_rounds"],
        )
        sent = await ctx.send(view=view)
        view.message = sent

    async def handle_trivia_answer (self ,interaction :discord .Interaction ,channel_id :int ,selected_answer :str ):
        """Handle trivia answer submission"""
        await interaction .response .defer ()
        game =self .active_games .get (channel_id )
        if not game :
            await interaction .followup .send ("No trivia game is active in this channel!",ephemeral =True )
            return

        if game ["answered"]:
            await interaction .followup .send ("This question has already been answered! Wait for the next round.",ephemeral =True )
            return

        game ["answered"]=True
        if interaction.message:
            try:
                await interaction.message.edit(view=None)
            except discord.HTTPException:
                pass
        user_id =interaction .user .id
        username =interaction .user .display_name
        is_correct =await self .evaluate_answer (game ["current_answer"],selected_answer )
        user_score =game ["scores"].get (user_id ,0 )+(1 if is_correct else -1 )
        game ["scores"][user_id ]=user_score

        await self .trivia_scores .find_one_and_update (
        {"userId":user_id },
        {
        "username":username ,
        "$inc":{"score":1 if is_correct else -1 ,"gamesPlayed":1 },
        "$push":{"history":{"score":1 if is_correct else -1 ,"category":game ["category"]}},
        },
        upsert =True
        )

        response_message =(
        f"{ZTADA} First to answer! Correct! The answer was **{game['current_answer']}**. +1 point!"
        if is_correct
        else f"{CROSS} Incorrect. The answer was **{game['current_answer']}**. Your guess: **{selected_answer}**. -1 point."
        )

        game ["used_questions"]=game ["used_questions"][-50 :]
        recent_questions =game ["used_questions"][-5 :]
        question_data =await self .generate_trivia_question (game ["category"],recent_questions )
        if not question_data :
            del self .active_games [channel_id ]
            view = CV2View(f"{GAMES} Trivia Game", "Failed to generate the next question. Game ended.")
            await interaction .followup .send (view=view)
            return

        game ["current_question"]=question_data ["question"]
        game ["current_answer"]=question_data ["answer"]
        game ["incorrect_answers"]=question_data ["incorrect_answers"]
        game ["used_questions"].append (question_data ["question"])
        game ["round"]+=1
        game ["answered"]=False

        if game ["round"]>game ["max_rounds"]:
            response_message +="\n\n**Game Over!**\nScores:\n"
            for uid ,score in game ["scores"].items ():
                user =await interaction .guild .fetch_member (uid )
                response_message +=f"- {user.display_name if user else 'Unknown'}: {score}\n"
            del self .active_games [channel_id ]
            view = CV2View(f"{GAMES} Trivia Game", response_message)
            await interaction .followup .send (view=view)
        else :
            view = TriviaAnswerView(
                self,
                channel_id,
                game["current_answer"],
                game["incorrect_answers"],
                question=game["current_question"],
                category=game["category"],
                round_number=game["round"],
                total_rounds=game["max_rounds"],
                result_text=response_message,
            )
            sent = await interaction.followup.send(view=view)
            view.message = sent

    async def show_stats (self ,ctx ):
        """Show user's trivia statistics"""
        user_id =ctx .author .id
        stats =await self .trivia_scores .find_one ({"userId":user_id })
        if not stats :
            view = CV2View(f"{INDEX} Trivia Statistics", "You haven't played any trivia games yet! Start one with `/ai trivia`.")
            await ctx .send (view=view)
            return

        total_games =stats ["gamesPlayed"]
        total_correct =sum (1 for h in stats ["history"]if h ["score"]>0 )
        win_rate =(total_correct /total_games *100 )if total_games >0 else 0

        view = CV2View(f"{INDEX} Your Trivia Statistics",
            f"**Total Score:** {stats['score']}\n"
            f"**Games Played:** {total_games}\n"
            f"**Correct Answers:** {total_correct}\n"
            f"**Win Rate:** {win_rate:.2f}%")
        await ctx .send (view=view)

    async def show_leaderboard (self ,ctx ):
        """Show trivia leaderboard"""
        top_scores =await self .trivia_scores .find ()
        if not top_scores :
            view = CV2View(f"{KING} Trivia Leaderboard", "No scores yet! Play a trivia game to get started.")
            await ctx .send (view=view)
            return

        leaderboard =""
        for index ,entry in enumerate (top_scores ,1 ):
            if index ==1 :
                emoji ="🥇"
            elif index ==2 :
                emoji ="🥈"
            elif index ==3 :
                emoji ="🥉"
            else :
                emoji =f"{index}."
            leaderboard +=f"{emoji} {entry['username']}: {entry['score']}\n"

        view = CV2View(f"{KING} Trivia Leaderboard", leaderboard)
        await ctx .send (view=view)

    async def enable_roleplay (self ,ctx ):
        """Enable roleplay mode in the current channel"""
        channel_id =ctx .channel .id
        user_id =ctx .author .id

        if channel_id in self .roleplay_channels :
            view = CV2View(f"{ZBOT} Roleplay Mode", "Roleplay mode is already enabled in this channel! Use `/ai roleplay-disable` to turn it off.")
            await ctx .send (view=view)
            return

        self .roleplay_channels [channel_id ]={
        "user_id":user_id ,
        "character_gender":None ,
        "character_type":None ,
        "awaiting_character":True ,
        }
        view = CV2View(f"{ZBOT} Roleplay Mode", "Roleplay mode activated! To start, tell me what kind of character you want me to be.\nFor example: `female teacher` or `male astronaut`.")
        await ctx .send (view=view)

    async def disable_roleplay (self ,ctx ):
        """Disable roleplay mode in the current channel"""
        channel_id =ctx .channel .id
        if channel_id not in self .roleplay_channels :
            view = CV2View(f"{ZBOT} Roleplay Mode", "Roleplay mode is not enabled in this channel! Use `/ai roleplay-enable` to turn it on.")
            await ctx .send (view=view)
            return

        del self .roleplay_channels [channel_id ]
        view = CV2View(f"{ZBOT} Roleplay Mode", "Roleplay mode disabled in this channel.")
        await ctx .send (view=view)

    @ai .command (name ="roleplay-enable",description ="Enable roleplay mode in the current channel")
    async def ai_roleplay_enable (self ,ctx :commands .Context ):
        """Enable roleplay mode"""
        await self .enable_roleplay (ctx )

    @ai .command (name ="roleplay-disable",description ="Disable roleplay mode in the current channel")
    async def ai_roleplay_disable (self ,ctx :commands .Context ):
        """Disable roleplay mode"""
        await self .disable_roleplay (ctx )

    # ── Xypher AI Agent V2 Dispatch & Commands ─────────────────────

    def _build_report_view (self ,response :AgentResponse ,requester_id :int ,title_override :Optional [str ]=None ,approved_by =None ):
        """Build the native Components V2 report and its interactive audit controls."""

        async def _handle_undo (interaction :discord .Interaction ,op_ids :list ):
            ok_count =0
            fail_count =0
            details =[]
            for op_id in op_ids :
                ok ,msg =await self .agent .history .rollback_operation (
                    operation_id =op_id ,
                    guild =interaction .guild ,
                    actor =interaction .user ,
                )
                if ok :
                    ok_count +=1
                    details .append (f"{TICK} `{op_id}` — {msg}")
                else :
                    fail_count +=1
                    details .append (f"{CROSS} `{op_id}` — {msg}")
            return ok_count ,fail_count ,details

        async def _handle_rerun (interaction :discord .Interaction ,instruction :str ):
            user_personality =await self ._get_user_personality (interaction .user .id ,interaction .guild .id )
            history =await self ._get_conversation_history (interaction .user .id ,interaction .guild .id ,limit =8 )
            fresh =await self .agent .handle_instruction (
                instruction =instruction ,
                guild =interaction .guild ,
                channel =interaction .channel ,
                author =interaction .user ,
                user_personality =user_personality ,
                extra_history =history ,
            )
            await self ._dispatch_agent_response (interaction .channel ,fresh )

        return AgentReportLayoutView (
            response =response ,
            requester_id =requester_id ,
            on_undo =_handle_undo ,
            on_rerun =_handle_rerun ,
            title_override =title_override ,
            approved_by =approved_by ,
        )

    def _build_chat_output_view (
        self ,
        *,
        embeds :list ,
        full_text :str ,
        requester_id :int ,
        attachments :list =None ,
        code_blocks :list =None ,
        original_instruction :str =None ,
    )->AIChatOutputLayoutView :
        """Construct an interactive Xypher AI V5 output bar with TL;DR, Deep Dive, Export Code, Save .md, Plain Text & Regenerate."""

        async def _handle_transform (interaction :discord .Interaction ,kind :str ):
            await interaction .response .defer (ephemeral =True )
            if kind =="tldr":
                sys_msg ="You are Xypher AI V5. Condense the provided answer into 3–5 ultra-crisp bullet points (<= 600 chars)."
                user_msg =f"Give a super crisp TL;DR of this response:\n\n{full_text[:6000]}"
                title ="Quick TL;DR"
            else :
                sys_msg ="You are Xypher AI V5. Provide a deeper technical dive with concrete examples, edge cases, and next steps."
                user_msg =f"Expand on this answer with deeper insight, examples, and edge cases:\n\n{full_text[:6000]}"
                title ="Deep Dive"
            try :
                res =await self .agent .provider .chat_completion (
                    messages =[{"role":"system","content":sys_msg },{"role":"user","content":user_msg }],
                    tools =None ,
                    temperature =0.3 ,
                    max_tokens =3072 ,
                )
                body =format_ai_output (res .content or "No output generated.")
                t_code =extract_code_blocks (body )
                t_view =AIChatOutputLayoutView (
                    title =title ,
                    full_text =body ,
                    requester_id =interaction .user .id ,
                    code_blocks =t_code ,
                )
                await interaction .followup .send (view =t_view ,ephemeral =True )
            except Exception as exc :
                await interaction .followup .send (f"{CROSS} Could not transform response: `{redact_secrets(str(exc))[:200]}`",ephemeral =True )

        async def _handle_regenerate (interaction :discord .Interaction ):
            if not original_instruction or not interaction .guild :
                await interaction .response .send_message (f"{INFO} Regenerate requires a server prompt.",ephemeral =True )
                return
            await interaction .response .defer ()
            user_personality =await self ._get_user_personality (interaction .user .id ,interaction .guild .id )
            history =await self ._get_conversation_history (interaction .user .id ,interaction .guild .id ,limit =8 )
            new_resp =await self .agent .handle_instruction (
                instruction =original_instruction ,
                guild =interaction .guild ,
                channel =interaction .channel ,
                author =interaction .user ,
                user_personality =user_personality ,
                extra_history =history ,
            )
            await self ._dispatch_agent_response (interaction .channel ,new_resp )

        first_embed =embeds [0 ] if embeds else None
        title =getattr (first_embed ,"title",None ) or "Xypher AI"
        title =re .sub (r"\s+\(\d+/\d+\)$","",title )
        footer_text =getattr (getattr (first_embed ,"footer",None ),"text","") or ""
        footer_parts =[part .strip ()for part in footer_text .split ("•")if part .strip ()]
        metadata_parts =[
            part for part in footer_parts
            if not re .fullmatch (r"Page\s+\d+(?:/\d+)?",part ,flags =re .IGNORECASE )
            and not part .startswith ("Xypher AI V5")
        ]
        metadata =" · " .join (metadata_parts )[:240]
        colour =getattr (getattr (first_embed ,"colour",None ),"value",0x5865F2)
        return AIChatOutputLayoutView (
            title =title ,
            full_text =full_text ,
            requester_id =requester_id ,
            attachments =attachments ,
            code_blocks =code_blocks ,
            accent_color =colour or 0x5865F2 ,
            metadata =metadata ,
            footer ="Xypher AI V5" ,
            on_transform =_handle_transform ,
            on_regenerate =_handle_regenerate if original_instruction else None ,
        )

    async def _dispatch_agent_response (self ,channel ,response ,reply_to =None ):
        """Send natural reply, rich interactive execution report, or Smart Confirmation buttons."""
        mentions =discord .AllowedMentions (everyone =False ,roles =False ,users =True )
        guild =getattr (channel ,"guild",None )
        requester_id =response .requester_id or (reply_to .author .id if reply_to and getattr (reply_to ,"author",None )else 0 )

        # If destructive/sensitive actions require explicit confirmation, present ApprovalView
        if response .pending_approval is not None :
            approval =response .pending_approval

            async def _handle_approve (interaction :discord .Interaction ,approval_id :str ):
                import time as _t
                _t0 =_t .monotonic ()
                ok ,report ,all_results =await self .agent .execute_approved_plan (
                    approval_id =approval_id ,
                    guild =interaction .guild ,
                    channel =interaction .channel ,
                    approver =interaction .user ,
                )
                elapsed_ms =int ((_t .monotonic ()-_t0 )*1000 )
                ok_results =[r for r in all_results if r .success ]
                fail_results =[r for r in all_results if not r .success ]
                approved_response =AgentResponse (
                    text =report ,
                    request_id =approval_id ,
                    results =ok_results ,
                    failed_steps =fail_results ,
                    model_used =response .model_used ,
                    iterations =1 ,
                    elapsed_ms =elapsed_ms ,
                    instruction =approval .plan .instruction ,
                    policy_used =response .policy_used ,
                    requester_id =interaction .user .id ,
                )
                report_view =self ._build_report_view (
                    approved_response,
                    requester_id=interaction.user.id,
                    title_override=(f"{ZSAFE} Approved Plan Report" if ok else f"{ZWARNING} Approved Plan Issues"),
                    approved_by=interaction.user,
                )
                sent_report =None
                try :
                    report_files =attachments_to_discord_files (approved_response.attachments )
                    sent_report =await interaction .followup .send (
                        view =report_view,
                        files =report_files [:10 ] if report_files else None,
                        allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False),
                    )
                except (discord .NotFound ,discord .HTTPException )as send_exc :
                    # Originating channel may have been deleted by the approved plan (HTTP 400 / 10003 Unknown Channel)
                    fallback_ch =None
                    if interaction .guild is not None :
                        me =interaction .guild .me
                        sys_ch =getattr (interaction .guild ,"system_channel",None )
                        if sys_ch is not None and (me is None or sys_ch .permissions_for (me ).send_messages ):
                            fallback_ch =sys_ch
                        else :
                            for tc in getattr (interaction .guild ,"text_channels",[])or []:
                                if me is None or tc .permissions_for (me ).send_messages :
                                    fallback_ch =tc
                                    break
                    if fallback_ch is not None :
                        try :
                            report_files =attachments_to_discord_files (approved_response.attachments )
                            sent_report =await fallback_ch .send (
                                view =report_view,
                                files =report_files [:10 ] if report_files else None,
                                allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False),
                            )
                        except Exception :
                            sent_report =None
                    if sent_report is None :
                        try :
                            report_files =attachments_to_discord_files (approved_response.attachments )
                            sent_report =await interaction .user .send (
                                view=report_view,
                                files=report_files[:10] if report_files else None,
                            )
                        except Exception :
                            logger .warning ("Approved plan report could not be delivered (channel removed & DM closed): %s",send_exc )
                if sent_report is not None :
                    report_view .message =sent_report
                    if getattr (sent_report ,"id",None ):
                        self ._ai_message_ids .append (sent_report .id )

            async def _handle_cancel (interaction :discord .Interaction ,approval_id :str ):
                ok ,msg =await self .agent .approvals .cancel_approval (
                    approval_id =approval_id ,
                    guild =interaction .guild ,
                    actor =interaction .user ,
                )
                if not ok :
                    await interaction.followup.send(view=create_error_box("Could not cancel plan", msg), ephemeral=True)
                    return
                cancel_view =create_info_box(
                    "Action Plan Cancelled",
                    f"{msg}\n\nCancelled by {interaction.user.mention} · `{approval_id}`",
                    accent_color=0x64748B,
                    timeout=None,
                )
                if interaction.message:
                    await interaction.message.edit(content=None, embeds=[], attachments=[], view=cancel_view)

            ttl =max (30.0 ,float ((approval .expires_at -approval .created_at ).total_seconds ()))
            view =ApprovalLayoutView (
                approval =approval ,
                on_approve =_handle_approve ,
                on_cancel =_handle_cancel ,
                timeout =ttl ,
            )
            sent =await send_reply_with_fallback (
                channel ,
                reply_to =reply_to ,
                view =view ,
                mention_author =True ,
                allowed_mentions =mentions ,
            )
            view .message =sent
            if getattr (sent ,"id",None ):
                self ._ai_message_ids .append (sent .id )
            return

        # If mutating tools were executed, files generated, or errors occurred, show rich interactive Execution Report
        discord_files =attachments_to_discord_files (response .attachments )if getattr (response ,"attachments",None )else []
        has_agent_report = should_show_execution_report(response)
        if has_agent_report:
            report_view =self ._build_report_view (response, requester_id=requester_id)
            send_kwargs ={"view":report_view ,"allowed_mentions":mentions }
            if discord_files :
                send_kwargs ["files"]=discord_files [:10 ]
            sent =await send_reply_with_fallback (
                channel ,
                reply_to =reply_to ,
                mention_author =True ,
                **send_kwargs ,
            )
            report_view .message =sent
            if getattr (sent ,"id",None ):
                self ._ai_message_ids .append (sent .id )
            return

        # Ordinary conversational response — route through Xypher AI V5 Output Engine!
        formatted_text =format_ai_output (response .text or "Done!")
        output_mode =self ._output_modes .get (guild .id if guild else 0 ,"auto")

        if should_use_rich_embed (formatted_text ,mode =output_mode ,response =response ):
            embeds ,_theme ,code_blocks =build_output_embeds (
                formatted_text ,
                response =response ,
                prompt_preview =response .instruction ,
            )
            chat_view =self ._build_chat_output_view (
                embeds =embeds ,
                full_text =formatted_text ,
                requester_id =requester_id ,
                attachments =getattr (response ,"attachments",None ),
                code_blocks =code_blocks ,
                original_instruction =response .instruction ,
            )
            send_kwargs ={"view":chat_view ,"allowed_mentions":mentions }
            if discord_files :
                send_kwargs ["files"]=discord_files [:10 ]
            sent =await send_reply_with_fallback (
                channel ,
                reply_to =reply_to ,
                mention_author =True ,
                **send_kwargs ,
            )
            chat_view .message =sent
            if getattr (sent ,"id",None ):
                self ._ai_message_ids .append (sent .id )
            return

        # Short casual chat or explicit plain/compact mode — zero-truncation multi-chunk delivery!
        if discord_files :
            parts =split_plain_markdown (formatted_text or "Here are your generated files!",limit =1950 )
            sent =await send_reply_with_fallback (
                channel ,
                reply_to =reply_to ,
                content =parts [0 ],
                mention_author =True ,
                files =discord_files [:10 ],
                allowed_mentions =mentions ,
            )
            if getattr (sent ,"id",None ):
                self ._ai_message_ids .append (sent .id )
            for extra_part in parts [1 :]:
                extra_msg =await channel .send (extra_part ,allowed_mentions =mentions )
                if getattr (extra_msg ,"id",None ):
                    self ._ai_message_ids .append (extra_msg .id )
            return
        await self .split_and_send (channel ,formatted_text or "Done!",reply_to =reply_to ,allowed_mentions =mentions )

    @ai .command (name ="agent",aliases =["do","manage"],description ="Ask Xypher AI V3 Agent to manage your server in natural language")
    @commands .guild_only ()
    @app_commands .describe (instruction ="Natural language server management or assistant instruction")
    async def ai_agent_command (self ,ctx :commands .Context ,*,instruction :str ):
        """Run a natural-language instruction through Xypher AI Agent V2."""
        await ctx .defer ()
        user_personality =await self ._get_user_personality (ctx .author .id ,ctx .guild .id )
        history =await self ._get_conversation_history (ctx .author .id ,ctx .guild .id ,limit =12 )
        response =await self .agent .handle_instruction (
            instruction =instruction ,
            guild =ctx .guild ,
            channel =ctx .channel ,
            author =ctx .author ,
            message =ctx .message ,
            user_personality =user_personality ,
            extra_history =history ,
        )
        await self ._dispatch_agent_response (
            channel =ctx .channel ,
            response =response ,
            reply_to =ctx .message if not getattr (ctx ,"interaction",None )else None ,
        )

    @ai .command (name ="policy",description ="View or change AI Agent execution confirmation policy")
    @commands .guild_only ()
    @app_commands .describe (mode ="Policy mode: smart, always_confirm, or read_only")
    async def ai_policy (self ,ctx :commands .Context ,mode :Optional [str ]=None ):
        """View or configure the AI Agent execution policy for this server."""
        await self .agent .initialize ()
        cfg =await self .agent .db .get_guild_config (ctx .guild .id )
        if mode is None :
            embed =discord .Embed (
                title =f"{ZSAFE} AI Agent Execution Policy",
                description =(
                    f"{ARROWRED} **Current Policy:** `{cfg.execution_policy.value}`\n"
                    f"{ARROWRED} **Agent Enabled:** {ENABLE if cfg.enabled else DISABLE} `{cfg.enabled}`\n"
                    f"{ARROWRED} **Model:** `{cfg.model}`\n\n"
                    f"**{ZSETTINGS} Available Modes:**\n"
                    f"{ARROWRED} `smart` — Auto-execute safe reversible actions; confirm destructive/sensitive actions\n"
                    f"{ARROWRED} `always_confirm` — Require approval for every mutating action\n"
                    f"{ARROWRED} `read_only` — Inspection & chat only; block all mutations"
                ),
                color =0x5865F2 ,
            )
            await ctx .send (view =CV2Embed.from_embed (embed ))
            return

        if not (ctx .author .guild_permissions .manage_guild or ctx .author .guild_permissions .administrator ):
            await ctx .send (f"{CROSS} You need `Manage Server` permission to change the AI Agent execution policy.")
            return

        normalized =mode .strip ().lower ()
        valid =[p .value for p in ExecutionPolicy ]
        if normalized not in valid :
            await ctx .send (f"{CROSS} Invalid policy `{mode}`. Choose one of: `{', '.join(valid)}`.")
            return

        updated =await self .agent .db .upsert_guild_config (ctx .guild .id ,{"execution_policy":normalized })
        await ctx .send (f"{TICK} AI Agent execution policy updated to `{updated.execution_policy.value}`.")

    @ai .command (name ="history",description ="View recent AI Agent server operations")
    @commands .guild_only ()
    async def ai_history (self ,ctx :commands .Context ,limit :int =10 ):
        """Show recent AI Agent operations in this server."""
        await self .agent .initialize ()
        ops =await self .agent .history .list_operations (ctx .guild .id ,limit =max (1 ,min (limit ,20 )))
        if not ops :
            await ctx .send (f"{INFO} No AI Agent operations recorded for this server yet.")
            return

        lines =[]
        for op in ops :
            state =f"{REWIND_ALT1} Rolled back"if op .rolled_back else (TICK if op .status =="success"else CROSS)
            rev ="reversible"if op .reversible else "irreversible"
            lines .append (f"{state} `{op.operation_id}` • **{op.tool_name}** ({rev})\n> {op.result_summary[:120]}")

        embed =discord .Embed (
            title =f"{INDEX} AI Agent Operation History ({len(ops)})",
            description ="\n".join (lines )[:4000 ],
            color =0x5865F2 ,
            timestamp =discord .utils .utcnow (),
        )
        embed .set_footer (text ="Use `ai undo [operation_id]` to rollback a reversible operation.")
        await ctx .send (view =CV2Embed.from_embed (embed ))

    @ai .command (name ="undo",description ="Undo the last reversible AI Agent operation or a specific operation ID")
    @commands .guild_only ()
    @app_commands .describe (operation_id ="Optional operation ID from `ai history`")
    async def ai_undo (self ,ctx :commands .Context ,operation_id :Optional [str ]=None ):
        """Safely rollback the last reversible operation (or a specified operation ID)."""
        await ctx .defer ()
        await self .agent .initialize ()
        ok ,msg ,record =await self .agent .history .rollback_operation (
            guild =ctx .guild ,
            actor =ctx .author ,
            operation_id =operation_id ,
        )
        embed =discord .Embed (
            title =f"{REWIND_ALT1} Operation Rolled Back"if ok else f"{ZWARNING} Rollback Unavailable",
            description =msg ,
            color =0x10B981 if ok else 0xEF4444 ,
            timestamp =discord .utils .utcnow (),
        )
        if record :
            embed .set_footer (text =f"Operation: {record.operation_id} ({record.tool_name})")
        await ctx .send (view =CV2Embed.from_embed (embed ))

    @ai .command (name ="memory",description ="View, search, set, or clear your scoped Xypher AI V3 memory")
    @commands .guild_only ()
    @app_commands .describe (action ="show | clear | projects | server | search | set | server-set",args ="Optional query or `key value`")
    async def ai_memory (self ,ctx :commands .Context ,action :str ="show",*,args :Optional [str ]=None ):
        """Inspect, search, update, or clear guild/user/project AI V3 memory."""
        await self .agent .initialize ()
        act =action .strip ().lower ()
        if act =="clear":
            counts =await self .agent .memory .clear_user_memory (ctx .guild .id ,ctx .author .id )
            await ctx .send (
                f"{DELETE_ALT1} Cleared your AI V3 memory for this server "
                f"({counts['messages_deleted']} messages, {counts['entities_deleted']} entities, "
                f"{counts['preferences_deleted']} preferences, {counts['projects_deleted']} projects)."
            )
            return

        if act =="projects":
            projects =await self .agent .memory .list_projects (ctx .guild .id ,ctx .author .id ,limit =10 )
            if not projects :
                await ctx .send (f"{INFO} No saved projects in your V3 Project Memory yet.")
                return
            lines =[
                f"{CODEBASE} **`{p['project_name']}`** ({p['language']}, {len(p['files'])} files)\n> {p['summary'][:140]}"
                for p in projects
            ]
            embed =discord .Embed (
                title =f"{CODEBASE} Your Project Memory ({len(projects)})",
                description ="\n\n".join (lines )[:3900 ],
                color =0x5865F2 ,
            )
            await ctx .send (view =CV2Embed.from_embed (embed ))
            return

        if act =="server":
            srv_mem =await self .agent .memory .get_server_memory (ctx .guild .id )
            if not srv_mem :
                await ctx .send (f"{INFO} No server-level AI memory entries saved yet. Admins can use `ai memory server-set <key> <value>`.")
                return
            lines =[f"{ARROWRED} **{k}**: {v}"for k ,v in list (srv_mem .items ())[:20 ]]
            embed =discord .Embed (
                title =f"{ZSETTINGS} Server AI Memory ({len(srv_mem)})",
                description ="\n".join (lines )[:3900 ],
                color =0x5865F2 ,
            )
            await ctx .send (view =CV2Embed.from_embed (embed ))
            return

        if act =="search":
            if not args or not args .strip ():
                await ctx .send (f"{INFO} Provide keywords to search, e.g. `ai memory search flask`.")
                return
            matches =await self .agent .memory .search_relevant_conversations (ctx .guild .id ,ctx .author .id ,args .strip (),limit =6 )
            if not matches :
                await ctx .send (f"{INFO} No relevant earlier messages found for `{args.strip()}`.")
                return
            lines =[f"{ARROWRED} **{m['role']}**: {m['content']}"for m in matches ]
            embed =discord .Embed (
                title =f"{XYPHER_SEARCH} Memory Search: `{args.strip()[:60]}`",
                description ="\n\n".join (lines )[:3900 ],
                color =0x5865F2 ,
            )
            await ctx .send (view =CV2Embed.from_embed (embed ))
            return

        if act in ("set","server-set"):
            if not args or " "not in args .strip ():
                await ctx .send (f"{INFO} Usage: `ai memory {act} <key> <value>`")
                return
            key ,val =args .strip ().split (" ",1 )
            try :
                if act =="server-set":
                    if not (ctx .author .guild_permissions .manage_guild or ctx .author .guild_permissions .administrator ):
                        await ctx .send (f"{CROSS} You need `Manage Server` permission to edit server memory.")
                        return
                    await self .agent .memory .set_server_memory (ctx .guild .id ,key ,val ,updated_by =ctx .author .id )
                    await ctx .send (f"{TICK} Saved server memory `{key}`.")
                else :
                    await self .agent .memory .set_preference (ctx .guild .id ,ctx .author .id ,key ,val )
                    await ctx .send (f"{TICK} Saved your preference `{key}`.")
            except ValueError as exc :
                await ctx .send (f"{CROSS} {exc}")
            return

        summary =await self .agent .memory .build_context_summary (ctx .guild .id ,ctx .author .id )
        embed =discord .Embed (
            title =f"{SYSTEM} Your Scoped Xypher AI V3 Memory",
            description =summary [:3900 ]if summary else "No tracked server entities, preferences, or projects stored yet.",
            color =0x5865F2 ,
        )
        embed .set_footer (text ="Subcommands: show | projects | server | search <q> | set <k> <v> | clear")
        await ctx .send (view =CV2Embed.from_embed (embed ))

    @ai .command (name ="status",description ="View Xypher AI V3 status, sandbox health, tasks, and configuration")
    @commands .guild_only ()
    async def ai_status (self ,ctx :commands .Context ):
        """Display Xypher AI V3 runtime status, Docker sandbox health, tasks, and guild settings."""
        await self .agent .initialize ()
        cfg =await self .agent .db .get_guild_config (ctx .guild .id )
        ops =await self .agent .history .list_operations (ctx .guild .id ,limit =5 )
        sbx_ok ,sbx_info =await self .v3 .sandbox .check_docker_available ()
        active_tasks =self .v3 .task_manager .active_tasks (guild_id =ctx .guild .id )

        embed =discord .Embed (
            title =f"{THUNDER} {BOT_FULL_VERSION} • AI V5 Status",
            color =0x5865F2 ,
            timestamp =discord .utils .utcnow (),
        )
        embed .add_field (name =f"{ZSETTINGS} Enabled",value =f"{ENABLE if cfg.enabled else DISABLE} `{cfg.enabled}`",inline =True )
        embed .add_field (name =f"{ZSAFE} Policy",value =f"`{cfg.execution_policy.value}`",inline =True )
        embed .add_field (name =f"{ZAI} Primary Provider / Model",value =f"`{self.v3.config.provider}` / `{cfg.model}`",inline =True )

        # Multi-Provider Failover Chain status
        prov_status =self .agent .provider .get_provider_status ()if hasattr (self .agent .provider ,"get_provider_status")else []
        if prov_status :
            chain_lines =[]
            for idx ,ps in enumerate (prov_status ):
                badge ="PRIMARY"if ps .get ("primary")else f"BACKUP #{idx}"
                cd =ps .get ("cooldown_remaining",0 )
                state =f"{ZWARNING} cooldown {int(cd)}s"if cd >0 else f"{TICK} ready"
                chain_lines .append (f"{ARROWRED} **`{ps['name']}`** (`{badge}`) • `{ps['model']}` • {state}")
            failovers =getattr (self .agent .provider ,"failover_count",0 )
            if failovers :
                chain_lines .append (f"{ZARROW} Auto-failovers handled: `{failovers}`")
            embed .add_field (
                name =f"{ZROCKET} Active AI Providers ({len(prov_status)} configured in .env)",
                value ="\n".join (chain_lines )[:1024 ],
                inline =False ,
            )

        embed .add_field (name =f"{ZWRENCH} Registered Tools",value =f"`{len(self.agent.registry.list_names())}` (V2–V5 + Media)",inline =True )
        embed .add_field (name =f"{XYPHERLINKS} Live Data & Search",value =f"{ENABLE if cfg.internet_access else DISABLE} `V5 Multi-Engine`",inline =True )
        embed .add_field (name =f"{ZROCKET} Docker Sandbox",value =f"{TICK if sbx_ok else ZWARNING} `{sbx_info[:42]}`",inline =True )
        embed .add_field (
            name =f"{TIME} Runtime & Concurrency",
            value =(
                f"Active tasks: `{len(active_tasks)}` • Max global: `{self.v3.config.max_concurrent_tasks}` • "
                f"Max/user: `{self.v3.config.max_user_concurrent_tasks}`\n"
                f"Max tools/req: `{cfg.max_tool_calls}` • Max steps/plan: `{cfg.max_plan_steps}` • Timeout: `{cfg.max_execution_seconds}s`"
            ),
            inline =False ,
        )
        embed .add_field (name =f"{INDEX} Recent Server Ops",value =f"`{len(ops)}`",inline =True )
        embed .set_footer (text =f"{BOT_FULL_VERSION} • Multi-Provider Failover • Media Studio • Output V5 • Server Agent")
        await ctx .send (view =CV2Embed.from_embed (embed ))

    # ── Xypher AI V3 Autonomous Coding, ZIP, Debug, Research, GitHub, Sandbox & Cancel ─

    @staticmethod
    def _build_sandbox_embed (sres )->discord .Embed :
        if sres .sandbox_unavailable :
            color =0xF59E0B
            title =f"{ZWARNING} Docker Sandbox Unavailable"
        elif sres .timed_out :
            color =0xEF4444
            title =f"{TIME} Sandbox Execution Timed Out"
        elif sres .success :
            color =0x10B981
            title =f"{TICK} Sandbox Execution Succeeded"
        else :
            color =0xEF4444
            title =f"{CROSS} Sandbox Execution Failed"

        lines =[
            f"> {ZSAFE} **Runtime:** `{sres.language}` • **Entry:** `{sres.entrypoint}` • **Time:** `{sres.elapsed_ms}ms` • **Exit:** `{sres.exit_code}`"
        ]
        if sres .error :
            lines .append (f"\n{ZWARNING} **Notice:** {sres.error}")
        if sres .stdout :
            lines .append (f"\n**STDOUT:**\n```\n{sres.stdout[:1600]}\n```")
        if sres .stderr :
            lines .append (f"\n**STDERR:**\n```\n{sres.stderr[:1200]}\n```")

        embed =discord .Embed (
            title =title ,
            description ="\n".join (lines )[:3950 ],
            color =color ,
            timestamp =discord .utils .utcnow (),
        )
        embed .set_footer (text ="Isolated non-root Docker container • --network=none • --cap-drop=ALL • auto-destroyed")
        return embed

    @staticmethod
    def _build_sandbox_view (sres ):
        """Render isolated code execution results as a native Components V2 card."""
        if sres .sandbox_unavailable :
            title =f"{ZWARNING} Docker Sandbox Unavailable"
            accent =0xFEE75C
            status ="Sandbox runtime is not available on this host."
        elif sres .timed_out :
            title =f"{TIME} Sandbox Execution Timed Out"
            accent =0xED4245
            status ="Execution exceeded the configured time limit."
        elif sres .success :
            title =f"{TICK} Sandbox Execution Succeeded"
            accent =0x57F287
            status ="The program completed successfully."
        else :
            title =f"{CROSS} Sandbox Execution Failed"
            accent =0xED4245
            status ="The program exited with an error."

        sections =[
            f"{ZSAFE} **Runtime:** `{sres.language}` · **Entry:** `{sres.entrypoint}` · **Time:** `{sres.elapsed_ms}ms` · **Exit:** `{sres.exit_code}`"
        ]
        if sres .error :
            sections .append (f"{ZWARNING} **Notice:** {redact_secrets(str(sres.error))[:1200]}")
        if sres .stdout :
            sections .append (f"**STDOUT**\n```text\n{str(sres.stdout)[:1500]}\n```")
        if sres .stderr :
            sections .append (f"**STDERR**\n```text\n{str(sres.stderr)[:1000]}\n```")
        sections .append ("-# Isolated non-root container · network disabled · capabilities dropped · auto-destroyed")
        builder =create_success_box if sres .success else (create_warning_box if sres .sandbox_unavailable else create_error_box)
        return builder (title, status, sections=sections, accent_color=accent, timeout=180.0)

    async def _execute_project_build (self ,ctx :commands .Context ,request :str ,package_zip :bool =True ):
        guild_id =ctx .guild .id if ctx .guild else 0
        status_msg =await ctx .send (
            view=create_processing_box(
                f"{LOADING} Xypher AI V3 Project Builder",
                f"Planning and generating the project for:\n`{request[:240]}`",
                step=0,
                total_steps=4,
                details=["Waiting for the project planner to begin…"],
                timeout=None,
            )
        )

        tracker_holder :Dict [str ,DiscordProgressTracker ]={}

        async def _on_progress (stage :str ,detail :str ,step :int ,total :int ):
            tr =tracker_holder .get ("t")
            if tr is not None :
                await tr .update (stage ,detail ,step ,total )

        try :
            async def _coro (rec ):
                tr =DiscordProgressTracker (
                    title ="Xypher AI V3 Project Builder",
                    task_record =rec ,
                    message =status_msg ,
                )
                tracker_holder ["t"]=tr
                await tr .update ("planning","Designing architecture & file structure...",1 ,4 ,force =True )
                result =await self .v3 .project_generator .generate_project (
                    request =request ,
                    model =await self .v3 ._guild_model (guild_id ),
                    package_zip =package_zip ,
                    on_progress =_on_progress ,
                )
                if guild_id :
                    try :
                        await self .agent .memory .save_project_memory (
                            guild_id =guild_id ,
                            user_id =ctx .author .id ,
                            project_name =result .project_name ,
                            language =result .language ,
                            summary =result .summary ,
                            files =[f .path for f in result .files ],
                            metadata ={"run_instructions":result .run_instructions [:250 ]},
                        )
                    except Exception :
                        pass
                return result

            rec ,result =await self .v3 .task_manager .run_managed (
                guild_id =guild_id ,
                user_id =ctx .author .id ,
                kind ="project_create",
                title =request [:80 ],
                coro_factory =_coro ,
                timeout_seconds =180.0 ,
            )
        except TaskConcurrencyLimitError as exc :
            await status_msg .edit (
                content=None,
                embeds=[],
                attachments=[],
                view=create_warning_box("Too Many Active Tasks", str(exc), timeout=None),
            )
            return
        except asyncio .CancelledError :
            await status_msg .edit (
                content=None,
                embeds=[],
                attachments=[],
                view=create_warning_box("Task Cancelled", "Project generation was cancelled.", accent_color=0x64748B, timeout=None),
            )
            return
        except Exception as exc :
            await status_msg .edit (
                content=None,
                embeds=[],
                attachments=[],
                view=create_error_box("Project Generation Failed", redact_secrets(str(exc))[:1200], timeout=None),
            )
            return

        accent =0x57F287 if not result .validation_issues else 0xFEE75C
        project_sections =[
            f"**{ZAI} Summary**\n{result.summary}",
            f"**{CODEBASE} Language:** `{result.language}` · **Files:** `{len(result.files)}` · {TIME} `{rec.elapsed_ms / 1000:.2f}s`",
            f"**{INDEX} Project structure**\n```text\n{result.file_tree}\n```",
        ]
        if result .run_instructions :
            project_sections .append (f"**{ZROCKET} How to run**\n```text\n{result.run_instructions}\n```")
        if result .repaired_files :
            project_sections .append (f"**{ZWRENCH} Auto-repaired**\n"+", ".join (f"`{path}`"for path in result .repaired_files [:20 ]))
        if result .validation_issues :
            project_sections .append (
                f"**{ZWARNING} Validation notices**\n"+
                "\n".join (f"• `{issue.path}` — {issue.message}"for issue in result .validation_issues [:20 ])
            )
        if result .zip_package :
            project_sections .append (
                f"**{ZROCKET} Downloadable ZIP**\n"
                f"`{result.zip_package.archive_name}` · `{result.zip_package.compressed_bytes / 1024:.1f} KB` compressed · "
                f"`{result.zip_package.total_uncompressed_bytes / 1024:.1f} KB` source · `{result.zip_package.file_count}` files. "
                "Attached here; use the Download ZIP action below to request it again."
            )
        footer =f"Task: {rec.task_id} · Model: {result.model_used or 'auto'}"
        if result .zip_package :
            footer +=f" · ZIP: {result.zip_package.compressed_bytes / 1024:.1f} KB"
        delivery_view =ProjectDeliveryLayoutView (
            requester_id =ctx .author .id ,
            attachments =result .attachments ,
            generated_files =result .files ,
            title =f"{TICK} Project Ready — {result.project_name}",
            full_text ="\n\n".join (project_sections ),
            accent_color=accent,
            footer=footer,
        )
        files =attachments_to_discord_files (result .attachments )[:10 ]
        try :
            completed_msg =await status_msg .edit (
                content=None,
                embeds=[],
                attachments=files,
                view=delivery_view,
            )
        except discord .HTTPException as edit_error :
            # If the deferred interaction response is no longer editable, deliver
            # the completed Components V2 card in the channel instead.
            try :
                completed_msg =await ctx .channel .send (
                    view=delivery_view,
                    files=attachments_to_discord_files (result .attachments )[:10 ],
                    allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False),
                )
                try :
                    await status_msg .delete ()
                except discord.HTTPException :
                    pass
            except discord.HTTPException :
                logger .warning ("Could not deliver completed project result: %s", edit_error)
                await status_msg .edit (
                    content=None,
                    embeds=[],
                    attachments=[],
                    view=create_error_box(
                        "Project generated but could not be delivered",
                        "The project files are ready, but Discord rejected the result delivery. Please retry the command.",
                        timeout=None,
                    ),
                )
                return
        delivery_view .message =completed_msg

    @ai .command (name ="create",aliases =["project","build"],description ="Plan, generate, validate, and package a complete multi-file project")
    @app_commands .describe (request ="Describe the application, bot, website, or plugin to build")
    async def ai_create (self ,ctx :commands .Context ,*,request :str ):
        """Generate a complete multi-file project with live progress & ZIP packaging."""
        await self ._execute_project_build (ctx ,request =request ,package_zip =True )

    @ai .command (name ="zip",description ="Generate a complete project as a ZIP archive or inspect an uploaded ZIP")
    @app_commands .describe (request ="Project description to generate & ZIP (or leave empty to inspect an uploaded ZIP)")
    async def ai_zip (self ,ctx :commands .Context ,*,request :Optional [str ]=None ):
        """Package a generated project into a ZIP archive, or inspect an uploaded ZIP attachment."""
        uploaded_zip =None
        if ctx .message and ctx .message .attachments :
            for att in ctx .message .attachments :
                if att .filename .lower ().endswith (".zip"):
                    uploaded_zip =att
                    break

        if uploaded_zip is not None :
            await ctx .defer ()
            raw =await uploaded_zip .read ()
            guild_id =ctx .guild .id if ctx .guild else 0
            try :
                _ ,res =await self .v3 .run_document_analysis (
                    guild_id =guild_id ,
                    user_id =ctx .author .id ,
                    filename =uploaded_zip .filename ,
                    raw =raw ,
                    question =request or "Inspect this ZIP project: explain its architecture, files, dependencies, and any bugs.",
                )
            except Exception as exc :
                await ctx .send (f"{CROSS} Failed to inspect ZIP: `{redact_secrets(str(exc))[:240]}`")
                return
            if not res .success :
                await ctx .send (f"{CROSS} ZIP inspection failed: {res.error}")
                return
            full_zip_analysis =format_ai_output (res .analysis or "No analysis returned.")
            embeds ,_theme ,code_blocks =build_output_embeds (
                full_zip_analysis ,
                title_override =f"ZIP Archive Analysis — {uploaded_zip.filename}"[:90 ],
            )
            view =self ._build_chat_output_view (
                embeds =embeds ,
                full_text =full_zip_analysis ,
                requester_id =ctx .author .id ,
                code_blocks =code_blocks ,
            )
            sent =await ctx .send (view =view )
            view .message =sent
            return

        if not request or not request .strip ():
            await ctx .send (f"{INFO} Describe a project to build & ZIP (e.g. `ai zip Flask website with login & admin panel`), or attach a `.zip` file to inspect it!")
            return
        await self ._execute_project_build (ctx ,request =request ,package_zip =True )

    @ai .command (name ="debug",description ="Debug tracebacks, broken code, uploaded source files, or ZIP projects")
    @app_commands .describe (problem ="Traceback, error message, or bug description (optional if uploading a file)")
    async def ai_debug (self ,ctx :commands .Context ,*,problem :Optional [str ]=None ):
        """Diagnose bugs/tracebacks and return fixed source files + unified git patch."""
        await ctx .defer ()
        source_files :Dict [str ,str ]={}
        attachments =list (ctx .message .attachments )if ctx .message else []
        if not attachments and ctx .message and ctx .message .reference and ctx .message .reference .message_id :
            try :
                rep =await ctx .channel .fetch_message (ctx .message .reference .message_id )
                attachments =list (rep .attachments )
                if not problem and rep .content .strip ():
                    problem =rep .content .strip ()
            except Exception :
                pass

        for att in attachments [:3 ]:
            if att .size >self .v3 .config .max_attachment_bytes :
                continue
            try :
                raw =await att .read ()
                ext_res =await asyncio .to_thread (self .v3 .documents .extract_from_bytes ,att .filename ,raw )
                if ext_res .source_files :
                    source_files .update (ext_res .source_files )
            except Exception :
                pass

        if not problem and not source_files :
            await ctx .send (f"{INFO} Paste a traceback/code snippet or attach a source file / `.zip` archive to debug!")
            return

        guild_id =ctx .guild .id if ctx .guild else 0
        try :
            rec ,res =await self .v3 .run_debug_fix (
                guild_id =guild_id ,
                user_id =ctx .author .id ,
                problem =problem or "Find and fix all bugs, syntax errors, and runtime issues in the uploaded files.",
                source_files =source_files or None ,
            )
        except TaskConcurrencyLimitError as exc :
            await ctx .send (f"{ZWARNING} {exc}")
            return
        except Exception as exc :
            await ctx .send (f"{CROSS} Debugging failed: `{redact_secrets(str(exc))[:240]}`")
            return

        full_debug =f"> {ZWARNING} **Root Cause:** {res.root_cause}\n\n{res.explanation or ''}"
        if res .fixed_files :
            full_debug +=f"\n\n**{TICK} Fixed files ({len(res.fixed_files)})**\n"+"\n".join (f"• `{fixed.path}`"for fixed in res .fixed_files [:20 ])
        if res .unified_diff :
            full_debug +=f"\n\n**{CODEBASE} Patch preview**\n```diff\n{res.unified_diff[:950]}\n```"
        full_debug =format_ai_output (full_debug )
        embeds ,_theme ,code_blocks =build_output_embeds (
            full_debug ,
            title_override ="Xypher AI V5 Debug Report",
        )
        files =attachments_to_discord_files (res .attachments )
        view =self ._build_chat_output_view (
            embeds =embeds ,
            full_text =full_debug ,
            requester_id =ctx .author .id ,
            attachments =res .attachments ,
            code_blocks =code_blocks ,
        )
        sent =await ctx .send (files =files [:10 ],view =view )
        view .message =sent

    @ai .command (name ="research",aliases =["web","docs"],description ="Search the internet, documentation, and GitHub with cited sources")
    @app_commands .describe (query ="Topic, error message, API doc query, or public URL to research")
    async def ai_research (self ,ctx :commands .Context ,*,query :str ):
        """Live internet & technical documentation research with real source links."""
        await ctx .defer ()
        guild_id =ctx .guild .id if ctx .guild else 0
        if guild_id :
            await self .agent .initialize ()
            cfg =await self .agent .db .get_guild_config (guild_id )
            if not cfg .internet_access :
                await ctx .send (f"{CROSS} Internet research is currently disabled for this server.")
                return
        try :
            rec ,report =await self .v3 .run_research (guild_id =guild_id ,user_id =ctx .author .id ,query =query ,include_github =True )
        except TaskConcurrencyLimitError as exc :
            await ctx .send (f"{ZWARNING} {exc}")
            return
        except Exception as exc :
            await ctx .send (f"{CROSS} Research error: `{redact_secrets(str(exc))[:240]}`")
            return

        if not report .success :
            await ctx .send (
                view=create_warning_box(
                    "Research Unavailable",
                    report .error or "Could not retrieve live results.",
                    timeout=180.0,
                )
            )
            return

        sources_text ="\n".join (f"`[{i}]` [{source.title[:70]}]({source.url})"for i ,source in enumerate (report .sources [:12 ],start =1 ))
        full_research =format_ai_output (report .summary or "No summary available.")
        if sources_text:
            full_research +=f"\n\n**{XYPHERLINKS} Sources**\n{sources_text}"
        pview =AIChatOutputLayoutView (
            title=f"{XYPHER_SEARCH} Research — {query[:90]}",
            full_text=full_research,
            requester_id=ctx .author .id,
            footer=f"Task: {rec.task_id} · Pages read: {len(report.pages_read)} · Model: {report.model_used or 'auto'}",
        )
        sent =await ctx .send (view=pview )
        pview .message =sent

    @ai .command (name ="github",aliases =["gh","repo"],description ="Analyze a public GitHub repository (read-only: explain, bugs, docs, patch)")
    @app_commands .describe (repo ="owner/repo or https://github.com/owner/repo",mode ="explain | bugs | docs | patch",instruction ="Optional focus or patch request")
    async def ai_github (self ,ctx :commands .Context ,repo :str ,mode :str ="explain",*,instruction :str =""):
        """Read-only GitHub repository analyzer, bug auditor, docs & patch generator."""
        await ctx .defer ()
        guild_id =ctx .guild .id if ctx .guild else 0
        try :
            rec ,res =await self .v3 .run_github_analysis (
                guild_id =guild_id ,
                user_id =ctx .author .id ,
                repo_ref =repo ,
                mode =mode ,
                instruction =instruction ,
            )
        except TaskConcurrencyLimitError as exc :
            await ctx .send (f"{ZWARNING} {exc}")
            return
        except Exception as exc :
            await ctx .send (f"{CROSS} GitHub analysis failed: `{redact_secrets(str(exc))[:240]}`")
            return

        if not res .success :
            await ctx .send (f"{CROSS} {res.error or 'Could not analyze repository.'}")
            return

        meta =res .metadata
        header =""
        if meta :
            header =(
                f"> {XYPHERLINKS} **[{meta.full_name}]({meta.html_url})** • `{meta.language}` • "
                f"`★ {meta.stars:,}` • `Forks: {meta.forks:,}` • `Branch: {meta.default_branch}`\n\n"
            )
        full_gh =header +(res .summary or "")
        if res .files_inspected :
            full_gh +=(
                f"\n\n**{INDEX} Files inspected ({len(res.files_inspected)} / {len(res.tree_paths)} total)**\n"
                +", ".join (f"`{path}`"for path in res .files_inspected [:25 ])
            )
        full_gh =format_ai_output (full_gh )
        embeds ,_theme ,code_blocks =build_output_embeds (
            full_gh ,
            title_override =f"GitHub Analysis ({res.mode}) — {res.repo_full_name}"[:90 ],
        )
        files =attachments_to_discord_files (res .attachments )
        view =self ._build_chat_output_view (
            embeds =embeds ,
            full_text =full_gh ,
            requester_id =ctx .author .id ,
            attachments =res .attachments ,
            code_blocks =code_blocks ,
        )
        sent =await ctx .send (files =files [:10 ],view =view )
        view .message =sent

    @ai .command (name ="run",aliases =["sandbox","exec"],description ="Run Python or Node.js code safely inside an isolated Docker sandbox")
    @app_commands .describe (language ="python or node/javascript",code ="Code to execute inside Docker sandbox")
    async def ai_run (self ,ctx :commands .Context ,language :str ,*,code :str ):
        """Execute code strictly inside an isolated, non-root Docker container."""
        await ctx .defer ()
        cleaned =re .sub (r"^```[a-zA-Z0-9_-]*\s*|\s*```$","",code .strip ())
        guild_id =ctx .guild .id if ctx .guild else 0
        try :
            _ ,sres =await self .v3 .run_sandbox_execution (
                guild_id =guild_id ,
                user_id =ctx .author .id ,
                code =cleaned ,
                language =language ,
            )
        except TaskConcurrencyLimitError as exc :
            await ctx .send (f"{ZWARNING} {exc}")
            return
        except Exception as exc :
            await ctx .send (f"{CROSS} Sandbox failed: `{redact_secrets(str(exc))[:240]}`")
            return
        await ctx .send (view=self ._build_sandbox_view (sres ))

    @ai .command (name ="cancel",description ="Cancel your active running Xypher AI V3 task")
    @app_commands .describe (task_id ="Optional task ID (cancels your latest active task if omitted)")
    async def ai_cancel (self ,ctx :commands .Context ,task_id :Optional [str ]=None ):
        """Cancel a long-running AI V3 task cleanly."""
        guild_id =ctx .guild .id if ctx .guild else None
        is_admin =bool (
            ctx .guild and (ctx .author .guild_permissions .administrator or ctx .author .guild_permissions .manage_guild )
        )
        ok ,msg ,_ =await self .v3 .task_manager .cancel_task (
            user_id =ctx .author .id ,
            task_id =task_id ,
            guild_id =guild_id ,
            is_admin =is_admin ,
        )
        await ctx .send (f"{TICK if ok else INFO} {msg}")

    # ── Xypher AI V4: Live World Data, Statistical Analytics & PNG Charts ─

    @ai .command (name ="weather",aliases =["w","aqi","forecast"],description ="Live weather, temperature, humidity, wind, UV, US AQI & 3-day forecast for any city")
    @app_commands .describe (location ="City or region name (e.g. Kolkata, Tokyo, New York)")
    async def ai_weather (self ,ctx :commands .Context ,*,location :str ):
        """Fetch real-time weather + US Air Quality Index + 3-day forecast (WeatherAPI / OpenWeatherMap / Open-Meteo / wttr.in)."""
        await ctx .defer ()
        report =await self .v4_live .get_live_weather (location ,days =3 )
        if not report .success :
            await ctx .send (f"{CROSS} {report.error or f'Could not fetch weather for `{location}`.'}")
            return

        wind_extra =f" {report.wind_dir}"if report .wind_dir else ""
        extra_bits =[]
        if report .uv_index is not None :
            extra_bits .append (f"**UV:** `{report.uv_index}`")
        if report .visibility_km is not None :
            extra_bits .append (f"**Visibility:** `{report.visibility_km} km`")
        if report .pressure_mb is not None :
            extra_bits .append (f"**Pressure:** `{report.pressure_mb} mb`")
        extra_line =("\n"+" • ".join (extra_bits ))if extra_bits else ""
        sun_line =f"\n**Sunrise:** `{report.sunrise}` • **Sunset:** `{report.sunset}`"if (report .sunrise and report .sunset )else ""

        embed =discord .Embed (
            title =f"{THUNDER} Live Weather — {report.location_name}",
            description =(
                f"> **{report.condition}** • Timezone `{report.timezone_name}`\n"
                f"**Temperature:** `{report.temperature_c}°C` (`{report.temperature_f}°F`) • "
                f"**Feels Like:** `{report.feels_like_c}°C`\n"
                f"**Humidity:** `{report.humidity_pct}%` • **Wind:** `{report.wind_kmh} km/h{wind_extra}` • "
                f"**Precipitation:** `{report.precipitation_mm} mm`"
                f"{extra_line}{sun_line}"
            ),
            color =0x38BDF8 ,
            timestamp =discord .utils .utcnow (),
        )
        if report .icon_url :
            embed .set_thumbnail (url =report .icon_url )
        if report .aqi_us is not None :
            pm_part =f" • PM2.5 `{report.pm25} µg/m³`"if report .pm25 is not None else ""
            embed .add_field (
                name =f"{ZSAFE} Air Quality (US AQI)",
                value =f"**{report.aqi_us}** — `{report.aqi_category}`{pm_part}",
                inline =False ,
            )
        if report .forecast :
            fc_lines =[
                f"`{d['date']}` — {d['condition']} • **{d['min_c']}°C – {d['max_c']}°C** • Rain `{d['rain_chance_pct']}%`"
                for d in report .forecast [:5 ]
            ]
            embed .add_field (name =f"{TIME} Forecast",value ="\n".join (fc_lines )[:1024 ],inline =False )
        embed .set_footer (text =f"Xypher AI V4 • {report.provider} Real-Time Weather & Air Quality")
        await ctx .send (view =CV2Embed.from_embed (embed ))

    @ai .command (name ="time",aliases =["clock","tz"],description ="Get exact live local time, date & UTC offset for any city or timezone")
    @app_commands .describe (location ="City name or IANA timezone (e.g. Kolkata, London, Asia/Tokyo)")
    async def ai_time (self ,ctx :commands .Context ,*,location :str ):
        """Get exact live world time for any city or timezone."""
        await ctx .defer ()
        res =await self .v4_live .get_world_time (location )
        if not res .success :
            await ctx .send (f"{CROSS} {res.error or f'Could not find time for `{location}`.'}")
            return
        embed =discord .Embed (
            title =f"{TIME} World Clock — {res.location}",
            description =(
                f"**Local Time:** `{res.local_time}`\n"
                f"**Timezone:** `{res.timezone_name}` (`{res.utc_offset}`)"
            ),
            color =0x5865F2 ,
            timestamp =discord .utils .utcnow (),
        )
        embed .set_footer (text ="Xypher AI V4 • Live World Time")
        await ctx .send (view =CV2Embed.from_embed (embed ))

    @ai .command (name ="convert",aliases =["fx","currency","unit"],description ="Convert live currencies (USD->INR) or physical units (km->mi, C->F, GB->MB)")
    @app_commands .describe (amount ="Numeric value",from_unit ="Source currency or unit (e.g. USD, km, C)",to_unit ="Target currency or unit (e.g. INR, mi, F)")
    async def ai_convert (self ,ctx :commands .Context ,amount :float ,from_unit :str ,to_unit :str ):
        """Convert live forex currencies or physical units."""
        await ctx .defer ()
        # Try physical unit conversion first if exact match (instant, zero network!)
        ures =convert_units (amount ,from_unit ,to_unit )
        if ures .success :
            embed =discord .Embed (
                title =f"{ZWRENCH} Unit Conversion ({ures.category.title()})",
                description =f"**`{ures.amount:g} {ures.from_unit}` = `{ures.converted:g} {ures.to_unit}`**",
                color =0x10B981 ,
                timestamp =discord .utils .utcnow (),
            )
            embed .set_footer (text ="Xypher AI V4 • Precision Unit Converter")
            await ctx .send (view =CV2Embed.from_embed (embed ))
            return

        fx =await self .v4_live .convert_currency (amount ,from_unit ,to_unit )
        if not fx .success :
            await ctx .send (f"{CROSS} {fx.error or 'Unsupported currency or unit pair.'}")
            return
        embed =discord .Embed (
            title =f"{ZROCKET} Live Currency Conversion",
            description =(
                f"**`{fx.amount:,.2f} {fx.from_currency}` = `{fx.converted_amount:,.2f} {fx.to_currency}`**\n"
                f"Rate: `1 {fx.from_currency} = {fx.rate} {fx.to_currency}` • Date: `{fx.rate_date}`"
            ),
            color =0x10B981 ,
            timestamp =discord .utils .utcnow (),
        )
        embed .set_footer (text =f"Xypher AI V4 • Source: {fx.source}")
        await ctx .send (view =CV2Embed.from_embed (embed ))

    @ai .command (name ="crypto",aliases =["coin","btc"],description ="Fetch live cryptocurrency price, 24h change & market cap")
    @app_commands .describe (coin ="Coin symbol or name (e.g. btc, eth, sol, doge)",vs_currency ="Quote currency (default usd, e.g. inr, eur)")
    async def ai_crypto (self ,ctx :commands .Context ,coin :str ="btc",vs_currency :str ="usd"):
        """Fetch real-time cryptocurrency market prices."""
        await ctx .defer ()
        res =await self .v4_live .get_crypto_price (coin ,vs_currency =vs_currency )
        if not res .success :
            await ctx .send (f"{CROSS} {res.error or f'Could not fetch price for `{coin}`.'}")
            return
        chg_str =f"{res.change_24h_pct:+.2f}%"if res .change_24h_pct is not None else "N/A"
        color =0x10B981 if (res .change_24h_pct or 0 )>=0 else 0xEF4444
        embed =discord .Embed (
            title =f"{ZROCKET} {res.coin_id.title()} Live Price",
            url =res .source_url or None ,
            description =f"**Price:** `{res.price:,.4f} {res.vs_currency.upper()}` • **24h Change:** `{chg_str}`",
            color =color ,
            timestamp =discord .utils .utcnow (),
        )
        if res .market_cap :
            embed .add_field (name ="Market Cap",value =f"`{res.market_cap:,.0f} {res.vs_currency.upper()}`",inline =True )
        embed .set_footer (text ="Xypher AI V4 • CoinGecko Live Market Data")
        await ctx .send (view =CV2Embed.from_embed (embed ))

    @ai .command (name ="news",aliases =["headlines"],description ="Fetch live breaking news headlines for any topic")
    @app_commands .describe (topic ="Topic, country, or keyword (e.g. AI, India, gaming, technology)")
    async def ai_news (self ,ctx :commands .Context ,*,topic :str ="world news"):
        """Fetch real-time headlines via Google News RSS."""
        await ctx .defer ()
        headlines ,err =await self .v4_live .get_live_news (topic ,limit =7 )
        if not headlines :
            await ctx .send (f"{CROSS} {err or f'No live headlines found for `{topic}`.'}")
            return
        lines =[]
        for idx ,h in enumerate (headlines ,start =1 ):
            src_tag =f" *({h.source})*"if h .source else ""
            lines .append (f"`{idx}.` [{h.title[:110]}]({h.url}){src_tag}")
        embed =discord .Embed (
            title =f"{XYPHER_SEARCH} Live News — `{topic[:60]}`",
            description ="\n".join (lines )[:3950 ],
            color =0x5865F2 ,
            timestamp =discord .utils .utcnow (),
        )
        embed .set_footer (text ="Xypher AI V4 • Live News Feed")
        await ctx .send (view =CV2Embed.from_embed (embed ))

    @ai .command (name ="wiki",aliases =["wikipedia"],description ="Look up an authoritative Wikipedia encyclopedia summary")
    @app_commands .describe (topic ="Person, place, science concept, or event")
    async def ai_wiki (self ,ctx :commands .Context ,*,topic :str ):
        """Fetch an instant Wikipedia summary."""
        await ctx .defer ()
        res =await self .v4_live .get_wikipedia_summary (topic )
        if not res .success :
            await ctx .send (f"{CROSS} {res.error or f'No Wikipedia article found for `{topic}`.'}")
            return
        full_wiki =format_ai_output ((f"*{res.description}*\n\n"if res .description else "")+(res .summary or ""))
        embeds ,_theme ,code_blocks =build_output_embeds (
            full_wiki ,
            title_override =f"Wikipedia — {res.title}"[:90 ],
        )
        if res .url :
            embeds [0 ].url =res .url
        if res .thumbnail_url :
            embeds [0 ].set_thumbnail (url =res .thumbnail_url )
        view =self ._build_chat_output_view (
            embeds =embeds ,
            full_text =full_wiki ,
            requester_id =ctx .author .id ,
            code_blocks =code_blocks ,
        )
        sent =await ctx .send (view =view )
        view .message =sent

    @ai .command (name ="data",aliases =["dataset","csv","stats"],description ="Analyze CSV/TSV/JSON data with exact statistics, outliers, correlations & PNG chart")
    @app_commands .describe (query ="Optional question OR inline CSV / `Label: Value` dataset")
    async def ai_data (self ,ctx :commands .Context ,*,query :str =""):
        """Statistical data profiling + dark-mode PNG chart + optional AI executive insights."""
        await ctx .defer ()
        raw_text =""
        source_name ="inline_dataset.csv"
        question =query .strip ()

        msg_attachments =list (getattr (ctx .message ,"attachments",[])or [])
        if msg_attachments :
            att =msg_attachments [0 ]
            if att .size >4 *1024 *1024 :
                await ctx .send (f"{ZWARNING} Dataset attachment exceeds 4 MB limit.")
                return
            data_bytes =await att .read ()
            raw_text =data_bytes .decode ("utf-8",errors ="replace")
            source_name =att .filename or "dataset.csv"
        elif query .strip ():
            cleaned =re .sub (r"^```[a-zA-Z0-9_-]*\s*|\s*```$","",query .strip ())
            raw_text =cleaned
            question =""
        else :
            await ctx .send (
                f"{INFO} Attach a `.csv` / `.tsv` / `.json` file or paste data inline!\n"
                f"Example: `ai data Q1: 120\\nQ2: 185\\nQ3: 240\\nQ4: 310`"
            )
            return

        res =await self .v4_analyzer .analyze_with_ai (
            raw_text =raw_text ,
            source_name =source_name ,
            question =question ,
            generate_chart =True ,
        )
        if not res .success :
            await ctx .send (f"{CROSS} Data analysis failed: `{res.error}`")
            return

        full_data_md =format_ai_output (res .summary_markdown or "")
        if res .ai_insights :
            full_data_md =f"{full_data_md}\n\n### AI Executive Insights\n{format_ai_output(res.ai_insights)}"
        embeds ,_theme ,code_blocks =build_output_embeds (
            full_data_md ,
            title_override =f"Data Analysis — {res.source_name}"[:90 ],
        )
        png_att =next ((a for a in res .attachments if a .filename .endswith (".png")),None )
        if png_att is not None :
            embeds [0 ].set_image (url =f"attachment://{png_att.filename}")
        files =attachments_to_discord_files (res .attachments )
        view =self ._build_chat_output_view (
            embeds =embeds ,
            full_text =full_data_md ,
            requester_id =ctx .author .id ,
            attachments =res .attachments ,
            code_blocks =code_blocks ,
        )
        sent =await ctx .send (files =files [:5 ],view =view )
        view .message =sent

    @ai .command (name ="chart",aliases =["plot","graph"],description ="Generate a dark-mode PNG bar, line, or histogram chart")
    @app_commands .describe (chart_type ="bar | line | histogram",spec ="Title | Label1:Value1, Label2:Value2, ...")
    async def ai_chart (self ,ctx :commands .Context ,chart_type :str ,*,spec :str ):
        """Render a crisp dark-mode PNG chart and attach it to Discord."""
        await ctx .defer ()
        ctype =chart_type .strip ().lower ()
        if ctype not in ("bar","line","histogram","hist"):
            await ctx .send (f"{INFO} Supported chart types: `bar`, `line`, `histogram`.")
            return

        if "|"in spec :
            title ,data_part =spec .split ("|",1 )
            title =title .strip ()or "Xypher AI V4 Chart"
        else :
            title ="Xypher AI V4 Chart"
            data_part =spec

        labels :List [str ]=[]
        values :List [float ]=[]
        for chunk in re .split (r"[,;\n]+",data_part .strip ()):
            token =chunk .strip ()
            if not token :
                continue
            if ":"in token or "="in token :
                sep =":"if ":"in token else "="
                k ,v =token .split (sep ,1 )
                try :
                    values .append (float (v .strip ().replace (",","")))
                    labels .append (k .strip ())
                except ValueError :
                    continue
            else :
                try :
                    values .append (float (token .replace (",","")))
                    labels .append (f"#{len(values)}")
                except ValueError :
                    continue

        if not values :
            await ctx .send (
                f"{CROSS} Could not parse chart data. Example:\n"
                f"`ai chart bar Monthly Revenue | Jan:120, Feb:185, Mar:240, Apr:310`"
            )
            return

        try :
            if ctype =="line":
                png =render_line_chart (title ,labels ,values )
                fname ="line_chart.png"
            elif ctype in ("histogram","hist"):
                png =render_histogram_chart (title ,values )
                fname ="histogram_chart.png"
            else :
                png =render_bar_chart (title ,labels ,values )
                fname ="bar_chart.png"
        except Exception as exc :
            await ctx .send (f"{CROSS} Chart rendering failed: `{exc}`")
            return

        file =discord .File (io .BytesIO (png ),filename =fname )
        embed =discord .Embed (
            title =f"{STAR} Data Visualization · {title}",
            color =0xF59E0B ,
            timestamp =discord .utils .utcnow (),
        )
        embed .set_image (url =f"attachment://{fname}")
        embed .set_footer (text =f"Xypher AI V4 • {ctype.title()} Chart ({len(values)} points)")
        await ctx .send (view=CV2Embed.from_embed(embed),file =file )

    @ai .command (name ="perms",aliases =["permissions","myperms"],description ="Check your (or a member's) and Xypher bot's Discord permissions")
    @app_commands .describe (member ="Optional member to inspect (defaults to you)")
    async def ai_perms (self ,ctx :commands .Context ,member :Optional [discord .Member ]=None ):
        """Clearly inspect a member's and Xypher bot's Discord permissions."""
        if not ctx .guild :
            await ctx .send (f"{INFO} Server permissions are only available inside a Discord server.")
            return
        target =member or ctx .author
        usum =PermissionChecker .summarize_member_permissions (ctx .guild ,target )
        bsum =PermissionChecker .summarize_member_permissions (ctx .guild ,ctx .guild .me )if ctx .guild .me else None

        granted_txt =", ".join (f"`{format_permission_name(p)}`"for p in usum ["granted"])or "*None*"
        missing_txt =", ".join (f"`{format_permission_name(p)}`"for p in usum ["missing"])or "*None — Full Access*"
        badge ="Server Owner"if usum ["is_owner"]else ("Administrator"if usum ["is_admin"]else usum ["top_role"])

        embed =discord .Embed (
            title =f"{ZSAFE} Permission Audit — {target.display_name}",
            description =f"**Highest Role:** `{badge}` (pos `{usum['top_role_position']}`)",
            color =0x10B981 if usum ["is_admin"]else 0x5865F2 ,
            timestamp =discord .utils .utcnow (),
        )
        embed .add_field (name =f"{TICK} Granted ({len(usum['granted'])})",value =granted_txt [:1024 ],inline =False )
        embed .add_field (name =f"{CROSS} Missing ({len(usum['missing'])})",value =missing_txt [:1024 ],inline =False )
        if bsum :
            bot_miss =", ".join (f"`{format_permission_name(p)}`"for p in bsum ["missing"])or "*None — Full Bot Access*"
            embed .add_field (
                name =f"{ZBOT} Xypher Bot Missing Permissions",
                value =bot_miss [:1024 ],
                inline =False ,
            )
        embed .set_footer (text ="Xypher AI V4 • Permission Guard")
        await ctx .send (view =CV2Embed.from_embed (embed ))

    @ai .command (name ="encode",aliases =["hash","b64","keygen"],description ="Base64/Hex/URL encode-decode, SHA-256/512/MD5 hash, UUID, secure password, or JSON prettify")
    @app_commands .describe (mode ="base64_encode | base64_decode | hex_encode | hex_decode | url_encode | url_decode | sha256 | sha512 | md5 | uuid | password | json_pretty",text ="Input text (or password length for password mode)")
    async def ai_encode (self ,ctx :commands .Context ,mode :str ,*,text :str =""):
        """Developer encoding, hashing, UUID & secure password generator."""
        length =20
        if mode .strip ().lower ()in ("password","keygen","pass")and text .strip ().isdigit ():
            length =int (text .strip ())
        ok ,out ,err =text_crypto_utility (mode ,text ,length =length )
        if not ok :
            await ctx .send (f"{CROSS} {err}")
            return
        embed =discord .Embed (
            title =f"{CODEBASE} Utility — `{mode}`",
            description =f"```\n{out[:1900]}\n```",
            color =0x5865F2 ,
            timestamp =discord .utils .utcnow (),
        )
        embed .set_footer (text ="Xypher AI V4 • Developer Utility")
        await ctx .send (view =CV2Embed.from_embed (embed ))

    @ai .command (name ="poll",description ="Create an instant numbered reaction poll: ai poll Question | Option 1, Option 2, ...")
    @app_commands .describe (spec ="Question | Option 1, Option 2, Option 3")
    async def ai_poll (self ,ctx :commands .Context ,*,spec :str ):
        """Create a styled Discord reaction poll."""
        if "|"not in spec :
            await ctx .send (f"{INFO} Usage: `ai poll Best language? | Python, Rust, TypeScript, Go`")
            return
        question ,opts_raw =spec .split ("|",1 )
        question =question .strip ()[:256 ]
        options =[o .strip ()[:120 ]for o in re .split (r"[,;\n]+",opts_raw )if o .strip ()][:10 ]
        if not question or len (options )<2 :
            await ctx .send (f"{CROSS} Provide a question and at least **2** comma-separated options.")
            return
        poll_emojis =("1️⃣","2️⃣","3️⃣","4️⃣","5️⃣","6️⃣","7️⃣","8️⃣","9️⃣","🔟")
        lines =[f"{poll_emojis[i]}  {opt}"for i ,opt in enumerate (options )]
        embed =discord .Embed (
            title =f"📊 {question}",
            description ="\n\n".join (lines ),
            color =0x5865F2 ,
            timestamp =discord .utils .utcnow (),
        )
        embed .set_footer (text =f"Poll by {ctx.author.display_name} • React below to vote • Xypher AI V4")
        msg =await ctx .send (view =CV2Embed.from_embed (embed ))
        for i in range (len (options )):
            try :
                await msg .add_reaction (poll_emojis [i ])
            except Exception :
                break

    # ── Xypher AI V5 Output Studio Commands ───────────────────────────

    @ai .command (name ="output",aliases =["style","format"],description ="Configure how Xypher AI formats responses (auto, embed, compact, plain)")
    @app_commands .describe (mode ="Output style: auto (smart), embed (always rich cards), compact, or plain")
    async def ai_output_mode (self ,ctx :commands .Context ,mode :Optional [str ]=None ):
        """View or switch the server's Xypher AI V5 output formatting mode."""
        guild_id =ctx .guild .id if ctx .guild else 0
        valid =("auto","embed","compact","plain")
        if not mode :
            current =self ._output_modes .get (guild_id ,"auto")
            embed =discord .Embed (
                title =f"{STAR} Xypher AI V5 Output Mode",
                description =(
                    f"Current server mode: **`{current}`**\n\n"
                    f"{ARROWRED} **`auto`** *(recommended)* — Rich interactive cards with buttons & pagination for code, tables, and detailed answers; snappy text for quick chat.\n"
                    f"{ARROWRED} **`embed`** — Always render themed Xypher AI V5 cards with **TL;DR**, **Deep Dive**, **Export Code**, **Save .md** & **Plain Text**.\n"
                    f"{ARROWRED} **`compact`** — Clean, minimalist formatted text with zero extra chrome.\n"
                    f"{ARROWRED} **`plain`** — Classic plain markdown chat messages.\n\n"
                    f"{ZARROW} Switch anytime with `ai output <auto|embed|compact|plain>`."
                ),
                color =0x5865F2 ,
                timestamp =discord .utils .utcnow (),
            )
            embed .set_footer (text ="Xypher AI V5 • Output Studio")
            await ctx .send (view =CV2Embed.from_embed (embed ))
            return

        choice =mode .strip ().lower ()
        if choice not in valid :
            await ctx .send (f"{CROSS} Invalid output mode `{mode}`. Choose one of: `auto`, `embed`, `compact`, `plain`.")
            return
        if ctx .guild and not (ctx .author .guild_permissions .manage_guild or ctx .author .guild_permissions .administrator ):
            await ctx .send (f"{ZWARNING} You need **Manage Server** permission to change this server's AI output mode.")
            return
        self ._output_modes [guild_id ]=choice
        await ctx .send (
            view =create_success_box (
                "AI Output Mode Updated",
                f"Xypher AI V5 output mode is now set to **`{choice}`** for this server.",
            )
        )

    @ai .command (name ="rewrite",description ="Rewrite text in a target style: professional, casual, concise, academic, funny, bullet, docs")
    @app_commands .describe (style ="Target style (professional/casual/concise/academic/funny/bullet/docs)",text ="Text to rewrite (or reply to a message)")
    async def ai_rewrite (self ,ctx :commands .Context ,style :str ,*,text :Optional [str ]=None ):
        """Rewrite any text or replied message in a chosen style using Xypher AI V5."""
        await ctx .defer ()
        if not text and ctx .message and ctx .message .reference :
            try :
                replied =await ctx .channel .fetch_message (ctx .message .reference .message_id )
                text =replied .content
            except Exception :
                pass
        if not text :
            await ctx .send (f"{INFO} Provide text to rewrite or reply to a message: `ai rewrite professional <text>`")
            return

        style_guides ={
            "professional":"polished, clear, executive business tone",
            "casual":"friendly, natural, conversational tone",
            "concise":"ultra-short, punchy, zero filler words",
            "academic":"formal, precise, scholarly writing style",
            "funny":"witty, lighthearted, humorous tone while preserving the meaning",
            "bullet":"crisp structured bullet points with bold key phrases",
            "docs":"clean technical documentation style with clear structure",
        }
        guide =style_guides .get (style .strip ().lower (),f"a `{style}` tone and style")
        prompt =f"Rewrite the following text in {guide}. Output ONLY the improved rewritten version:\n\n{text[:5000]}"
        try :
            resp =await self .agent .provider .chat_completion (
                messages =[
                    {"role":"system","content":"You are Xypher AI V5, an expert editor and copywriter."},
                    {"role":"user","content":prompt },
                ],
                tools =None ,
                temperature =0.4 ,
                max_tokens =3072 ,
            )
            formatted =format_ai_output (resp .content or "Could not rewrite text.")
            agent_resp =AgentResponse (
                text =formatted ,
                request_id =f"rw_{ctx.message.id}",
                model_used =resp .model ,
                instruction =prompt ,
                requester_id =ctx .author .id ,
            )
            embeds ,_theme ,code_blocks =build_output_embeds (
                formatted ,
                response =agent_resp ,
                title_override =f"Rewrite • {style.capitalize()}",
            )
            view =self ._build_chat_output_view (
                embeds =embeds ,
                full_text =formatted ,
                requester_id =ctx .author .id ,
                code_blocks =code_blocks ,
                original_instruction =prompt ,
            )
            sent =await ctx .send (view =view )
            view .message =sent
        except Exception as exc :
            await ctx .send (f"{CROSS} Rewrite failed: `{redact_secrets(str(exc))[:240]}`")

    @ai .command (name ="compare",aliases =["vs"],description ="Side-by-side comparison table, pros/cons & verdict: ai compare Python vs Rust")
    @app_commands .describe (topics ="Two or more items to compare, e.g. 'Python vs Rust' or 'React vs Vue'")
    async def ai_compare (self ,ctx :commands .Context ,*,topics :str ):
        """Generate a clean side-by-side comparison with Discord-native table formatting and verdict."""
        await ctx .defer ()
        prompt =(
            f"Compare: {topics}\n\n"
            "Format your answer cleanly with:\n"
            "1. A concise Markdown comparison table (Criteria | Option A | Option B) covering 5–6 key dimensions\n"
            "2. Key strengths & trade-offs of each\n"
            "3. A clear **Bottom-Line Recommendation** (when to choose each)."
        )
        try :
            resp =await self .agent .provider .chat_completion (
                messages =[
                    {"role":"system","content":"You are Xypher AI V5, an impartial technical & product analyst. Give crisp, factual, balanced comparisons."},
                    {"role":"user","content":prompt },
                ],
                tools =None ,
                temperature =0.3 ,
                max_tokens =3584 ,
            )
            formatted =format_ai_output (resp .content or "No comparison generated.")
            agent_resp =AgentResponse (
                text =formatted ,
                request_id =f"cmp_{ctx.message.id}",
                model_used =resp .model ,
                instruction =prompt ,
                requester_id =ctx .author .id ,
            )
            embeds ,_theme ,code_blocks =build_output_embeds (
                formatted ,
                response =agent_resp ,
                title_override =f"Comparison • {topics[:75]}",
            )
            view =self ._build_chat_output_view (
                embeds =embeds ,
                full_text =formatted ,
                requester_id =ctx .author .id ,
                code_blocks =code_blocks ,
                original_instruction =prompt ,
            )
            sent =await ctx .send (view =view )
            view .message =sent
        except Exception as exc :
            await ctx .send (f"{CROSS} Comparison failed: `{redact_secrets(str(exc))[:240]}`")

    # ── Xypher v3.0B Version & Interactive Changelogs ─────────────────

    @commands .hybrid_command (name ="changelog",aliases =["changelogs","updates","whatsnew","releases"],description ="View Xypher v3.0B latest changelogs, upgrades & release history")
    @app_commands .describe (version ="Optional release version to inspect (e.g. v3.0B, v2.3B, v2.2, v2.1, v2.0)")
    async def changelog_command (self ,ctx :commands .Context ,version :Optional [str ]=None ):
        """Show Xypher's custom-emoji changelogs with an interactive version switcher."""
        view = ChangelogBrowserView(
            current_version=version or BOT_VERSION,
            requester_id=ctx.author.id,
            bot=self.bot,
        )
        sent = await ctx.send(view=view)
        view.message = sent

    @commands .hybrid_command (name ="version",aliases =["ver","botversion"],description ="Check Xypher's current bot version and AI capabilities")
    async def version_command (self ,ctx :commands .Context ):
        """Show Xypher's official version (Xypher v3.0B) and live capabilities."""
        tool_count =len (self .agent .registry .list_tools ())if getattr (self ,"agent",None )else 89
        embed =build_version_embed (bot =self .bot ,tool_count =tool_count )
        await ctx .send (view =CV2Embed.from_embed (embed ))

    @ai .command (name ="changelog",aliases =["updates","whatsnew"],description ="View Xypher v3.0B latest changelogs & release notes")
    @app_commands .describe (version ="Optional release version (e.g. v3.0B, v2.3B, v2.2)")
    async def ai_changelog (self ,ctx :commands .Context ,version :Optional [str ]=None ):
        """Show Xypher's interactive changelogs from the /ai hub."""
        view = ChangelogBrowserView(
            current_version=version or BOT_VERSION,
            requester_id=ctx.author.id,
            bot=self.bot,
        )
        sent = await ctx.send(view=view)
        view.message = sent

    @ai .command (name ="version",aliases =["ver"],description ="Check Xypher's official bot version (Xypher v3.0B)")
    async def ai_version (self ,ctx :commands .Context ):
        """Show Xypher's official version card."""
        tool_count =len (self .agent .registry .list_tools ())if getattr (self ,"agent",None )else 89
        await ctx .send (view=CV2Embed.from_embed(build_version_embed (bot =self .bot ,tool_count =tool_count )))

    # ── Xypher AI Media Generation Studio (PNG Banner, Logo, GIF, Image) ─

    async def _send_media_result (self ,ctx :commands .Context ,result ,title :str ):
        att =result .to_attachment ()
        dfiles =attachments_to_discord_files ([att ])
        summary =(
            f"{TICK} {result.summary}\n\n"
            f"{ZARROW} **Dimensions:** `{result.width}×{result.height}` · **Engine:** `{result.engine}`\n"
            f"**File:** `{att.filename}` · `{att.size_bytes / 1024:.1f} KB`"
        )
        view =AIChatOutputLayoutView (
            title=f"{ZROCKET} {title}",
            full_text=summary,
            requester_id=ctx .author .id,
            attachments=[att],
            accent_color=0xEC4899,
            metadata=f"{result.width}×{result.height} · {result.engine} · {att.size_bytes / 1024:.1f} KB",
            footer=f"{BOT_FULL_VERSION} · Xypher Media Studio",
        )
        sent =await ctx .send (view=view,files=dfiles)
        view .message =sent


    @ai .command (name ="banner",description ="Generate a studio PNG banner: ai banner Title | Subtitle | red | 960x540")
    @app_commands .describe (spec ="Title | optional Subtitle | optional color (red/cyber/gold/#ff0033) | optional WxH (960x540)")
    async def ai_banner (self ,ctx :commands .Context ,*,spec :str ):
        """Generate a custom high-resolution PNG banner right in Discord."""
        await ctx .defer ()
        parts =[p .strip ()for p in spec .split ("|")]
        title =parts [0 ]if parts and parts [0 ]else "Xypher"
        subtitle =parts [1 ]if len (parts )>1 else ""
        color =parts [2 ]if len (parts )>2 and parts [2 ]else "cyber"
        width ,height =960 ,540
        if len (parts )>3 :
            dim_m =re .match (r"^(\d{3,4})\s*[xX×]\s*(\d{3,4})$",parts [3 ])
            if dim_m :
                width ,height =int (dim_m .group (1 )),int (dim_m .group (2 ))
        res =await generate_banner (title =title ,subtitle =subtitle ,color =color ,width =width ,height =height )
        await self ._send_media_result (ctx ,res ,f"Banner Generated — {title[:50]}")

    @ai .command (name ="logo",description ="Generate a 512x512 PNG logo: ai logo Brand | Tagline | hexagon | cyber")
    @app_commands .describe (spec ="Brand | optional Tagline | optional shape (hexagon/shield/circle/diamond/star) | optional color")
    async def ai_logo (self ,ctx :commands .Context ,*,spec :str ):
        """Generate a crisp 512×512 PNG emblem logo."""
        await ctx .defer ()
        parts =[p .strip ()for p in spec .split ("|")]
        brand =parts [0 ]if parts and parts [0 ]else "Xypher"
        tagline =parts [1 ]if len (parts )>1 else ""
        shape =parts [2 ]if len (parts )>2 and parts [2 ]else "hexagon"
        color =parts [3 ]if len (parts )>3 and parts [3 ]else "cyber"
        res =await generate_logo (brand =brand ,tagline =tagline ,shape =shape ,color =color )
        await self ._send_media_result (ctx ,res ,f"Logo Generated — {brand[:50]}")

    @ai .command (name ="gif",description ="Generate an animated GIF: ai gif Text | neon_pulse/wave/typing/matrix/rainbow/sparkle | color")
    @app_commands .describe (spec ="Text | optional style (neon_pulse, wave, typing, matrix, rainbow, sparkle) | optional color")
    async def ai_gif (self ,ctx :commands .Context ,*,spec :str ):
        """Generate a real looping multi-frame animated GIF."""
        await ctx .defer ()
        parts =[p .strip ()for p in spec .split ("|")]
        text =parts [0 ]if parts and parts [0 ]else "XYPHER"
        style =parts [1 ]if len (parts )>1 and parts [1 ]else "neon_pulse"
        color =parts [2 ]if len (parts )>2 and parts [2 ]else "cyber"
        subtitle =parts [3 ]if len (parts )>3 else ""
        res =await generate_gif (text =text ,subtitle =subtitle ,style =style ,color =color )
        await self ._send_media_result (ctx ,res ,f"Animated GIF — {text[:50]}")

    @ai .command (name ="image",aliases =["img","draw","imagine"],description ="Generate a PNG image, poster, card, or AI visual from any prompt")
    @app_commands .describe (prompt ="Describe the image, banner, poster, or artwork to generate")
    async def ai_image (self ,ctx :commands .Context ,*,prompt :str ):
        """Generate an AI or Studio PNG image and attach it directly to Discord."""
        await ctx .defer ()
        dim_m =re .search (r"\b(\d{3,4})\s*[xX×]\s*(\d{3,4})\b",prompt )
        width =int (dim_m .group (1 ))if dim_m else 960
        height =int (dim_m .group (2 ))if dim_m else 540
        res =await generate_image (prompt =prompt ,width =width ,height =height ,prefer_ai =True )
        await self ._send_media_result (ctx ,res ,f"Image Generated")



async def setup (bot):
    await bot.add_cog(AI(bot ))
