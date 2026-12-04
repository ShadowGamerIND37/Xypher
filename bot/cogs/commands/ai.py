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

import os 
import discord 
import aiosqlite 
from discord .ext import commands ,tasks 
from discord.ui import LayoutView, TextDisplay, Separator, Container
from utils.cv2 import CV2, build_container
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
    ZBOT,
    ZMODULE,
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
from ai_agent import XypherAgent, AgentResponse, AgentReportView, ApprovalManager, ApprovalView, ExecutionPolicy
from ai_agent.security import sanitize_untrusted_text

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
            history =eval (history_str )if history_str else []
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
        (user_id ,username ,new_score ,new_games_played ,str (history ))
        )
        await self .bot .db .commit ()
        return {"score":new_score ,"gamesPlayed":new_games_played ,"history":history }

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
            "history":eval (row [4 ])if row [4 ]else [],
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
                "history":eval (row [4 ])if row [4 ]else [],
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

class TriviaAnswerView (discord .ui .View ):
    def __init__ (self ,ai_cog ,channel_id :int ,correct_answer :str ,incorrect_answers :list ):
        super ().__init__ (timeout =30 )
        self .ai_cog =ai_cog 
        self .channel_id =channel_id 
        self .correct_answer =correct_answer 


        all_answers =[correct_answer ]+incorrect_answers 
        random .shuffle (all_answers )


        for i ,answer in enumerate (all_answers [:4 ]):
            button =discord .ui .Button (
            label =answer [:80 ],
            style =discord .ButtonStyle .primary ,
            custom_id =f"answer_{i}"
            )
            button .callback =self .create_answer_callback (answer )
            self .add_item (button )

    def create_answer_callback (self ,answer :str ):
        async def callback (interaction :discord .Interaction ):
            await self .ai_cog .handle_trivia_answer (interaction ,self .channel_id ,answer )
        return callback 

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

        # Initialize Xypher AI Agent V2 and expose on bot for API/cross-cog integration
        self .agent =XypherAgent (bot )
        self .bot .ai_agent =self .agent

        asyncio .create_task (self ._delayed_init ())

    async def cog_load (self ):
        """Initialize cog without blocking operations"""
        try :
            pass 
        except Exception as e :
            logger .error (f"Error loading AI cog: {e}")

    @commands .group (name ="ai",invoke_without_command =True ,description ="AI chatbot and utility commands")
    async def ai (self ,ctx ):
        """AI chatbot and utility commands"""
        if ctx .invoked_subcommand is None :
            await ctx .send_help (ctx .command )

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

    async def _get_guild_prefix (self ,guild_id :int )->str :
        if getConfig is not None :
            try :
                data =await getConfig (guild_id )
                return str (data .get ("prefix",">")or ">")
            except Exception :
                pass 
        return ">"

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

    async def _run_agent_for_message (self ,message :discord .Message ,instruction :str ):
        guild_id =message .guild .id 
        user_id =message .author .id 
        await self ._cleanup_old_conversations ()
        await self ._store_conversation_message (user_id ,guild_id ,"user",instruction )
        history =await self ._get_conversation_history (user_id ,guild_id ,limit =15 )
        user_personality =await self ._get_user_personality (user_id ,guild_id )
        async with message .channel .typing ():
            agent_response =await self .agent .handle_instruction (
                instruction =instruction ,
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
            prefix =await self ._get_guild_prefix (guild_id )
            starts_with_prefix =bool (prefix and raw_content .startswith (prefix ))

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
            "max_tokens":1000 ,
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

    @ai .command (name ="analyze",description ="Analyze an image or text and provide a description")
    @app_commands .describe (image ="Image to analyze (optional)",text ="Text to analyze (optional)")
    async def ai_analyze (self ,ctx :commands .Context ,image :discord .Attachment =None ,*,text :str =None ):
        """Analyze an image or text using AI"""
        await self .ai_analyse (ctx ,image ,text =text )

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

    @ai .command (name ="code",description ="Generate code in any programming language")
    @app_commands .describe (language ="Programming language",description ="Description of what the code should do")
    async def ai_code (self ,ctx :commands .Context ,language :str ,*,description :str ):
        """Generate code using AI"""
        await ctx .defer ()

        prompt =f"Generate clean, working {language} code for: {description}. Only provide the code with minimal comments. Return only the code without explanations."

        try :
            history =[{"role":"user","content":prompt }]
            code =await self ._get_groq_response (prompt ,history )


            formatted_code =f"```{language.lower()}\n{code}\n```"


            if len (formatted_code )<=3900 :
                view = CV2View(f"{CODEBASE} Generated Code", f"**Language:** {language}\n**Task:** {description}\n\n{formatted_code}", f"Generated for **{ctx.author}**")
                await ctx .send (view=view)
            else :

                from utils .paginators import TextPaginator 
                from utils .paginator import Paginator 


                class CodePaginator (TextPaginator ):
                    def __init__ (self ,text ,language ,description ,author ):
                        super ().__init__ (
                        text =text ,
                        prefix =f"```{language.lower()}\n",
                        suffix ="\n",
                        max_size =3500 
                        )
                        self .language =language 
                        self .description =description 
                        self .author =author 

                    async def format_page (self ,menu ,content ):
                        embed =discord .Embed (
                        title =f"{CODEBASE} Generated Code",
                        description =f"**Language:** {self.language}\n**Task:** {self.description}\n\n{content}",
                        color =0xFF0000 ,
                        timestamp =datetime .now (timezone .utc )
                        )
                        maximum =self .get_max_pages ()
                        if maximum >1 :
                            embed .set_footer (
                            text =f"Generated for {self.author} • Page {menu.current_page + 1}/{maximum}"
                            )
                        else :
                            embed .set_footer (text =f"Generated for {self.author}")
                        return embed 

                paginator =Paginator (
                source =CodePaginator (code ,language ,description ,ctx .author ),
                ctx =ctx 
                )

                await paginator .paginate ()

        except Exception as e :
            pass 

    @ai .command (name ="explain",description ="Explain a concept or topic in detail")
    @app_commands .describe (topic ="Topic to explain",level ="Explanation level (beginner/intermediate/advanced)")
    async def ai_explain (self ,ctx :commands .Context ,*,topic :str ,level :str ="intermediate"):
        """Explain topics using AI"""
        await ctx .defer ()

        level_map ={
        "beginner":"in simple terms for beginners",
        "intermediate":"with moderate detail for intermediate learners",
        "advanced":"in technical detail for advanced users"
        }

        level_instruction =level_map .get (level .lower (),"with moderate detail")
        prompt =f"Explain {topic} {level_instruction}. Make it clear and informative."

        try :
            history =[{"role":"user","content":prompt }]
            explanation =await self ._get_groq_response (prompt ,history )

            view = CV2View(f"{INFO} Explanation: {topic}", explanation[:4000], f"**Level:** {level.capitalize()}")
            await ctx .send (view=view)
        except Exception as e :
            pass 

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

    @ai .command (name ="summarize",description ="Summarize a long text")
    @app_commands .describe (text ="Text to summarize")
    async def ai_summarize (self ,ctx :commands .Context ,*,text :str ):
        """Summarize text using AI"""
        await ctx .defer ()


        if ctx .message .reference and not text :
            try :
                replied_message =await ctx .channel .fetch_message (ctx .message .reference .message_id )
                if replied_message .content :
                    text =replied_message .content 
            except :
                pass 

        if not text :
            view = CV2View(f"{MESSAGE} Text Summarizer", "Please provide text to summarize or reply to a message.")
            await ctx .send (view=view)
            return 

        prompt =f"Please provide a clear and concise summary of the following text:\n\n{text}"

        try :
            history =[{"role":"user","content":prompt }]
            summary =await self ._get_groq_response (prompt ,history )

            original_text = text[:512] + "..." if len(text) > 512 else text
            view = CV2View(f"{MESSAGE} Text Summary", summary, f"**Original Text:**\n{original_text}")
            await ctx .send (view=view)
        except Exception as e :
            pass 

    @ai .command (name ="ask",description ="Ask the AI a question")
    @app_commands .describe (question ="Question to ask")
    async def ai_ask (self ,ctx :commands .Context ,*,question :str ):
        """Ask AI a question"""
        await ctx .defer ()

        try :
            history =[{"role":"user","content":question }]
            answer =await self ._get_groq_response (question ,history )

            view = CV2View(f"{ZAI} AI Response", answer, f"**Your Question:**\n{question}")
            await ctx .send (view=view)
        except Exception as e :
            pass 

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

    async def split_and_send (self ,channel ,content :str ,reply_to =None ,allowed_mentions =None ):
        """Split long messages and send them, tracking AI message IDs for follow-up replies."""
        sent_messages =[]
        if len (content )<=2000 :
            if reply_to :
                m =await reply_to .reply (content ,allowed_mentions =allowed_mentions )
            else :
                m =await channel .send (content ,allowed_mentions =allowed_mentions )
            if m is not None :
                sent_messages .append (m )
        else :

            parts =[]
            while len (content )>2000 :
                split_point =content .rfind (' ',0 ,2000 )
                if split_point ==-1 :
                    split_point =2000 
                parts .append (content [:split_point ])
                content =content [split_point :].lstrip ()
            if content :
                parts .append (content )


            for i ,part in enumerate (parts ):
                if i ==0 and reply_to :
                    m =await reply_to .reply (part ,allowed_mentions =allowed_mentions )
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

        view =TriviaAnswerView (self ,channel_id ,question_data ["answer"],question_data ["incorrect_answers"])
        trivia_view = CV2View(f"{GAMES} Trivia Game", f"**Round 1/{self.active_games[channel_id]['max_rounds']}**\nCategory: {category or 'Mixed'}\n{question_data['question']}\n\n*Click a button to answer! First correct answer wins the point.*")
        await ctx .send (view =view )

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
            response_message +=f"\n\n**Round {game['round']}/{game['max_rounds']}**\n{game['current_question']}"
            view =TriviaAnswerView (self ,channel_id ,game ["current_answer"],game ["incorrect_answers"])
            trivia_view = CV2View(f"{GAMES} Trivia Game", response_message + "\n\n*Click a button to answer! First correct answer wins the point.*")
            await interaction .followup .send (view =view )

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

    def _build_report_view (self ,response :AgentResponse ,requester_id :int ):
        """Attach interactive Inspect / Undo / Export JSON / Re-run / Dismiss buttons to execution reports."""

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

        return AgentReportView (
            response =response ,
            requester_id =requester_id ,
            on_undo =_handle_undo ,
            on_rerun =_handle_rerun ,
        )

    async def _dispatch_agent_response (self ,channel ,response ,reply_to =None ):
        """Send natural reply, rich interactive execution report, or Smart Confirmation buttons."""
        mentions =discord .AllowedMentions (everyone =False ,roles =False ,users =True )
        guild =getattr (channel ,"guild",None )
        requester_id =response .requester_id or (reply_to .author .id if reply_to and getattr (reply_to ,"author",None )else 0 )

        # If destructive/sensitive actions require explicit confirmation, present ApprovalView
        if response .pending_approval is not None :
            approval =response .pending_approval 
            embed =ApprovalManager .build_approval_embed (approval )

            async def _handle_approve (interaction :discord .Interaction ,approval_id :str ):
                await interaction .response .defer ()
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
                result_embed =self .agent .build_result_embed (
                    approved_response ,
                    guild =interaction .guild ,
                    bot =self .bot ,
                    title_override =f"{ZSAFE} Xypher AI Agent • Approved Plan Report"if ok else f"{ZWARNING} Xypher AI Agent • Approved Plan Issues",
                    approved_by =interaction .user ,
                )
                if result_embed is None :
                    result_embed =discord .Embed (
                        title =f"{TICK} Approved Plan Executed"if ok else f"{ZWARNING} Approved Plan Completed with Issues",
                        description =report [:3900 ],
                        color =0x10B981 if ok else 0xF59E0B ,
                        timestamp =discord .utils .utcnow (),
                    )
                    result_embed .set_footer (text =f"Approved by {interaction.user} • {approval_id}")
                try :
                    await interaction .message .edit (view =view )
                except Exception :
                    pass
                report_view =self ._build_report_view (approved_response ,requester_id =interaction .user .id )
                sent_report =await interaction .followup .send (embed =result_embed ,view =report_view )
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
                    await interaction .response .send_message (msg ,ephemeral =True )
                    return 
                cancel_embed =discord .Embed (
                    title =f"{CROSS} Action Plan Cancelled",
                    description =msg ,
                    color =0x64748B ,
                    timestamp =discord .utils .utcnow (),
                )
                cancel_embed .set_footer (text =f"Cancelled by {interaction.user} • {approval_id}")
                await interaction .response .edit_message (embed =cancel_embed ,view =view )

            ttl =max (30.0 ,float ((approval .expires_at -approval .created_at ).total_seconds ()))
            view =ApprovalView (
                approval =approval ,
                on_approve =_handle_approve ,
                on_cancel =_handle_cancel ,
                timeout =ttl ,
            )
            if reply_to :
                sent =await reply_to .reply (embed =embed ,view =view ,mention_author =True ,allowed_mentions =mentions )
            else :
                sent =await channel .send (embed =embed ,view =view ,allowed_mentions =mentions )
            view .message =sent 
            if getattr (sent ,"id",None ):
                self ._ai_message_ids .append (sent .id )
            return 

        # If mutating tools were executed or errors occurred, show rich interactive Execution Report
        report_embed =self .agent .build_result_embed (response ,guild =guild ,bot =self .bot )
        if report_embed is not None :
            report_view =self ._build_report_view (response ,requester_id =requester_id )
            if reply_to :
                sent =await reply_to .reply (embed =report_embed ,view =report_view ,mention_author =True ,allowed_mentions =mentions )
            else :
                sent =await channel .send (embed =report_embed ,view =report_view ,allowed_mentions =mentions )
            report_view .message =sent 
            if getattr (sent ,"id",None ):
                self ._ai_message_ids .append (sent .id )
            return 

        # Ordinary conversational response — preserve natural chat feel
        await self .split_and_send (channel ,response .text or "Done!",reply_to =reply_to ,allowed_mentions =mentions )

    @ai .command (name ="agent",aliases =["do","manage","run"],description ="Ask Xypher AI Agent V2 to manage your server in natural language")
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
            await ctx .send (embed =embed )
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
        await ctx .send (embed =embed )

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
        await ctx .send (embed =embed )

    @ai .command (name ="memory",description ="View or clear your scoped AI Agent session memory")
    @commands .guild_only ()
    async def ai_memory (self ,ctx :commands .Context ,action :str ="show"):
        """Inspect or clear your guild-scoped AI Agent memory."""
        await self .agent .initialize ()
        act =action .strip ().lower ()
        if act =="clear":
            counts =await self .agent .memory .clear_user_memory (ctx .guild .id ,ctx .author .id )
            await ctx .send (
                f"{DELETE_ALT1} Cleared your AI Agent memory for this server "
                f"({counts['messages_deleted']} messages, {counts['entities_deleted']} tracked resources)."
            )
            return

        summary =await self .agent .memory .build_context_summary (ctx .guild .id ,ctx .author .id )
        embed =discord .Embed (
            title =f"{SYSTEM} Your Scoped AI Agent Memory",
            description =summary [:3900 ]if summary else "No tracked server entities or preferences stored yet.",
            color =0x5865F2 ,
        )
        embed .set_footer (text ="Memory is strictly isolated to this server and your user ID. Use `ai memory clear` to reset.")
        await ctx .send (embed =embed )

    @ai .command (name ="status",description ="View Xypher AI Agent V2 status and configuration")
    @commands .guild_only ()
    async def ai_status (self ,ctx :commands .Context ):
        """Display AI Agent V2 runtime status and guild settings."""
        await self .agent .initialize ()
        cfg =await self .agent .db .get_guild_config (ctx .guild .id )
        ops =await self .agent .history .list_operations (ctx .guild .id ,limit =5 )
        embed =discord .Embed (
            title =f"{THUNDER} Xypher AI Agent V2 Status",
            color =0x5865F2 ,
            timestamp =discord .utils .utcnow (),
        )
        embed .add_field (name =f"{ZSETTINGS} Enabled",value =f"{ENABLE if cfg.enabled else DISABLE} `{cfg.enabled}`",inline =True )
        embed .add_field (name =f"{ZSAFE} Policy",value =f"`{cfg.execution_policy.value}`",inline =True )
        embed .add_field (name =f"{ZAI} Model",value =f"`{cfg.model}`",inline =True )
        embed .add_field (name =f"{ZWRENCH} Registered Tools",value =f"`{len(self.agent.registry.list_names())}`",inline =True )
        embed .add_field (name =f"{XYPHERLINKS} Internet Access",value =f"{ENABLE if cfg.internet_access else DISABLE} `{cfg.internet_access}`",inline =True )
        embed .add_field (name =f"{SYSTEM} Memory Enabled",value =f"{ENABLE if cfg.memory_enabled else DISABLE} `{cfg.memory_enabled}`",inline =True )
        embed .add_field (
            name =f"{TIME} Limits",
            value =f"Max tools/req: `{cfg.max_tool_calls}` • Max steps/plan: `{cfg.max_plan_steps}` • Timeout: `{cfg.max_execution_seconds}s`",
            inline =False ,
        )
        embed .add_field (name =f"{INDEX} Recent Operations",value =f"`{len(ops)}`",inline =True )
        await ctx .send (embed =embed )



async def setup (bot):
    await bot.add_cog(AI(bot ))