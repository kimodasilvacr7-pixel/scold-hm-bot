import logging
import glob
import random
import os
import sqlite3
import json
import asyncio
import aiohttp
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional

import yt_dlp
from telegram import Update, ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.ext import ApplicationBuilder, MessageHandler, CallbackQueryHandler, filters, ContextTypes, CommandHandler, ChatMemberHandler
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# executor مخصص للتحميل - عشان ميوقفش البوت
_download_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="dl")

# ======================[ إعدادات ]======================
TOKEN = "8787980170:AAF79Lr8XRkigMUOp1ze8gC1P6rJfm4p6Zs"
BOT_NAME = "سكولد"
OWNER_ID = 7779584407
OWNER_USER = "svszt"
OWNER_BIO = (
    "• USE ↦ ⋆ 𝑺𝒄𝒐𝒍𝒅\n\n"
    "• bio ↦ 𓏺 𝖲𝗎𝗉𝖾𝗋 : @s_u_p_2 , "
    "𓏺 ChAt : @hereisland , "
    "𓏺 TrUsT : @Pa_SGL , "
    "𓏺 Bro : @l_x_e ."
)
CHANNELS = ["@Quran_Yotla", "@sirocket"]

QUOTES = [
    "لا تحزن إن الله معنا 🌙",
    "خير الناس أنفعهم للناس 💫",
    "الصدق ينجي دائماً ✨",
    "من جد وجد، ومن زرع حصد 🌱",
    "العلم نور يضيء الدرب 💡",
    "الصبر مفتاح الفرج 🗝️",
    "كن كالنخلة.. تُرمى بالحجارة وتُعطي التمر 🌴",
    "لا يُكلّف الله نفساً إلا وسعها 🤲",
]
POEMS = [
    "إذا الشعب يوماً أراد الحياة\nفلا بد أن يستجيب القدر",
    "قفا نبك من ذكرى حبيب ومنزل\nبسقط اللوى بين الدخول فحومل",
    "وما نيل المطالب بالتمني\nولكن تُؤخذ الدنيا غلابا",
]
STORIES = [
    "كان يا ما كان في قديم الزمان...\nكان هناك ملك عادل يحكم مملكة جميلة 🏰",
    "يحكى أن هناك رجلاً حكيماً كان يعيش في قرية صغيرة...\nكان الناس يأتون إليه من كل مكان لطلب الحكمة 📖",
]

BOT_REPLIES = [
    "هلا! أنا موجود وبخير",
    "نعم، أنا هنا! كيف أقدر أساعدك؟",
    "موجود موجود! اكتب الاوامر وأنا معك",
    "أيوه، سكولد حاضر!",
    "هلا هلا! خدمتك أمر",
]

DOT_REPLIES = [
    "صلِّ على النبي محمد ﷺ",
    "اذكر الله.. سبحان الله وبحمده",
    "لا إله إلا الله وحده لا شريك له",
    "اللهم صل وسلم على نبينا محمد",
    "استغفر الله العظيم وأتوب إليه",
    "الحمد لله رب العالمين",
]

SCOLD_REPLIES = [
    "أنا هنا! سكولد حاضر",
    "يسلمك! سكولد في الخدمة",
    "نعم نعم! سكولد موجود",
    "هلا! سكولد بكل حب",
    "أيوه سكولد هنا! كيف أساعدك؟",
]


# ======================[ دوال الأزرار الملونة ]======================
def _build_kb(rows):
    """يحوّل list of list of dict إلى inline_keyboard جاهزة للـ API مع style"""
    result = []
    for row in rows:
        new_row = []
        for btn in row:
            b = {"text": btn["text"]}
            if "callback_data" in btn:
                b["callback_data"] = btn["callback_data"]
            if "url" in btn:
                b["url"] = btn["url"]
            if "style" in btn:
                b["style"] = btn["style"]
            new_row.append(b)
        result.append(new_row)
    return result

async def _send_msg(bot, chat_id: int, text: str, keyboard: list = None, reply_to: int = None):
    """إرسال رسالة مع أزرار ملونة عبر raw HTTP"""
    token = bot.token
    payload = {"chat_id": chat_id, "text": text}
    if keyboard:
        payload["reply_markup"] = {"inline_keyboard": _build_kb(keyboard)}
    if reply_to:
        payload["reply_to_message_id"] = reply_to
    try:
        async with aiohttp.ClientSession() as session:
            await session.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json=payload, timeout=aiohttp.ClientTimeout(total=10)
            )
    except:
        pass

async def _edit_msg(bot, chat_id: int, message_id: int, text: str, keyboard: list = None):
    """تعديل رسالة مع أزرار ملونة عبر raw HTTP"""
    token = bot.token
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text}
    if keyboard:
        payload["reply_markup"] = {"inline_keyboard": _build_kb(keyboard)}
    try:
        async with aiohttp.ClientSession() as session:
            await session.post(
                f"https://api.telegram.org/bot{token}/editMessageText",
                json=payload, timeout=aiohttp.ClientTimeout(total=10)
            )
    except:
        pass

def _build_styled_keyboard(keyboard: list) -> list:
    return _build_kb(keyboard)

async def _send_styled_message(bot, chat_id: int, text: str, keyboard: list, reply_to: int = None):
    await _send_msg(bot, chat_id, text, keyboard, reply_to)

async def _edit_styled_message(bot, chat_id: int, message_id: int, text: str, keyboard: list):
    await _edit_msg(bot, chat_id, message_id, text, keyboard)

# ======================[ قاعدة البيانات ]=======================
def setup_db():
    conn = sqlite3.connect('scold_master.db')
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS ranks 
                      (chat_id INTEGER, user_id INTEGER, role TEXT, PRIMARY KEY(chat_id, user_id))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS locks 
                      (chat_id INTEGER, lock_type TEXT, status INTEGER DEFAULT 0, PRIMARY KEY(chat_id, lock_type))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS restrict_locks 
                      (chat_id INTEGER, lock_type TEXT, status INTEGER DEFAULT 0, PRIMARY KEY(chat_id, lock_type))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS settings 
                      (chat_id INTEGER, setting TEXT, status INTEGER DEFAULT 1, PRIMARY KEY(chat_id, setting))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS welcome 
                      (chat_id INTEGER PRIMARY KEY, welcome_text TEXT, rules_text TEXT, link TEXT)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS replies 
                      (chat_id INTEGER, keyword TEXT, reply_text TEXT, reply_type TEXT DEFAULT 'text', reply_data TEXT, PRIMARY KEY(chat_id, keyword))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS marriage 
                      (chat_id INTEGER, user1 INTEGER, user2 INTEGER, date TEXT)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS warnings 
                      (chat_id INTEGER, user_id INTEGER, count INTEGER DEFAULT 0, PRIMARY KEY(chat_id, user_id))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS groups 
                      (group_id INTEGER PRIMARY KEY, group_title TEXT, added_by INTEGER, date TEXT)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS banned 
                      (chat_id INTEGER, user_id INTEGER, type TEXT, until INTEGER DEFAULT 0, PRIMARY KEY(chat_id, user_id, type))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS fun_ranks 
                      (chat_id INTEGER, user_id INTEGER, role TEXT, PRIMARY KEY(chat_id, user_id))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS votes 
                      (chat_id INTEGER, message_id INTEGER, target_id INTEGER, votes TEXT, end_time INTEGER, PRIMARY KEY(chat_id, message_id))''')
    # جداول المحتوى الحساس
    cursor.execute('''CREATE TABLE IF NOT EXISTS sensitive_locks
                      (chat_id INTEGER, lock_type TEXT, status INTEGER DEFAULT 0, PRIMARY KEY(chat_id, lock_type))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS photo_locks
                      (chat_id INTEGER, lock_type TEXT, status INTEGER DEFAULT 0, PRIMARY KEY(chat_id, lock_type))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS sensitive_settings
                      (chat_id INTEGER, max_warns INTEGER DEFAULT 3, restrict_minutes INTEGER DEFAULT 60,
                       PRIMARY KEY(chat_id))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS sensitive_warns
                      (chat_id INTEGER, user_id INTEGER, count INTEGER DEFAULT 0, PRIMARY KEY(chat_id, user_id))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS sensitive_whitelist
                      (chat_id INTEGER, message_id INTEGER, PRIMARY KEY(chat_id, message_id))''')
    # جداول التنظيف
    cursor.execute('''CREATE TABLE IF NOT EXISTS clean_settings
                      (chat_id INTEGER, auto_clean INTEGER DEFAULT 0, smart_clean INTEGER DEFAULT 0,
                       clean_channels INTEGER DEFAULT 1, clean_seconds INTEGER DEFAULT 60,
                       clean_count INTEGER DEFAULT 100,
                       videos INTEGER DEFAULT 1, fingerprints INTEGER DEFAULT 1, gifs INTEGER DEFAULT 1,
                       photos INTEGER DEFAULT 1, vstickers INTEGER DEFAULT 1, stickers INTEGER DEFAULT 1,
                       songs INTEGER DEFAULT 1, voices INTEGER DEFAULT 1, locations INTEGER DEFAULT 1,
                       contacts INTEGER DEFAULT 1, files INTEGER DEFAULT 1, links INTEGER DEFAULT 1,
                       usernames INTEGER DEFAULT 1, edited INTEGER DEFAULT 1,
                       PRIMARY KEY(chat_id))''')
    conn.commit()
    conn.close()

setup_db()

# ======================[ دوال قاعدة البيانات ]======================
def get_role(chat_id, user_id):
    # المطور دائماً مطور اساسي في أي مكان
    if user_id == OWNER_ID:
        return "مطور اساسي"
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT role FROM ranks WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    row = c.fetchone()
    conn.close()
    return row[0] if row else "عضو"

def set_role(chat_id, user_id, role):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO ranks VALUES (?,?,?)", (chat_id, user_id, role))
    conn.commit()
    conn.close()

def remove_role(chat_id, user_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("DELETE FROM ranks WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    conn.commit()
    conn.close()

def get_all_roles(chat_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT user_id, role FROM ranks WHERE chat_id=?", (chat_id,))
    rows = c.fetchall()
    conn.close()
    return rows

def is_locked(chat_id, lock_type):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT status FROM locks WHERE chat_id=? AND lock_type=?", (chat_id, lock_type))
    row = c.fetchone()
    conn.close()
    return row[0] == 1 if row else False

def set_lock(chat_id, lock_type, status):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO locks VALUES (?,?,?)", (chat_id, lock_type, 1 if status else 0))
    conn.commit()
    conn.close()

def is_restrict_locked(chat_id, lock_type):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT status FROM restrict_locks WHERE chat_id=? AND lock_type=?", (chat_id, lock_type))
    row = c.fetchone()
    conn.close()
    return row[0] == 1 if row else False

def set_restrict_lock(chat_id, lock_type, status):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO restrict_locks VALUES (?,?,?)", (chat_id, lock_type, 1 if status else 0))
    conn.commit()
    conn.close()

def get_setting(chat_id, setting):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT status FROM settings WHERE chat_id=? AND setting=?", (chat_id, setting))
    row = c.fetchone()
    conn.close()
    return row[0] == 1 if row else True

def set_setting(chat_id, setting, status):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO settings VALUES (?,?,?)", (chat_id, setting, 1 if status else 0))
    conn.commit()
    conn.close()

def add_warning(chat_id, user_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT count FROM warnings WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    row = c.fetchone()
    new_count = (row[0] + 1) if row else 1
    c.execute("INSERT OR REPLACE INTO warnings VALUES (?,?,?)", (chat_id, user_id, new_count))
    conn.commit()
    conn.close()
    return new_count

def get_warnings(chat_id, user_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT count FROM warnings WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0

def clear_warnings(chat_id, user_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("DELETE FROM warnings WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    conn.commit()
    conn.close()

def is_banned(chat_id, user_id, ban_type="ban"):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT until FROM banned WHERE chat_id=? AND user_id=? AND type=?", (chat_id, user_id, ban_type))
    row = c.fetchone()
    conn.close()
    if row:
        if row[0] == 0 or row[0] > int(datetime.now().timestamp()):
            return True
    return False

def add_ban(chat_id, user_id, ban_type, until=0):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO banned VALUES (?,?,?,?)", (chat_id, user_id, ban_type, until))
    conn.commit()
    conn.close()

def remove_ban(chat_id, user_id, ban_type):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("DELETE FROM banned WHERE chat_id=? AND user_id=? AND type=?", (chat_id, user_id, ban_type))
    conn.commit()
    conn.close()

def add_group(group_id, group_title, added_by):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO groups VALUES (?,?,?,?)", (group_id, group_title, added_by, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_fun_role(chat_id, user_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT role FROM fun_ranks WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def set_fun_role(chat_id, user_id, role):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO fun_ranks VALUES (?,?,?)", (chat_id, user_id, role))
    conn.commit()
    conn.close()

def remove_fun_role(chat_id, user_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("DELETE FROM fun_ranks WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    conn.commit()
    conn.close()

def get_all_fun_ranks(chat_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT user_id, role FROM fun_ranks WHERE chat_id=?", (chat_id,))
    rows = c.fetchall()
    conn.close()
    return rows

# ======================[ دوال المحتوى الحساس ]======================
SENSITIVE_TYPES = ["المخدرات", "الاسلحه", "الدموي", "الهوية", "العنف", "الوثائق"]

SENSITIVE_KEYWORDS = {
    "المخدرات": ["مخدرات", "حبوب", "شابو", "كوكايين", "هيروين", "ماريجوانا", "حشيش", "مخدر", "بودر", "drug", "weed", "cocaine", "heroin"],
    "الاسلحه": ["سلاح", "مسدس", "بندقية", "رصاصة", "سكين", "خنجر", "قنبلة", "متفجر", "gun", "pistol", "rifle", "weapon", "bomb", "knife"],
    "الدموي": ["ذبح", "قتل", "دماء", "دموي", "مجزرة", "اعدام", "ذبيحة"],
    "الهوية": ["هوية", "جواز سفر", "بطاقة هوية", "رقم هوية", "national id", "passport"],
    "العنف": ["تعذيب", "ضرب", "إيذاء", "اعتداء", "تحرش", "عنف", "violence", "assault"],
    "الوثائق": ["وثيقة مزورة", "تزوير", "شهادة مزورة", "fake document", "forge"],
}

def is_sensitive_locked(chat_id, lock_type):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT status FROM sensitive_locks WHERE chat_id=? AND lock_type=?", (chat_id, lock_type))
    row = c.fetchone()
    conn.close()
    return row[0] == 1 if row else False

def set_sensitive_lock(chat_id, lock_type, status):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO sensitive_locks VALUES (?,?,?)", (chat_id, lock_type, 1 if status else 0))
    conn.commit()
    conn.close()

def is_photo_locked(chat_id, lock_type):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT status FROM photo_locks WHERE chat_id=? AND lock_type=?", (chat_id, lock_type))
    row = c.fetchone()
    conn.close()
    return row[0] == 1 if row else False

def set_photo_lock(chat_id, lock_type, status):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO photo_locks VALUES (?,?,?)", (chat_id, lock_type, 1 if status else 0))
    conn.commit()
    conn.close()


def get_sensitive_settings(chat_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT max_warns, restrict_minutes FROM sensitive_settings WHERE chat_id=?", (chat_id,))
    row = c.fetchone()
    conn.close()
    return row if row else (3, 60)

def set_sensitive_settings(chat_id, max_warns=None, restrict_minutes=None):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT chat_id FROM sensitive_settings WHERE chat_id=?", (chat_id,))
    exists = c.fetchone()
    if exists:
        if max_warns is not None:
            c.execute("UPDATE sensitive_settings SET max_warns=? WHERE chat_id=?", (max_warns, chat_id))
        if restrict_minutes is not None:
            c.execute("UPDATE sensitive_settings SET restrict_minutes=? WHERE chat_id=?", (restrict_minutes, chat_id))
    else:
        mw = max_warns or 3
        rm = restrict_minutes or 60
        c.execute("INSERT INTO sensitive_settings VALUES (?,?,?)", (chat_id, mw, rm))
    conn.commit()
    conn.close()

def add_sensitive_warn(chat_id, user_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT count FROM sensitive_warns WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    row = c.fetchone()
    new_count = (row[0] + 1) if row else 1
    c.execute("INSERT OR REPLACE INTO sensitive_warns VALUES (?,?,?)", (chat_id, user_id, new_count))
    conn.commit()
    conn.close()
    return new_count

def get_sensitive_warns(chat_id, user_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT count FROM sensitive_warns WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0

def clear_sensitive_warns(chat_id, user_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("DELETE FROM sensitive_warns WHERE chat_id=? AND user_id=?", (chat_id, user_id))
    conn.commit()
    conn.close()

def add_sensitive_whitelist(chat_id, message_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO sensitive_whitelist VALUES (?,?)", (chat_id, message_id))
    conn.commit()
    conn.close()

def is_whitelisted(chat_id, message_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT 1 FROM sensitive_whitelist WHERE chat_id=? AND message_id=?", (chat_id, message_id))
    row = c.fetchone()
    conn.close()
    return row is not None

# ======================[ دوال التنظيف ]======================
def get_clean_settings(chat_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT * FROM clean_settings WHERE chat_id=?", (chat_id,))
    row = c.fetchone()
    conn.close()
    if row:
        keys = ["chat_id","auto_clean","smart_clean","clean_channels","clean_seconds","clean_count",
                "videos","fingerprints","gifs","photos","vstickers","stickers","songs","voices",
                "locations","contacts","files","links","usernames","edited"]
        return dict(zip(keys, row))
    return {
        "chat_id": chat_id, "auto_clean": 0, "smart_clean": 0, "clean_channels": 1,
        "clean_seconds": 60, "clean_count": 100,
        "videos": 1, "fingerprints": 1, "gifs": 1, "photos": 1, "vstickers": 1,
        "stickers": 1, "songs": 1, "voices": 1, "locations": 1, "contacts": 1,
        "files": 1, "links": 1, "usernames": 1, "edited": 1
    }

def save_clean_settings(chat_id, **kwargs):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT chat_id FROM clean_settings WHERE chat_id=?", (chat_id,))
    if c.fetchone():
        for k, v in kwargs.items():
            c.execute(f"UPDATE clean_settings SET {k}=? WHERE chat_id=?", (v, chat_id))
    else:
        c.execute("""INSERT INTO clean_settings VALUES (?,0,0,1,60,100,1,1,1,1,1,1,1,1,1,1,1,1,1,1)""", (chat_id,))
        for k, v in kwargs.items():
            c.execute(f"UPDATE clean_settings SET {k}=? WHERE chat_id=?", (v, chat_id))
    conn.commit()
    conn.close()

# قاموس تخزين حالة المحادثة للـ AI في الخاص
dm_conversations = {}

def get_welcome(chat_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT welcome_text, rules_text, link FROM welcome WHERE chat_id=?", (chat_id,))
    row = c.fetchone()
    conn.close()
    return row if row else (None, None, None)

def set_welcome(chat_id, welcome_text=None, rules_text=None, link=None):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT chat_id FROM welcome WHERE chat_id=?", (chat_id,))
    exists = c.fetchone()
    if exists:
        if welcome_text is not None:
            c.execute("UPDATE welcome SET welcome_text=? WHERE chat_id=?", (welcome_text, chat_id))
        if rules_text is not None:
            c.execute("UPDATE welcome SET rules_text=? WHERE chat_id=?", (rules_text, chat_id))
        if link is not None:
            c.execute("UPDATE welcome SET link=? WHERE chat_id=?", (link, chat_id))
    else:
        c.execute("INSERT INTO welcome VALUES (?,?,?,?)", (chat_id, welcome_text, rules_text, link))
    conn.commit()
    conn.close()

def get_replies(chat_id):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT keyword, reply_text, reply_type, reply_data FROM replies WHERE chat_id=?", (chat_id,))
    rows = c.fetchall()
    conn.close()
    return rows

# ======================[ دوال مساعدة ]======================
async def is_admin_or_higher(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int = None) -> bool:
    if user_id is None:
        user_id = update.effective_user.id
    if user_id == OWNER_ID:
        return True
    chat_id = update.effective_chat.id
    role = get_role(chat_id, user_id)
    if role in ["مالك اساسي", "مالك", "منشئ", "مدير", "ادمن"]:
        return True
    try:
        member = await context.bot.get_chat_member(chat_id, user_id)
        return member.status in ['administrator', 'creator']
    except:
        return False

async def can_manage(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    if not await is_admin_or_higher(update, context):
        await update.message.reply_text("⛔ ليس لديك صلاحية لهذا الأمر")
        return False
    return True

def parse_time(time_str: str) -> int:
    try:
        if time_str.endswith('h'):
            return int(time_str[:-1]) * 3600
        elif time_str.endswith('d'):
            return int(time_str[:-1]) * 86400
        elif time_str.endswith('m'):
            return int(time_str[:-1]) * 60
        elif time_str.endswith('s'):
            return int(time_str[:-1])
        else:
            return int(time_str) * 60
    except:
        return 3600

async def get_target_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.reply_to_message:
        return update.message.reply_to_message.from_user
    if context.args:
        try:
            user_id = int(context.args[0])
            return await context.bot.get_chat(user_id)
        except ValueError:
            username = context.args[0].lstrip('@')
            try:
                return await context.bot.get_chat(f"@{username}")
            except:
                pass
        except:
            pass
    return None

# ======================[ الاشتراك الإجباري ]======================
async def check_sub(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user_id = update.effective_user.id
    if user_id == OWNER_ID:
        return True
    not_subscribed = []
    for ch in CHANNELS:
        try:
            m = await context.bot.get_chat_member(chat_id=ch, user_id=user_id)
            if m.status in ['left', 'kicked']:
                not_subscribed.append(ch)
        except:
            continue
    if not_subscribed:
        keyboard = []
        for ch in not_subscribed:
            keyboard.append([{"text": f"📢 اشترك في {ch}", "url": f"https://t.me/{ch[1:]}"}])
        keyboard.append([{"text": "✅ تم الاشتراك — تحقق", "callback_data": "verify", "style": "success"}])
        text = (
            f"╔══════════════╗\n"
            f"  ⚠️ عزيزي {update.effective_user.first_name}\n"
            f"  يجب الاشتراك في قنواتنا أولاً!\n"
            f"╚══════════════╝"
        )
        token = update.get_bot().token if hasattr(update, 'get_bot') else None
        try:
            if update.message:
                await _send_msg(update.message.get_bot(), update.message.chat_id, text, keyboard)
            elif update.callback_query:
                await _edit_msg(update.callback_query.get_bot(), update.callback_query.message.chat_id,
                                update.callback_query.message.message_id, text, keyboard)
        except:
            pass
        return False
    return True

async def verify_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if await check_sub(update, context):
        await query.edit_message_text("✅ تم التحقق! أهلاً بك في سكولد 🎉")

# ======================[ /start ]======================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_sub(update, context):
        return
    user = update.effective_user
    keyboard = [
        [{"text": "➕ أضفني لمجموعتك", "url": f"https://t.me/{context.bot.username}?startgroup=true"}],
        [
            {"text": "📢 قناة البوت", "url": f"https://t.me/{CHANNELS[1][1:]}"},
            {"text": "👤 المطور",      "url": f"https://t.me/{OWNER_USER}"},
        ],
        [{"text": "📋 الأوامر", "callback_data": "cmd_back", "style": "primary"}],
    ]
    text = (
        f"مرحبًا {user.first_name}! أنا «سـكـولـد» بوت حماية وتسلية متكامل!\n\n"
        f"• أحمـي مجموعتك 💂‍♂️\n"
        f"• أضيف التفاعل والمتعة 🎮\n"
        f"• أنظمة: الزواج، التحميل، الردود، وأكثر! ⚔️💰\n\n"
        f"🔹 أضفني لجروبك\n"
        f"🔹 ارفعني مشرف\n"
        f"🔹 أرسل (تفعيل) لبدء المتعة!\n\n"
        f"Dev ↬ @{OWNER_USER}\n"
        f"Ch ↬ @{CHANNELS[1][1:]}"
    )
    await _send_msg(context.bot, update.effective_chat.id, text, keyboard)

# ======================[ عرض المالك ]======================
async def show_owner_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        owner = await context.bot.get_chat(OWNER_ID)
        name = owner.first_name or "سكولد"
        username = f"@{owner.username}" if owner.username else f"@{OWNER_USER}"
        bio_text = owner.bio or OWNER_BIO
        photos = await context.bot.get_user_profile_photos(OWNER_ID, limit=1)
        kb = [[{"text": "👤 حساب المالك", "url": f"https://t.me/{OWNER_USER}"}]]
        caption = (
            f"معلومات المالك:\n"
            f"━━━━━━━━━━━━━━\n"
            f"الاسم: {name}\n"
            f"اليوزر: {username}\n"
            f"الايدي: {OWNER_ID}\n"
            f"━━━━━━━━━━━━━━\n"
            f"{OWNER_BIO}"
        )
        if photos.total_count > 0:
            photo = photos.photos[0][-1]
            owner_btn = InlineKeyboardMarkup([[InlineKeyboardButton("👤 حساب المالك", url=f"https://t.me/{OWNER_USER}")]])
            await update.message.reply_photo(photo.file_id, caption=caption, parse_mode=ParseMode.MARKDOWN, reply_markup=owner_btn)
        else:
            owner_btn = InlineKeyboardMarkup([[InlineKeyboardButton("👤 حساب المالك", url=f"https://t.me/{OWNER_USER}")]])
            await update.message.reply_text(caption, parse_mode=ParseMode.MARKDOWN, reply_markup=owner_btn)
    except Exception as e:
        await update.message.reply_text(
            f"👑 المالك: @{OWNER_USER}\n{OWNER_BIO}",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("👤 حساب المالك", url=f"https://t.me/{OWNER_USER}")]]),
        )

# ======================[ المطور / مطور السورس ]======================
async def show_dev_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # زخرفة اسم المطور في الزر
    styled_btn = "⋆ 𝑺𝒗𝒔𝒛𝒕 ⋆"
    kb = [[{"text": styled_btn, "url": f"https://t.me/{OWNER_USER}"}]]
    caption = (
        f"مطور البوت:\n"
        f"━━━━━━━━━━━━━━\n"
        f"اليوزر: @{OWNER_USER}\n"
        f"━━━━━━━━━━━━━━\n"
        f"{OWNER_BIO}"
    )
    try:
        photos = await context.bot.get_user_profile_photos(OWNER_ID, limit=1)
        if photos.total_count > 0:
            photo = photos.photos[0][-1]
            await update.message.reply_photo(photo.file_id, caption=caption, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(styled_btn, url=f"https://t.me/{OWNER_USER}")]]))
            return
    except:
        pass
    await update.message.reply_text(caption, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(styled_btn, url=f"https://t.me/{OWNER_USER}")]]))

# ======================[ ردود ذكية في المجموعات ]======================
async def smart_replies(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip()
    chat_id = update.effective_chat.id

    # رد على "بوت"
    if text.lower() in ["بوت", "البوت", "bot"]:
        await update.message.reply_text(random.choice(BOT_REPLIES))
        return

    # رد على "."
    if text == ".":
        await update.message.reply_text(random.choice(DOT_REPLIES))
        return

    # رد على "سكولد"
    if "سكولد" in text.lower() or "scold" in text.lower():
        await update.message.reply_text(random.choice(SCOLD_REPLIES))
        return

    # زخرفة + اسم مباشر
    if text.startswith("زخرفة ") and len(text) > 6:
        name = text[6:].strip()
        msg = build_deco_message(name)
        kb = []
        row = []
        for i in range(1, 16):
            row.append({"text": f"{i}", "callback_data": f"deco_copy_{i}_{name[:20]}", "style": "primary"})
            if len(row) == 5:
                kb.append(row)
                row = []
        if row:
            kb.append(row)
        await _send_msg(context.bot, update.effective_chat.id, msg, kb)
        return

# ======================[ أوامر الترحيب والقوانين ]======================
async def welcome_new_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.new_chat_members:
        return
    chat_id = update.effective_chat.id
    if not get_setting(chat_id, "welcome"):
        return
    welcome_text, rules_text, link = get_welcome(chat_id)
    for member in update.message.new_chat_members:
        if member.is_bot:
            continue
        name = member.first_name
        default_text = (
            f"🎉 أهلاً وسهلاً {name} في {update.effective_chat.title}!\n"
            f"نورت المجموعة معنا ✨"
        )
        text = (welcome_text or default_text).replace("{name}", name).replace("{chat}", update.effective_chat.title or "")
        kb = []
        if rules_text:
            kb.append([{"text": "📋 القوانين", "callback_data": f"rules_{chat_id}", "style": "primary"}])
        if link:
            kb.append([{"text": "🔗 رابط المجموعة", "url": link}])
        if kb:
            await _send_msg(context.bot, update.effective_chat.id, text, kb)
        else:
            await update.message.reply_text(text)

async def rules_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    chat_id = int(data.split("_")[1])
    _, rules_text, _ = get_welcome(chat_id)
    if rules_text:
        await query.message.reply_text(f"📋 قوانين المجموعة:\n\n{rules_text}")
    else:
        await query.answer("لا توجد قوانين محددة", show_alert=True)

# ======================[ أوامر الرتب ]======================
def decorate_name(name: str) -> str:
    normal  = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    bold_it = "𝒂𝒃𝒄𝒅𝒆𝒇𝒈𝒉𝒊𝒋𝒌𝒍𝒎𝒏𝒐𝒑𝒒𝒓𝒔𝒕𝒖𝒗𝒘𝒙𝒚𝒛𝑨𝑩𝑪𝑫𝑬𝑭𝑮𝑯𝑰𝑱𝑲𝑳𝑴𝑵𝑶𝑷𝑸𝑹𝑺𝑻𝑼𝑽𝑾𝑿𝒀𝒁𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗"
    result = ""
    for ch in name:
        idx = normal.find(ch)
        result += bold_it[idx] if idx != -1 else ch
    return result

async def promote_user(update: Update, context: ContextTypes.DEFAULT_TYPE, role: str):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("يجب الرد على العضو او كتابة ايديه")
        return
    if target.id == OWNER_ID:
        await update.message.reply_text("لا يمكن تغيير رتبة المطور")
        return
    set_role(update.effective_chat.id, target.id, role)
    deco = decorate_name(target.first_name)
    mention = f'<a href="tg://user?id={target.id}">{deco}</a>'
    await update.message.reply_text(
        f"تم رفع {mention} الى رتبة {role}",
        parse_mode=ParseMode.HTML
    )

async def demote_user(update: Update, context: ContextTypes.DEFAULT_TYPE, role: str):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("يجب الرد على العضو او كتابة ايديه")
        return
    deco = decorate_name(target.first_name)
    mention = f'<a href="tg://user?id={target.id}">{deco}</a>'
    if get_role(update.effective_chat.id, target.id) == role:
        remove_role(update.effective_chat.id, target.id)
        await update.message.reply_text(
            f"تم تنزيل {mention} من رتبة {role}",
            parse_mode=ParseMode.HTML
        )
    else:
        await update.message.reply_text(
            f"{mention} ليس لديه رتبة {role}",
            parse_mode=ParseMode.HTML
        )

async def set_owner(update, context): await promote_user(update, context, "مالك اساسي")
async def set_owner2(update, context): await promote_user(update, context, "مالك")
async def set_creator(update, context): await promote_user(update, context, "منشئ")
async def set_admin(update, context): await promote_user(update, context, "مدير")
async def set_mod(update, context): await promote_user(update, context, "ادمن")
async def set_vip(update, context): await promote_user(update, context, "مميز")

async def remove_owner(update, context): await demote_user(update, context, "مالك اساسي")
async def remove_owner2(update, context): await demote_user(update, context, "مالك")
async def remove_creator(update, context): await demote_user(update, context, "منشئ")
async def remove_admin(update, context): await demote_user(update, context, "مدير")
async def remove_mod(update, context): await demote_user(update, context, "ادمن")
async def remove_vip(update, context): await demote_user(update, context, "مميز")

async def remove_all_roles(update, context):
    if not await can_manage(update, context):
        return
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("DELETE FROM ranks WHERE chat_id=?", (update.effective_chat.id,))
    conn.commit()
    conn.close()
    await update.message.reply_text("✅ تم تنزيل جميع الرتب")

# ======================[ عرض الرتب ]======================
async def show_roles_by_type(update, context, role_types: list, title: str):
    rows = get_all_roles(update.effective_chat.id)
    filtered = [r for r in rows if r[1] in role_types]
    if not filtered:
        await update.message.reply_text(f"لا يوجد {title}")
        return
    text = f"📋 {title}:\n━━━━━━━━━━━\n"
    for user_id, role in filtered:
        mention = f'<a href="tg://user?id={user_id}">{user_id}</a>'
        try:
            user = await context.bot.get_chat(user_id)
            dname = decorate_name(user.first_name or str(user_id))
            mention = f'<a href="tg://user?id={user_id}">{dname}</a>'
        except:
            pass
        text += f"• {mention} | {role}\n"
    await update.message.reply_text(text[:4000], parse_mode=ParseMode.HTML)

async def show_owners(update, context): await show_roles_by_type(update, context, ["مالك اساسي", "مالك"], "👑 المالكين")
async def show_creators(update, context): await show_roles_by_type(update, context, ["منشئ"], "👤 المنشئين")
async def show_admins(update, context): await show_roles_by_type(update, context, ["مدير", "ادمن"], "🛡️ المدراء والادمنية")
async def show_vips(update, context): await show_roles_by_type(update, context, ["مميز"], "⭐ المميزين")

async def show_banned(update, context):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT user_id FROM banned WHERE chat_id=? AND type='ban'", (update.effective_chat.id,))
    rows = c.fetchall()
    conn.close()
    if not rows:
        await update.message.reply_text("لا يوجد محظورين")
        return
    text = "🚫 المحظورين:\n━━━━━━━━━━━\n"
    for (user_id,) in rows:
        mention = f'<a href="tg://user?id={user_id}">{user_id}</a>'
        try:
            user = await context.bot.get_chat(user_id)
            dname = decorate_name(user.first_name or str(user_id))
            mention = f'<a href="tg://user?id={user_id}">{dname}</a>'
        except:
            pass
        text += f"• {mention}\n"
    await update.message.reply_text(text[:4000], parse_mode=ParseMode.HTML)

async def show_muted(update, context):
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT user_id FROM banned WHERE chat_id=? AND type='mute'", (update.effective_chat.id,))
    rows = c.fetchall()
    conn.close()
    if not rows:
        await update.message.reply_text("لا يوجد مكتومين")
        return
    text = "🔇 المكتومين:\n━━━━━━━━━━━\n"
    for (user_id,) in rows:
        mention = f'<a href="tg://user?id={user_id}">{user_id}</a>'
        try:
            user = await context.bot.get_chat(user_id)
            dname = decorate_name(user.first_name or str(user_id))
            mention = f'<a href="tg://user?id={user_id}">{dname}</a>'
        except:
            pass
        text += f"• {mention}\n"
    await update.message.reply_text(text[:4000], parse_mode=ParseMode.HTML)

async def show_my_role(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    role = get_role(chat_id, user_id)
    fun_role = get_fun_role(chat_id, user_id)
    warns = get_warnings(chat_id, user_id)
    text = (
        f"👤 معلوماتك:\n━━━━━━━━━━━\n"
        f"• الاسم: {update.effective_user.first_name}\n"
        f"• الآيدي: `{user_id}`\n"
        f"• الرتبة: {role}\n"
    )
    if fun_role:
        text += f"• رتبة التسلية: {fun_role}\n"
    text += f"• التحذيرات: {warns}/5"
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

# ======================[ حظر وطرد وكتم ]======================
async def ban_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("الرد على العضو او كتابة ايديه")
        return
    if target.id == OWNER_ID:
        await update.message.reply_text("لا يمكن حظر المطور")
        return
    try:
        await context.bot.ban_chat_member(update.effective_chat.id, target.id)
        add_ban(update.effective_chat.id, target.id, "ban")
        mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
        await update.message.reply_text(f"تم حظر {mention}", parse_mode=ParseMode.HTML)
    except TelegramError as e:
        await update.message.reply_text(f"فشل الحظر: {str(e)[:100]}")

async def unban_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("الرد على العضو او كتابة ايديه")
        return
    try:
        await context.bot.unban_chat_member(update.effective_chat.id, target.id)
        remove_ban(update.effective_chat.id, target.id, "ban")
        mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
        await update.message.reply_text(f"تم الغاء حظر {mention}", parse_mode=ParseMode.HTML)
    except TelegramError as e:
        await update.message.reply_text(f"فشل: {str(e)[:100]}")

async def kick_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("الرد على العضو")
        return
    if target.id == OWNER_ID:
        await update.message.reply_text("لا يمكن طرد المطور")
        return
    try:
        await context.bot.ban_chat_member(update.effective_chat.id, target.id)
        await context.bot.unban_chat_member(update.effective_chat.id, target.id)
        mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
        await update.message.reply_text(f"تم طرد {mention}", parse_mode=ParseMode.HTML)
    except TelegramError as e:
        await update.message.reply_text(f"فشل الطرد: {str(e)[:100]}")

async def mute_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("الرد على العضو")
        return
    if target.id == OWNER_ID:
        await update.message.reply_text("لا يمكن كتم المطور")
        return
    add_ban(update.effective_chat.id, target.id, "mute", 0)
    try:
        await context.bot.restrict_chat_member(
            update.effective_chat.id, target.id,
            ChatPermissions(can_send_messages=False)
        )
    except:
        pass
    mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
    await update.message.reply_text(
        f"تم كتم {mention}\nسيتم حذف رسائله تلقائياً.",
        parse_mode=ParseMode.HTML
    )

async def unmute_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("الرد على العضو")
        return
    try:
        perms = ChatPermissions(can_send_messages=True)
        try:
            perms = ChatPermissions(
                can_send_messages=True, can_send_media_messages=True,
                can_send_other_messages=True, can_add_web_page_previews=True
            )
        except TypeError:
            pass
        await context.bot.restrict_chat_member(update.effective_chat.id, target.id, perms)
        remove_ban(update.effective_chat.id, target.id, "mute")
        mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
        await update.message.reply_text(f"تم الغاء كتم {mention}", parse_mode=ParseMode.HTML)
    except TelegramError as e:
        await update.message.reply_text(f"فشل: {str(e)[:100]}")

def parse_duration_arabic(text: str):
    """
    يحوّل نص مثل '5 ساعات' أو '30 دقيقة' أو '2 أيام' أو '1h' إلى ثواني.
    يرجع (ثواني, نص_للعرض) أو (None, None) لو مفيش وقت.
    """
    if not text:
        return None, None
    text = text.strip()
    # عربي
    arabic_map = [
        (r"(\d+)\s*(ساعه|ساعة|ساعات|ساعه)", 3600),
        (r"(\d+)\s*(دقيقه|دقيقة|دقايق|دقائق)", 60),
        (r"(\d+)\s*(ثانيه|ثانية|ثواني|ثانية)", 1),
        (r"(\d+)\s*(يوم|أيام|ايام|يومًا)", 86400),
    ]
    for pattern, mult in arabic_map:
        m = re.search(pattern, text)
        if m:
            val = int(m.group(1))
            return val * mult, m.group(0)
    # إنجليزي مختصر
    eng_map = {"h": 3600, "m": 60, "s": 1, "d": 86400}
    m = re.match(r"(\d+)([hmsd])", text, re.IGNORECASE)
    if m:
        val = int(m.group(1))
        unit = m.group(2).lower()
        return val * eng_map[unit], text
    # رقم فقط → دقائق
    m = re.match(r"(\d+)$", text)
    if m:
        val = int(m.group(1))
        return val * 60, f"{val} دقيقة"
    return None, None

async def restrict_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text(
            "⚠️ الرد على العضو\n\n"
            "استخدم:\n"
            "• تقييد  ← تقييد دائم\n"
            "• تقييد 5 ساعات\n"
            "• تقييد 30 دقيقة\n"
            "• تقييد 2 أيام\n"
            "• تقييد 1h / 30m / 2d"
        )
        return
    # استخراج الوقت من باقي الرسالة
    msg_text = update.message.text or ""
    # نزيل اسم الأمر من أول الرسالة
    time_part = re.sub(r"^تقييد\s*", "", msg_text).strip()
    # لو في target من reply مش من args، نأخذ الوقت من كل النص بعد الأمر
    if update.message.reply_to_message and context.args:
        time_part = " ".join(context.args)
    elif not update.message.reply_to_message and context.args and len(context.args) > 1:
        time_part = " ".join(context.args[1:])
    
    seconds, display = parse_duration_arabic(time_part)
    
    if seconds:
        until = datetime.now() + timedelta(seconds=seconds)
        until_date = until
        time_text = display
    else:
        until_date = None
        time_text = "دائماً"
    
    try:
        await context.bot.restrict_chat_member(
            update.effective_chat.id, target.id,
            ChatPermissions(can_send_messages=False),
            until_date=until_date
        )
        mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
        await update.message.reply_text(
            f"تم تقييد {mention}\nالمدة: {time_text}",
            parse_mode=ParseMode.HTML
        )
    except TelegramError as e:
        await update.message.reply_text(f"فشل: {str(e)[:100]}")

async def unrestrict_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("الرد على العضو")
        return
    try:
        perms = ChatPermissions(can_send_messages=True)
        try:
            perms = ChatPermissions(
                can_send_messages=True, can_send_media_messages=True,
                can_send_other_messages=True, can_add_web_page_previews=True
            )
        except TypeError:
            pass
        await context.bot.restrict_chat_member(update.effective_chat.id, target.id, perms)
        mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
        await update.message.reply_text(f"تم رفع القيود عن {mention}", parse_mode=ParseMode.HTML)
    except TelegramError as e:
        await update.message.reply_text(f"فشل: {str(e)[:100]}")

async def kick_bots(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    admins = await context.bot.get_chat_administrators(update.effective_chat.id)
    count = 0
    for admin in admins:
        if admin.user.is_bot and admin.user.id != context.bot.id:
            try:
                await context.bot.ban_chat_member(update.effective_chat.id, admin.user.id)
                count += 1
            except:
                pass
    await update.message.reply_text(f"✅ تم طرد {count} بوت")

async def kick_deleted(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    await update.message.reply_text("⚠️ هذه الخاصية محدودة بسبب قيود تيليغرام API")

# ======================[ المسح ]======================
async def clear_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    deleted = 0
    msg_id = update.message.message_id
    for i in range(1, 11):
        try:
            await context.bot.delete_message(update.effective_chat.id, msg_id - i)
            deleted += 1
        except:
            pass
    try:
        await context.bot.delete_message(update.effective_chat.id, msg_id)
    except:
        pass
    sent = await update.effective_chat.send_message(f"✅ تم مسح {deleted} رسالة")
    await asyncio.sleep(3)
    try:
        await sent.delete()
    except:
        pass

async def clear_reply_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    if not update.message.reply_to_message:
        await update.message.reply_text("⚠️ الرد على الرسالة")
        return
    try:
        await context.bot.delete_message(update.effective_chat.id, update.message.reply_to_message.message_id)
        await context.bot.delete_message(update.effective_chat.id, update.message.message_id)
    except:
        await update.message.reply_text("❌ فشل المسح")

async def clear_num(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    if not context.args:
        await update.message.reply_text("⚠️ استخدم: مسح [العدد]")
        return
    try:
        num = min(int(context.args[0]), 200)
        msg_id = update.message.message_id
        deleted = 0
        for i in range(1, num + 1):
            try:
                await context.bot.delete_message(update.effective_chat.id, msg_id - i)
                deleted += 1
            except:
                pass
        try:
            await context.bot.delete_message(update.effective_chat.id, msg_id)
        except:
            pass
        sent = await update.effective_chat.send_message(f"✅ تم مسح {deleted} رسالة")
        await asyncio.sleep(3)
        try:
            await sent.delete()
        except:
            pass
    except ValueError:
        await update.message.reply_text("⚠️ أدخل رقماً صحيحاً")

async def clear_by_role(update, context, role_types, name):
    if not await can_manage(update, context):
        return
    rows = get_all_roles(update.effective_chat.id)
    count = 0
    for user_id, role in rows:
        if role in role_types:
            remove_role(update.effective_chat.id, user_id)
            count += 1
    await update.message.reply_text(f"✅ تم مسح {count} من {name}")

async def clear_creators(update, context): await clear_by_role(update, context, ["منشئ"], "المنشئين")
async def clear_admins(update, context): await clear_by_role(update, context, ["مدير", "ادمن"], "المدراء")
async def clear_owners(update, context): await clear_by_role(update, context, ["مالك اساسي", "مالك"], "المالكين")
async def clear_vips(update, context): await clear_by_role(update, context, ["مميز"], "المميزين")

async def clear_banned(update, context):
    if not await can_manage(update, context):
        return
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("DELETE FROM banned WHERE chat_id=? AND type='ban'", (update.effective_chat.id,))
    conn.commit()
    conn.close()
    await update.message.reply_text("✅ تم مسح قائمة المحظورين")

async def clear_muted(update, context):
    if not await can_manage(update, context):
        return
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("DELETE FROM banned WHERE chat_id=? AND type='mute'", (update.effective_chat.id,))
    conn.commit()
    conn.close()
    await update.message.reply_text("✅ تم مسح قائمة المكتومين")

async def clear_welcome_cmd(update, context):
    if not await can_manage(update, context):
        return
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("UPDATE welcome SET welcome_text=NULL, rules_text=NULL WHERE chat_id=?", (update.effective_chat.id,))
    conn.commit()
    conn.close()
    await update.message.reply_text("✅ تم مسح رسالة الترحيب")

async def clear_replies_cmd(update, context):
    if not await can_manage(update, context):
        return
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("DELETE FROM replies WHERE chat_id=?", (update.effective_chat.id,))
    conn.commit()
    conn.close()
    await update.message.reply_text("✅ تم مسح جميع الردود التلقائية")

async def clear_link_cmd(update, context):
    if not await can_manage(update, context):
        return
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("UPDATE welcome SET link=NULL WHERE chat_id=?", (update.effective_chat.id,))
    conn.commit()
    conn.close()
    await update.message.reply_text("✅ تم مسح الرابط")

# ======================[ ترحيب وقوانين ]======================
async def set_welcome_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    if not context.args:
        await update.message.reply_text("⚠️ استخدم: ترحيب [النص]\nيمكن استخدام {name} و {chat}")
        return
    text = " ".join(context.args)
    set_welcome(update.effective_chat.id, welcome_text=text)
    await update.message.reply_text("✅ تم تعيين رسالة الترحيب")

async def set_rules_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    if not context.args:
        await update.message.reply_text("⚠️ استخدم: قوانين [النص]")
        return
    text = " ".join(context.args)
    set_welcome(update.effective_chat.id, rules_text=text)
    await update.message.reply_text("✅ تم تعيين القوانين")

async def show_rules_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _, rules_text, _ = get_welcome(update.effective_chat.id)
    if rules_text:
        await update.message.reply_text(f"📋 قوانين المجموعة:\n━━━━━━━━━━━\n{rules_text}")
    else:
        await update.message.reply_text("⚠️ لم يتم تعيين قوانين بعد")

async def set_link_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    if not context.args:
        await update.message.reply_text("⚠️ استخدم: رابط [الرابط]")
        return
    link = context.args[0]
    set_welcome(update.effective_chat.id, link=link)
    await update.message.reply_text("✅ تم تعيين رابط المجموعة")

# ======================[ التفعيل والتعطيل ]======================
async def toggle_setting(update: Update, context: ContextTypes.DEFAULT_TYPE, setting_name: str, display_name: str):
    if not await can_manage(update, context):
        return
    current = get_setting(update.effective_chat.id, setting_name)
    new_status = not current
    set_setting(update.effective_chat.id, setting_name, new_status)
    status_text = "✅ تم التفعيل" if new_status else "❌ تم التعطيل"
    await update.message.reply_text(f"{status_text} | {display_name}")

async def toggle_fun(update, context): await toggle_setting(update, context, "fun", "التسلية")
async def toggle_dhikr(update, context): await toggle_setting(update, context, "dhikr", "الأذكار")
async def toggle_id(update, context): await toggle_setting(update, context, "id", "الآيدي")
async def toggle_welcome_cmd(update, context): await toggle_setting(update, context, "welcome", "الترحيب")
async def toggle_protection(update, context): await toggle_setting(update, context, "protection", "الحماية")
async def toggle_replies(update, context): await toggle_setting(update, context, "replies", "الردود")
async def toggle_download(update, context): await toggle_setting(update, context, "download", "التحميل")
async def toggle_marriage(update, context): await toggle_setting(update, context, "marriage", "الزواج")
async def toggle_quotes(update, context): await toggle_setting(update, context, "quotes", "الاقتباسات")

# ======================[ القفل والفتح ]======================
LOCK_TYPES = [
    "الروابط", "الصور", "الفيديو", "المتحركه", "الملصقات",
    "الدردشه", "البوتات", "التكرار", "التوجيه", "الانلاين",
    "الجهات", "الكتابه", "السب", "التاك",
    "الاباحي", "المعرفات", "الكلايش", "الانجليزية"
]

# كلمات الكلايش الشائعة
KLAYSH_WORDS = [
    "صباح الخير", "مساء الخير", "صباح النور", "مساء النور",
    "طيب", "اوك", "ماشي", "تمام", "ههههه", "😂😂😂",
]

# كلمات السب (أضف ما تريد)
BAD_WORDS = ["كلمة1", "كلمة2"]

# كلمات المعرفات/اليوزرات
def has_usernames(text: str) -> bool:
    return bool(re.findall(r"@[a-zA-Z0-9_]{3,}", text))

def is_english_heavy(text: str) -> bool:
    """لو النص أكثر من 70% إنجليزي"""
    if not text:
        return False
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    english = sum(1 for c in letters if ord(c) < 128)
    return english / len(letters) > 0.7

def is_klaysh(text: str) -> bool:
    text_lower = text.lower()
    return any(w in text_lower for w in KLAYSH_WORDS)

async def lock_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    raw = (update.message.text or "").strip()
    arg = raw[len("قفل"):].strip()

    # استخرج نوع القفل ووضع الصور
    if arg.endswith(" بالصور"):
        lock_type  = arg[:-len(" بالصور")].strip()
        mode       = "photo"
    elif arg.endswith(" بالكل"):
        lock_type  = arg[:-len(" بالكل")].strip()
        mode       = "all"
    else:
        lock_type  = arg
        mode       = "text"

    all_valid = LOCK_TYPES + SENSITIVE_TYPES
    if not lock_type:
        await update.message.reply_text(
            "استخدم:\n"
            "• قفل [نوع]              ← نص فقط\n"
            "• قفل [نوع] بالصور       ← صور فقط\n"
            "• قفل [نوع] بالكل        ← نص + صور\n\n"
            "أنواع: " + " | ".join(all_valid)
        )
        return
    if lock_type not in all_valid:
        await update.message.reply_text("⚠️ نوع غير معروف\nأنواع: " + " | ".join(all_valid))
        return

    chat_id   = update.effective_chat.id
    user_name = update.effective_user.first_name

    # تطبيق القفل حسب الوضع
    if mode in ("text", "all"):
        if lock_type in SENSITIVE_TYPES:
            set_sensitive_lock(chat_id, lock_type, True)
        else:
            set_lock(chat_id, lock_type, True)

    if mode in ("photo", "all"):
        set_photo_lock(chat_id, lock_type, True)

    mode_ar = {"text": "نص", "photo": "صور", "all": "نص + صور"}[mode]
    await update.message.reply_text(
        f"• تم قفل {lock_type} ({mode_ar})\n"
        f"• بواسطة {user_name}"
    )

async def unlock_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    raw = (update.message.text or "").strip()
    arg = raw[len("فتح"):].strip()

    if arg.endswith(" بالصور"):
        lock_type = arg[:-len(" بالصور")].strip()
        mode      = "photo"
    elif arg.endswith(" بالكل"):
        lock_type = arg[:-len(" بالكل")].strip()
        mode      = "all"
    else:
        lock_type = arg
        mode      = "text"

    all_valid = LOCK_TYPES + SENSITIVE_TYPES
    if not lock_type:
        await update.message.reply_text("استخدم: فتح [نوع] / فتح [نوع] بالصور / فتح [نوع] بالكل")
        return
    if lock_type not in all_valid:
        await update.message.reply_text("⚠️ نوع غير معروف")
        return

    chat_id   = update.effective_chat.id
    user_name = update.effective_user.first_name

    if mode in ("text", "all"):
        if lock_type in SENSITIVE_TYPES:
            set_sensitive_lock(chat_id, lock_type, False)
        else:
            set_lock(chat_id, lock_type, False)

    if mode in ("photo", "all"):
        set_photo_lock(chat_id, lock_type, False)

    mode_ar = {"text": "نص", "photo": "صور", "all": "نص + صور"}[mode]
    await update.message.reply_text(
        f"• تم فتح {lock_type} ({mode_ar})\n"
        f"• بواسطة {user_name}"
    )

async def lock_all(update, context):
    if not await can_manage(update, context):
        return
    for lt in LOCK_TYPES:
        set_lock(update.effective_chat.id, lt, True)
    await update.message.reply_text("🔒 تم قفل كل شيء")

async def unlock_all(update, context):
    if not await can_manage(update, context):
        return
    for lt in LOCK_TYPES:
        set_lock(update.effective_chat.id, lt, False)
    await update.message.reply_text("🔓 تم فتح كل شيء")

async def show_locks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    text = "🔐 حالة الأقفال:\n━━━━━━━━━━━\n"
    for lt in LOCK_TYPES:
        status = "🔒" if is_locked(chat_id, lt) else "🔓"
        text += f"{status} {lt}\n"
    await update.message.reply_text(text)

# ======================[ فلترة الرسائل ]======================
async def filter_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    text = update.message.text or update.message.caption or ""

    # الخاص - AI
    if update.effective_chat.type == "private":
        # زخرفة في انتظار الاسم
        if context.user_data.get("awaiting_deco"):
            context.user_data.pop("awaiting_deco")
            name = text.strip()
            msg = build_deco_message(name)
            kb = []
            row = []
            for i in range(1, 16):
                row.append({"text": f"{i}", "callback_data": f"deco_copy_{i}_{name[:20]}", "style": "primary"})
                if len(row) == 5:
                    kb.append(row)
                    row = []
            if row:
                kb.append(row)
            await _send_msg(context.bot, update.effective_chat.id, msg, kb)
            return
        # إدخال انتظار
        if await awaiting_input_handler(update, context):
            return
        # AI ذكي في الخاص
        await handle_private_ai(update, context)
        return

    # معالجة الإدخال المنتظر في المجموعات
    if await awaiting_input_handler(update, context):
        return

    # فحص الزخرفة التلقائية في المجموعات
    if text.strip() == "زخرفة":
        context.user_data["awaiting_deco"] = True
        await update.message.reply_text("• أرسل اسمك لزخرفته")
        return

    if await is_admin_or_higher(update, context, user_id):
        await smart_replies(update, context)
        return

    # فحص الصور الحساسة بـ Sightengine
    if await check_photo_sensitive(update, context):
        return

    # فحص المحتوى الحساس
    if await check_sensitive_content(update, context):
        return

    if is_locked(chat_id, "الروابط"):
        if re.search(r'https?://|t\.me/|www\.', text, re.IGNORECASE):
            await update.message.delete()
            uid = update.effective_user.id
            m = f'<a href="tg://user?id={uid}">{decorate_name(update.effective_user.first_name)}</a>'
            await update.effective_chat.send_message(f"{m} الروابط ممنوعة", parse_mode=ParseMode.HTML)
            return

    if is_locked(chat_id, "التاك"):
        if text.count('@') > 2:
            await update.message.delete()
            return

    if is_locked(chat_id, "البوتات") and update.message.via_bot:
        await update.message.delete()
        return

    if is_locked(chat_id, "الجهات") and update.message.contact:
        await update.message.delete()
        return

    if is_locked(chat_id, "الملصقات") and update.message.sticker:
        await update.message.delete()
        return

    if is_locked(chat_id, "الصور") and update.message.photo:
        await update.message.delete()
        return

    if is_locked(chat_id, "الفيديو") and update.message.video:
        await update.message.delete()
        return

    if is_locked(chat_id, "المتحركه") and update.message.animation:
        await update.message.delete()
        return

    if is_locked(chat_id, "التوجيه") and update.message.forward_date:
        await update.message.delete()
        return

    # فحص الاباحي (كلمات + صور بالغة)
    if is_locked(chat_id, "الاباحي") and text:
        porn_words = ["سكس", "xxx", "اباحي", "جنس", "عاري", "porn", "sex"]
        if any(w in text.lower() for w in porn_words):
            await update.message.delete()
            uid = update.effective_user.id
            m = f'<a href="tg://user?id={uid}">{decorate_name(update.effective_user.first_name)}</a>'
            await update.effective_chat.send_message(f"{m} المحتوى الاباحي ممنوع", parse_mode=ParseMode.HTML)
            return

    # فحص المعرفات/اليوزرات
    if is_locked(chat_id, "المعرفات") and text:
        if has_usernames(text):
            await update.message.delete()
            uid = update.effective_user.id
            m = f'<a href="tg://user?id={uid}">{decorate_name(update.effective_user.first_name)}</a>'
            await update.effective_chat.send_message(f"{m} المعرفات ممنوعة", parse_mode=ParseMode.HTML)
            return

    # فحص الكلايش
    if is_locked(chat_id, "الكلايش") and text:
        if is_klaysh(text):
            await update.message.delete()
            return

    # فحص الإنجليزية
    if is_locked(chat_id, "الانجليزية") and text:
        if is_english_heavy(text):
            await update.message.delete()
            uid = update.effective_user.id
            m = f'<a href="tg://user?id={uid}">{decorate_name(update.effective_user.first_name)}</a>'
            await update.effective_chat.send_message(f"{m} اللغة الانجليزية ممنوعة", parse_mode=ParseMode.HTML)
            return

    # حذف رسائل المكتومين (كتم حقيقي)
    if is_banned(chat_id, user_id, "mute"):
        try:
            await update.message.delete()
        except:
            pass
        return

    # الردود الذكية
    await smart_replies(update, context)

    # الردود التلقائية
    if get_setting(chat_id, "replies") and text:
        replies = get_replies(chat_id)
        for keyword, reply_text, reply_type, reply_data in replies:
            if keyword.lower() in text.lower():
                if reply_type == 'text':
                    await update.message.reply_text(reply_text)
                elif reply_type == 'multi':
                    options = json.loads(reply_text)
                    await update.message.reply_text(random.choice(options))
                elif reply_type == 'inline':
                    data = json.loads(reply_text)
                    kb = [[{"text": data["text"], "url": data["url"]}]]
                    await _send_msg(context.bot, update.effective_chat.id, "اضغط هنا:", kb)
                break

async def filter_media_restrict(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    if await is_admin_or_higher(update, context, user_id):
        return

    # فحص الصور الحساسة بـ Sightengine أولاً
    if await check_photo_sensitive(update, context):
        return

    restrict_until = datetime.now() + timedelta(minutes=10)

    async def restrict_and_delete(lock_type):
        try:
            await context.bot.restrict_chat_member(
                chat_id, user_id,
                ChatPermissions(can_send_messages=False),
                until_date=restrict_until
            )
            await update.message.delete()
            m = f'<a href="tg://user?id={user_id}">{decorate_name(update.effective_user.first_name)}</a>'
            await update.effective_chat.send_message(
                f"تم تقييد {m} بسبب مخالفة قفل الوسائط",
                parse_mode=ParseMode.HTML
            )
        except:
            pass

    if update.message.photo and is_restrict_locked(chat_id, "الصور"):
        await restrict_and_delete("الصور")
    elif update.message.video and is_restrict_locked(chat_id, "الفيديو"):
        await restrict_and_delete("الفيديو")
    elif update.message.animation and is_restrict_locked(chat_id, "المتحركه"):
        await restrict_and_delete("المتحركه")

# ======================[ المحتوى الحساس ]======================
async def sensitive_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """لوحة تحكم المحتوى الحساس - للمالك فقط"""
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    role = get_role(chat_id, user_id)
    if user_id != OWNER_ID and role not in ["مالك اساسي", "مالك"]:
        await update.message.reply_text("⛔ هذا الأمر للمالك فقط")
        return
    await _send_sensitive_panel(update, context, chat_id)

async def _send_sensitive_panel(update_or_query, context, chat_id, edit=False):
    max_warns, restrict_min = get_sensitive_settings(chat_id)

    def make_row(types_slice):
        row = []
        for st in types_slice:
            locked = is_sensitive_locked(chat_id, st)
            row.append({
                "text":          ("🔒 " if locked else "🔓 ") + st,
                "callback_data": f"sens_toggle_{st}",
                "style":         "danger" if locked else "success",
            })
        return row

    keyboard = []
    for i in range(0, len(SENSITIVE_TYPES), 2):
        keyboard.append(make_row(SENSITIVE_TYPES[i:i+2]))
    keyboard.append([
        {"text": f"الإنذارات: {max_warns}", "callback_data": "sens_set_warns", "style": "primary"},
        {"text": f"التقييد: {restrict_min}د", "callback_data": "sens_set_time",  "style": "primary"},
    ])
    keyboard.append([
        {"text": "🔒 قفل الكل",  "callback_data": "sens_lock_all",   "style": "danger"},
        {"text": "🔓 فتح الكل",  "callback_data": "sens_unlock_all", "style": "success"},
    ])
    keyboard.append([
        {"text": "استثناء وسيلة (بالرد)", "callback_data": "sens_whitelist", "style": "primary"}
    ])

    text = (
        "🛡️ لوحة المحتوى الحساس\n"
        "━━━━━━━━━━━━━━━━\n"
        "اضغط على النوع لقفله أو فتحه\n"
        f"• الإنذارات قبل التقييد: {max_warns}\n"
        f"• مدة التقييد: {restrict_min} دقيقة\n"
        "━━━━━━━━━━━━━━━━"
    )

    if edit:
        await _edit_styled_message(
            context.bot,
            update_or_query.message.chat_id,
            update_or_query.message.message_id,
            text, keyboard
        )
    else:
        msg = update_or_query.message if hasattr(update_or_query, 'message') else update_or_query
        await _send_styled_message(context.bot, msg.chat_id, text, keyboard)


async def sensitive_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    user_id = query.from_user.id
    role = get_role(chat_id, user_id)
    if user_id != OWNER_ID and role not in ["مالك اساسي", "مالك"]:
        await query.answer("⛔ للمالك فقط", show_alert=True)
        return
    data = query.data

    if data.startswith("sens_toggle_"):
        st = data.replace("sens_toggle_", "")
        current = is_sensitive_locked(chat_id, st)
        set_sensitive_lock(chat_id, st, not current)
        await _send_sensitive_panel(query, context, chat_id, edit=True)

    elif data == "sens_lock_all":
        for st in SENSITIVE_TYPES:
            set_sensitive_lock(chat_id, st, True)
        await _send_sensitive_panel(query, context, chat_id, edit=True)

    elif data == "sens_unlock_all":
        for st in SENSITIVE_TYPES:
            set_sensitive_lock(chat_id, st, False)
        await _send_sensitive_panel(query, context, chat_id, edit=True)

    elif data == "sens_set_warns":
        context.user_data["awaiting"] = ("sensitive_warns", chat_id)
        await query.message.reply_text(
            "• الآن أرسل عدد الإنذارات للمحتوى الحساس\n"
            "- ملاحظة يجب أن يكون العدد بين 1 و10"
        )

    elif data == "sens_set_time":
        context.user_data["awaiting"] = ("sensitive_time", chat_id)
        await query.message.reply_text(
            "• الآن أرسل مدة التقييد بالدقائق\n"
            "- مثال: 30 أو 60 أو 120"
        )

    elif data == "sens_whitelist":
        await query.message.reply_text("• رد على الرسالة التي تريد استثناءها من المحتوى الحساس بـ: استثناء حساس")

async def check_sensitive_content(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """يفحص المحتوى الحساس ويعطي إنذار لو لزم - يرجع True لو تم حذف الرسالة"""
    if not update.message:
        return False
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    if await is_admin_or_higher(update, context, user_id):
        return False
    # فحص الـ whitelist
    if update.message.message_id and is_whitelisted(chat_id, update.message.message_id):
        return False
    text = update.message.text or update.message.caption or ""
    if not text:
        return False
    for stype in SENSITIVE_TYPES:
        if not is_sensitive_locked(chat_id, stype):
            continue
        keywords = SENSITIVE_KEYWORDS.get(stype, [])
        if any(kw.lower() in text.lower() for kw in keywords):
            # حذف الرسالة وإصدار إنذار
            try:
                await update.message.delete()
            except:
                pass
            max_warns, restrict_min = get_sensitive_settings(chat_id)
            warn_count = add_sensitive_warn(chat_id, user_id)
            name = update.effective_user.first_name
            mention = f'<a href="tg://user?id={user_id}">{decorate_name(name)}</a>'
            if warn_count >= max_warns:
                until = datetime.now() + timedelta(minutes=restrict_min)
                try:
                    await context.bot.restrict_chat_member(
                        chat_id, user_id,
                        ChatPermissions(can_send_messages=False),
                        until_date=until
                    )
                    clear_sensitive_warns(chat_id, user_id)
                    await update.effective_chat.send_message(
                        f"تم تقييد {mention} بسبب محتوى ممنوع ({stype})\n"
                        f"المدة: {restrict_min} دقيقة",
                        parse_mode=ParseMode.HTML
                    )
                except:
                    pass
            else:
                await update.effective_chat.send_message(
                    f"تحذير لـ {mention}\n"
                    f"السبب: {stype}\n"
                    f"الانذار: {warn_count}/{max_warns}",
                    parse_mode=ParseMode.HTML
                )
            return True
    return False

async def sensitive_whitelist_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """استثناء حساس - بالرد على رسالة"""
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    role = get_role(chat_id, user_id)
    if user_id != OWNER_ID and role not in ["مالك اساسي", "مالك"]:
        await update.message.reply_text("⛔ للمالك فقط")
        return
    if not update.message.reply_to_message:
        await update.message.reply_text("⚠️ الرد على الرسالة التي تريد استثناءها")
        return
    add_sensitive_whitelist(chat_id, update.message.reply_to_message.message_id)
    await update.message.reply_text("✅ تم استثناء الرسالة من فلتر المحتوى الحساس")

# ======================[ قسم التنظيف ]======================
async def clean_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """لوحة تحكم التنظيف"""
    chat_id = update.effective_chat.id
    if not await can_manage(update, context):
        return
    await _send_clean_panel(update.message, context, chat_id)

async def _send_clean_panel(msg_or_query, context, chat_id, edit=False):
    s = get_clean_settings(chat_id)

    def fmt_time(sec):
        if sec < 60: return f"{sec} ث"
        elif sec < 3600: return f"{sec//60} د"
        else: return f"{sec//3600} س"

    def tbtn(label, val, cb):
        return {"text": label, "callback_data": cb, "style": "success" if val else "danger"}

    keyboard = [
        [
            tbtn(f"الفيديوهات {'✓' if s['videos'] else '✖'}", s['videos'], "cl_toggle_videos"),
            tbtn(f"بصمات الفديو {'✓' if s['fingerprints'] else '✖'}", s['fingerprints'], "cl_toggle_fingerprints"),
        ],
        [
            tbtn(f"الجيفات {'✓' if s['gifs'] else '✖'}", s['gifs'], "cl_toggle_gifs"),
            tbtn(f"الصور {'✓' if s['photos'] else '✖'}", s['photos'], "cl_toggle_photos"),
        ],
        [
            tbtn(f"الملصقات المميزة {'✓' if s['vstickers'] else '✖'}", s['vstickers'], "cl_toggle_vstickers"),
            tbtn(f"الملصقات {'✓' if s['stickers'] else '✖'}", s['stickers'], "cl_toggle_stickers"),
        ],
        [
            tbtn(f"الأغاني {'✓' if s['songs'] else '✖'}", s['songs'], "cl_toggle_songs"),
            tbtn(f"الفويسات {'✓' if s['voices'] else '✖'}", s['voices'], "cl_toggle_voices"),
        ],
        [
            tbtn(f"المواقع {'✓' if s['locations'] else '✖'}", s['locations'], "cl_toggle_locations"),
            tbtn(f"الجهات {'✓' if s['contacts'] else '✖'}", s['contacts'], "cl_toggle_contacts"),
        ],
        [
            tbtn(f"الملفات {'✓' if s['files'] else '✖'}", s['files'], "cl_toggle_files"),
            tbtn(f"الروابط {'✓' if s['links'] else '✖'}", s['links'], "cl_toggle_links"),
        ],
        [
            tbtn(f"اليوزرات {'✓' if s['usernames'] else '✖'}", s['usernames'], "cl_toggle_usernames"),
            tbtn(f"الرسائل المعدلة {'✓' if s['edited'] else '✖'}", s['edited'], "cl_toggle_edited"),
        ],
        [tbtn(f"للقنوات {'✓' if s['clean_channels'] else '✖'}", s['clean_channels'], "cl_toggle_clean_channels")],
        [{"text": f"وقت التنظيف: {fmt_time(s['clean_seconds'])}", "callback_data": "cl_set_time",  "style": "primary"}],
        [{"text": f"عدد التنظيف: {s['clean_count']}",             "callback_data": "cl_set_count", "style": "primary"}],
        [
            tbtn(f"التنظيف التلقائي {'✓' if s['auto_clean'] else '✖'}", s['auto_clean'], "cl_toggle_auto"),
            tbtn(f"التنظيف الذكي {'✓' if s['smart_clean'] else '✖'}", s['smart_clean'], "cl_toggle_smart"),
        ],
    ]

    text = (
        f"• أهلاً بك عزيزي في قسم التنظيف لقروبك\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"• التنظيف التلقائي ({'✓' if s['auto_clean'] else '✖'})\n"
        f"• التنظيف الذكي ({'✓' if s['smart_clean'] else '✖'})\n"
        f"• التنظيف للقنوات ({'✓' if s['clean_channels'] else '✖'})\n\n"
        f"- تستطيع مسح اي نوع بأمر ↤︎ مسح + اسم النوع\n"
        f"- تستطيع استثناء شخص أو قناة ↤︎ رفع استثناء\n"
        f"- تستطيع استثناء رسالة ↤︎ استثناء تنظيف (بالرد)"
    )

    if edit:
        await _edit_styled_message(
            context.bot,
            msg_or_query.message.chat_id,
            msg_or_query.message.message_id,
            text, keyboard
        )
    else:
        chat = msg_or_query.chat_id if hasattr(msg_or_query, 'chat_id') else msg_or_query.chat.id
        await _send_styled_message(context.bot, chat, text, keyboard)

async def clean_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    user_id = query.from_user.id
    if not await is_admin_or_higher(update, context, user_id):
        await query.answer("⛔ للمشرفين فقط", show_alert=True)
        return
    data = query.data

    if data.startswith("cl_toggle_"):
        key = data.replace("cl_toggle_", "")
        s = get_clean_settings(chat_id)
        new_val = 0 if s.get(key, 1) else 1
        save_clean_settings(chat_id, **{key: new_val})
        await _send_clean_panel(query, context, chat_id, edit=True)

    elif data == "cl_set_time":
        context.user_data["awaiting"] = ("clean_time", chat_id)
        await query.message.reply_text(
            "• الآن أرسل وقت التنظيف اذا تم تجاوزه سيقوم بتنظيف الوسائط كاملاً\n\n"
            "• بذلك الشكل:\n"
            "- 10 ثواني\n"
            "- 2 دقائق\n"
            "- 2 ساعات\n\n"
            "- ملاحظة يجب أن يكون العدد أقل من 5 ساعات وأكثر من 5 ثواني"
        )

    elif data == "cl_set_count":
        context.user_data["awaiting"] = ("clean_count", chat_id)
        await query.message.reply_text(
            "• الآن أرسل عدد التنظيف اذا تجاوزته الوسائط سيقوم بتنظيفها كاملاً\n\n"
            "- ملاحظة يجب أن يكون العدد أقل من 100 وأكثر من 2"
        )

# معالج إدخال المستخدم للقيم المنتظرة
async def awaiting_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("awaiting"):
        return False
    awaiting_type, target_chat = context.user_data["awaiting"]
    text = update.message.text.strip()

    if awaiting_type == "clean_time":
        seconds, display = parse_duration_arabic(text)
        if seconds is None or seconds < 5 or seconds > 18000:
            await update.message.reply_text("⚠️ يجب أن يكون الوقت أكثر من 5 ثواني وأقل من 5 ساعات")
        else:
            save_clean_settings(target_chat, clean_seconds=seconds)
            await update.message.reply_text(f"✅ تم تعيين وقت التنظيف: {display}")
        context.user_data.pop("awaiting")
        return True

    elif awaiting_type == "clean_count":
        try:
            n = int(text)
            if n < 2 or n > 100:
                await update.message.reply_text("⚠️ يجب أن يكون العدد بين 2 و100")
            else:
                save_clean_settings(target_chat, clean_count=n)
                await update.message.reply_text(f"✅ تم تعيين عدد التنظيف: {n}")
        except:
            await update.message.reply_text("⚠️ أرسل رقماً صحيحاً")
        context.user_data.pop("awaiting")
        return True

    elif awaiting_type == "sensitive_warns":
        try:
            n = int(text)
            if n < 1 or n > 10:
                await update.message.reply_text("⚠️ يجب أن يكون العدد بين 1 و10")
            else:
                set_sensitive_settings(target_chat, max_warns=n)
                await update.message.reply_text(f"✅ تم تعيين عدد الإنذارات: {n}")
        except:
            await update.message.reply_text("⚠️ أرسل رقماً صحيحاً")
        context.user_data.pop("awaiting")
        return True

    elif awaiting_type == "sensitive_time":
        try:
            n = int(text)
            if n < 1:
                await update.message.reply_text("⚠️ يجب أن يكون الوقت موجباً")
            else:
                set_sensitive_settings(target_chat, restrict_minutes=n)
                await update.message.reply_text(f"✅ تم تعيين مدة التقييد: {n} دقيقة")
        except:
            await update.message.reply_text("⚠️ أرسل رقماً بالدقائق")
        context.user_data.pop("awaiting")
        return True

    return False

# ======================[ Sightengine - فحص الصور ]======================
SIGHTENGINE_USER   = "953505437"
SIGHTENGINE_SECRET = "PzaB6TgW6kvCZqjRGvszmWVaunWjkPXj"

# الأقفال اللي بتشتغل على الصور + نماذج Sightengine المقابلة
PHOTO_LOCK_MODELS = {
    "الاباحي":  "nudity-2.0",
    "الدموي":   "gore",
    "المخدرات": "recreational_drug",
    "الاسلحه":  "weapon",
    "العنف":    "violence",
}

async def scan_photo_sightengine(file_url: str, models: str) -> dict:
    """يرسل الصورة لـ Sightengine ويرجع النتيجة"""
    try:
        params = {
            "url":        file_url,
            "models":     models,
            "api_user":   SIGHTENGINE_USER,
            "api_secret": SIGHTENGINE_SECRET,
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://api.sightengine.com/1.0/check.json",
                params=params,
                timeout=aiohttp.ClientTimeout(total=15)
            ) as resp:
                if resp.status == 200:
                    return await resp.json()
    except:
        pass
    return {}

async def check_photo_sensitive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """يفحص الصورة المرسلة ضد كل الأقفال الشغالة - يرجع True لو اتحذفت"""
    if not SIGHTENGINE_USER or not SIGHTENGINE_SECRET:
        return False
    if not update.message or not update.message.photo:
        return False
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    if await is_admin_or_higher(update, context, user_id):
        return False

    # جمّع النماذج المطلوبة بس اللي photo_locks شغالة
    needed_models = []
    for lock_type, model in PHOTO_LOCK_MODELS.items():
        if is_photo_locked(chat_id, lock_type):
            if model not in needed_models:
                needed_models.append(model)

    if not needed_models:
        return False

    # جلب رابط الصورة من تيليجرام
    try:
        photo = update.message.photo[-1]
        f     = await context.bot.get_file(photo.file_id)
        url   = f.file_path
    except:
        return False

    result = await scan_photo_sightengine(url, ",".join(needed_models))
    if not result:
        return False

    violated = None

    if is_photo_locked(chat_id, "الاباحي"):
        nudity = result.get("nudity", {})
        score  = max(nudity.get("sexual_activity", 0), nudity.get("sexual_display", 0), nudity.get("erotica", 0))
        if score > 0.65:
            violated = "الاباحي"

    if not violated and is_photo_locked(chat_id, "الدموي"):
        if result.get("gore", {}).get("prob", 0) > 0.65:
            violated = "الدموي"

    if not violated and is_photo_locked(chat_id, "المخدرات"):
        if result.get("recreational_drug", {}).get("prob", 0) > 0.65:
            violated = "المخدرات"

    if not violated and is_photo_locked(chat_id, "الاسلحه"):
        if result.get("weapon", {}).get("prob", 0) > 0.65:
            violated = "الاسلحه"

    if not violated and is_photo_locked(chat_id, "العنف"):
        if result.get("violence", {}).get("prob", 0) > 0.65:
            violated = "العنف"

    if violated:
        try:
            await update.message.delete()
        except:
            pass
        user_id = update.effective_user.id
        name = update.effective_user.first_name
        mention = f'<a href="tg://user?id={user_id}">{decorate_name(name)}</a>'
        await update.effective_chat.send_message(
            f"تم حذف صورة {mention}\n"
            f"السبب: {violated}",
            parse_mode=ParseMode.HTML
        )
        return True

    return False

# ======================[ الذكاء الاصطناعي في الخاص ]======================
GEMINI_API_KEY = ""  # اختياري - لو عندك مفتاح Gemini ضعه هنا

async def my_photo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """صورتي / افتاري - يعرض صورة البروفايل"""
    if update.message.reply_to_message:
        target = update.message.reply_to_message.from_user
    else:
        target = update.effective_user
    try:
        photos = await context.bot.get_user_profile_photos(target.id, limit=1)
        if photos.total_count > 0:
            photo = photos.photos[0][-1]
            await update.message.reply_photo(
                photo.file_id,
                caption=f"صورة {target.first_name}"
            )
        else:
            await update.message.reply_text(f"{target.first_name} ليس لديه صورة بروفايل")
    except Exception as e:
        await update.message.reply_text("❌ تعذر جلب الصورة")

async def handle_private_ai(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """يرد على رسائل الخاص بذكاء اصطناعي"""
    if update.effective_chat.type != "private":
        return False
    user_id = update.effective_user.id
    text = update.message.text
    if not text or text.startswith("/"):
        return False

    # تخزين المحادثة
    if user_id not in dm_conversations:
        dm_conversations[user_id] = []
    dm_conversations[user_id].append({"role": "user", "content": text})
    if len(dm_conversations[user_id]) > 20:
        dm_conversations[user_id] = dm_conversations[user_id][-20:]

    typing_msg = await update.message.reply_text("...")

    answer = None

    # لو عنده Gemini استخدمه لوحده
    if GEMINI_API_KEY:
        answer = await _call_gemini_v2(dm_conversations[user_id], text)

    # شغّل Pollinations وFree APIs بالتوازي - الأول يرد يكسب
    if not answer:
        tasks = [
            _call_pollinations(dm_conversations[user_id], text),
            _call_free_apis(text),
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for r in results:
            if r and isinstance(r, str) and len(r) > 3:
                answer = r
                break

    if answer:
        dm_conversations[user_id].append({"role": "assistant", "content": answer})
        await typing_msg.edit_text(answer[:4000])
    else:
        await typing_msg.edit_text("عذراً، الخدمة مشغولة حالياً. حاول بعد قليل")
    return True

async def _call_pollinations(conversation: list, text: str) -> str:
    """Pollinations AI - مجاني تماماً بدون مفتاح"""
    try:
        system = (
            "أنت سكولد، مساعد ذكي وودود يتحدث العربية بطلاقة. "
            "أجب بشكل طبيعي وواقعي ومفصل. كن مفيداً وصادقاً."
        )
        messages = [{"role": "system", "content": system}]
        # أضف آخر 6 رسائل من التاريخ
        for msg in conversation[-6:]:
            messages.append({"role": msg["role"], "content": msg["content"]})

        payload = {
            "model": "openai",
            "messages": messages,
            "seed": random.randint(1, 9999),
            "private": True
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://text.pollinations.ai/openai",
                json=payload,
                timeout=aiohttp.ClientTimeout(total=25),
                headers={"Content-Type": "application/json"}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["choices"][0]["message"]["content"]
    except:
        pass
    return ""

async def _call_gemini_v2(conversation: list, text: str) -> str:
    """Gemini API"""
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"
        contents = []
        for msg in conversation[-10:]:
            role = "user" if msg["role"] == "user" else "model"
            contents.append({"role": role, "parts": [{"text": msg["content"]}]})
        payload = {
            "contents": contents,
            "systemInstruction": {
                "parts": [{"text": "أنت سكولد، مساعد ذكي يتحدث العربية بطلاقة. أجب بشكل طبيعي ومفصل."}]
            }
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["candidates"][0]["content"]["parts"][0]["text"]
    except:
        pass
    return ""

async def _call_free_apis(text: str) -> str:
    """APIs مجانية احتياطية"""
    import urllib.parse
    encoded = urllib.parse.quote(text)
    apis = [
        f"https://api.yanzbotz.live/api/ai/gpt4?text={encoded}",
        f"https://api.siputzx.my.id/api/ai/llama3?text={encoded}",
    ]
    async with aiohttp.ClientSession() as session:
        for url in apis:
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        result = (data.get('result') or data.get('message') or
                                  data.get('answer') or data.get('data') or "")
                        if result and len(str(result)) > 3:
                            return str(result)
            except:
                continue
    return ""
async def warn(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("الرد على الشخص")
        return
    if target.id == OWNER_ID:
        await update.message.reply_text("لا يمكن تحذير المطور")
        return
    reason = " ".join(context.args) if context.args else "لا يوجد سبب"
    count = add_warning(update.effective_chat.id, target.id)
    mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
    if count >= 5:
        try:
            await context.bot.ban_chat_member(update.effective_chat.id, target.id)
            clear_warnings(update.effective_chat.id, target.id)
            await update.message.reply_text(
                f"تم حظر {mention} بعد التحذير الخامس\nالسبب: {reason}",
                parse_mode=ParseMode.HTML
            )
        except TelegramError as e:
            await update.message.reply_text(f"فشل الحظر: {str(e)[:100]}")
    else:
        await update.message.reply_text(
            f"تحذير لـ {mention}\nالسبب: {reason}\nالعدد: {count}/5"
            + ("\nتحذير اخير!" if count == 4 else ""),
            parse_mode=ParseMode.HTML
        )

async def warn_final(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("الرد على الشخص")
        return
    try:
        await context.bot.ban_chat_member(update.effective_chat.id, target.id)
        clear_warnings(update.effective_chat.id, target.id)
        mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
        await update.message.reply_text(f"تم حظر {mention} نهائياً", parse_mode=ParseMode.HTML)
    except TelegramError as e:
        await update.message.reply_text(f"فشل: {str(e)[:100]}")

async def clear_warn_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("الرد على الشخص")
        return
    clear_warnings(update.effective_chat.id, target.id)
    mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
    await update.message.reply_text(f"تم مسح تحذيرات {mention}", parse_mode=ParseMode.HTML)

async def show_warns(update: Update, context: ContextTypes.DEFAULT_TYPE):
    target = await get_target_user(update, context)
    if not target:
        target = update.effective_user
    count = get_warnings(update.effective_chat.id, target.id)
    mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
    await update.message.reply_text(f"تحذيرات {mention}: {count}/5", parse_mode=ParseMode.HTML)

# ======================[ الزواج ]======================
async def marry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_setting(update.effective_chat.id, "marriage"):
        await update.message.reply_text("⚠️ نظام الزواج معطل في هذه المجموعة")
        return
    chat_id = update.effective_chat.id
    user1 = update.effective_user.id
    target = await get_target_user(update, context)
    if not target:
        await update.message.reply_text("⚠️ يجب الرد على الشخص أو كتابة آيديه")
        return
    user2 = target.id
    if user1 == user2:
        await update.message.reply_text("⚠️ لا يمكنك الزواج من نفسك 😅")
        return
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT * FROM marriage WHERE chat_id=? AND (user1=? OR user2=?)", (chat_id, user1, user1))
    if c.fetchone():
        conn.close()
        await update.message.reply_text("⚠️ أنت متزوج بالفعل، طلّق أولاً")
        return
    c.execute("SELECT * FROM marriage WHERE chat_id=? AND (user1=? OR user2=?)", (chat_id, user2, user2))
    if c.fetchone():
        conn.close()
        await update.message.reply_text("⚠️ هذا الشخص متزوج بالفعل")
        return
    c.execute("INSERT INTO marriage VALUES (?,?,?,?)", (chat_id, user1, user2, datetime.now().isoformat()))
    conn.commit()
    conn.close()
    m1 = f'<a href="tg://user?id={user1}">{decorate_name(update.effective_user.first_name)}</a>'
    m2 = f'<a href="tg://user?id={user2}">{decorate_name(target.first_name)}</a>'
    await update.message.reply_text(
        f"💍 تهانينا!\n"
        f"🤵 {m1}\n"
        f"🤍 {m2}\n"
        f"تزوجتما بتاريخ {datetime.now().strftime('%Y-%m-%d')}",
        parse_mode=ParseMode.HTML
    )

async def divorce(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_setting(update.effective_chat.id, "marriage"):
        await update.message.reply_text("⚠️ نظام الزواج معطل")
        return
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT * FROM marriage WHERE chat_id=? AND (user1=? OR user2=?)", (chat_id, user_id, user_id))
    if not c.fetchone():
        conn.close()
        await update.message.reply_text("⚠️ أنت لست متزوجاً")
        return
    c.execute("DELETE FROM marriage WHERE chat_id=? AND (user1=? OR user2=?)", (chat_id, user_id, user_id))
    conn.commit()
    conn.close()
    await update.message.reply_text("💔 تم الطلاق")

async def my_spouse(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT user1, user2 FROM marriage WHERE chat_id=? AND (user1=? OR user2=?)", (chat_id, user_id, user_id))
    row = c.fetchone()
    conn.close()
    if row:
        spouse_id = row[1] if row[0] == user_id else row[0]
        mention = f'<a href="tg://user?id={spouse_id}">{spouse_id}</a>'
        try:
            spouse = await context.bot.get_chat(spouse_id)
            dname = decorate_name(spouse.first_name or str(spouse_id))
            mention = f'<a href="tg://user?id={spouse_id}">{dname}</a>'
        except:
            pass
        await update.message.reply_text(f"💑 زوجك/زوجتك: {mention}", parse_mode=ParseMode.HTML)
    else:
        await update.message.reply_text("⚠️ أنت غير متزوج")

async def marriages_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT user1, user2, date FROM marriage WHERE chat_id=?", (chat_id,))
    rows = c.fetchall()
    conn.close()
    if not rows:
        await update.message.reply_text("لا توجد زيجات في هذه المجموعة")
        return
    text = "💑 قائمة الزيجات:\n━━━━━━━━━━━\n"
    for user1, user2, date in rows:
        m1 = f'<a href="tg://user?id={user1}">{user1}</a>'
        m2 = f'<a href="tg://user?id={user2}">{user2}</a>'
        try:
            u1 = await context.bot.get_chat(user1)
            m1 = f'<a href="tg://user?id={user1}">{decorate_name(u1.first_name or str(user1))}</a>'
        except:
            pass
        try:
            u2 = await context.bot.get_chat(user2)
            m2 = f'<a href="tg://user?id={user2}">{decorate_name(u2.first_name or str(user2))}</a>'
        except:
            pass
        text += f"• {m1} 🤍 {m2}\n"
    await update.message.reply_text(text[:4000], parse_mode=ParseMode.HTML)

# ======================[ التصويت ]======================
async def vote_mute(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_setting(update.effective_chat.id, "vote"):
        await update.message.reply_text("⚠️ نظام التصويت معطل")
        return
    if not update.message.reply_to_message:
        await update.message.reply_text("⚠️ الرد على الشخص")
        return
    target = update.message.reply_to_message.from_user
    if target.id == OWNER_ID:
        await update.message.reply_text("⚠️ لا يمكن التصويت على المطور")
        return
    chat_id = update.effective_chat.id
    end_time = int((datetime.now() + timedelta(minutes=2)).timestamp())
    vote_keyboard = [[
        {"text": "👍 اكتم", "callback_data": f"vote_yes_{target.id}_{update.message.message_id}", "style": "danger"},
        {"text": "👎 لا",   "callback_data": f"vote_no_{target.id}_{update.message.message_id}",  "style": "success"},
    ]]
    token = context.bot.token
    vote_payload = {
        "chat_id": chat_id,
        "text": f"🗳️ تصويت لكتم {target.first_name}\nاضغط للتصويت (دقيقتان)\n👍 0 | 👎 0",
        "reply_markup": {"inline_keyboard": _build_kb(vote_keyboard)},
    }
    async with aiohttp.ClientSession() as session:
        resp = await session.post(f"https://api.telegram.org/bot{token}/sendMessage", json=vote_payload, timeout=aiohttp.ClientTimeout(total=10))
        resp_data = await resp.json()
    msg_id = resp_data.get("result", {}).get("message_id", update.message.message_id)
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO votes VALUES (?,?,?,?,?)",
              (chat_id, msg_id, target.id, json.dumps({"yes": [], "no": []}), end_time))
    conn.commit()
    conn.close()
    context.job_queue.run_once(
        end_vote, 120,
        data={"chat_id": chat_id, "msg_id": msg_id, "target_id": target.id, "target_name": target.first_name},
        name=f"vote_{chat_id}_{msg_id}"
    )

async def vote_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data.split("_")
    vote_type = data[1]
    target_id = int(data[2])
    chat_id = query.message.chat_id
    voter_id = query.from_user.id
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT votes, end_time FROM votes WHERE chat_id=? AND message_id=?", (chat_id, query.message.message_id))
    row = c.fetchone()
    if not row:
        conn.close()
        await query.answer("انتهى التصويت", show_alert=True)
        return
    votes = json.loads(row[0])
    end_time = row[1]
    if int(datetime.now().timestamp()) > end_time:
        conn.close()
        await query.answer("انتهى وقت التصويت", show_alert=True)
        return
    if voter_id in votes["yes"]:
        votes["yes"].remove(voter_id)
    if voter_id in votes["no"]:
        votes["no"].remove(voter_id)
    votes[vote_type].append(voter_id)
    c.execute("UPDATE votes SET votes=? WHERE chat_id=? AND message_id=?",
              (json.dumps(votes), chat_id, query.message.message_id))
    conn.commit()
    conn.close()
    new_vote_kb = [[
        {"text": f"👍 اكتم ({len(votes['yes'])})", "callback_data": f"vote_yes_{target_id}_{data[3]}", "style": "danger"},
        {"text": f"👎 لا ({len(votes['no'])})",    "callback_data": f"vote_no_{target_id}_{data[3]}",  "style": "success"},
    ]]
    target_name = query.message.text.split("كتم ")[1].split("\n")[0]
    await _edit_msg(
        context.bot, chat_id, query.message.message_id,
        f"🗳️ تصويت لكتم {target_name}\nاضغط للتصويت\n👍 {len(votes['yes'])} | 👎 {len(votes['no'])}",
        new_vote_kb
    )

async def end_vote(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    data = job.data
    chat_id, msg_id, target_id, target_name = data["chat_id"], data["msg_id"], data["target_id"], data["target_name"]
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT votes FROM votes WHERE chat_id=? AND message_id=?", (chat_id, msg_id))
    row = c.fetchone()
    conn.close()
    if not row:
        return
    votes = json.loads(row[0])
    yes_count = len(votes["yes"])
    no_count = len(votes["no"])
    if yes_count > no_count and yes_count >= 3:
        try:
            await context.bot.restrict_chat_member(
                chat_id, target_id,
                ChatPermissions(can_send_messages=False),
                until_date=datetime.now() + timedelta(minutes=10)
            )
            await context.bot.edit_message_text(
                f"✅ تم كتم {target_name}\n👍 {yes_count} | 👎 {no_count}",
                chat_id=chat_id, message_id=msg_id
            )
        except:
            pass
    else:
        try:
            await context.bot.edit_message_text(
                f"❌ لم يتم كتم {target_name}\n👍 {yes_count} | 👎 {no_count}",
                chat_id=chat_id, message_id=msg_id
            )
        except:
            pass

# ======================[ الردود التلقائية ]======================
async def add_reply_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    if not context.args or len(context.args) < 2:
        await update.message.reply_text("استخدم: اضف رد [الكلمة] [الرد]")
        return
    keyword = context.args[0]
    reply_text = " ".join(context.args[1:])
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO replies VALUES (?,?,?,?,?)", (update.effective_chat.id, keyword, reply_text, 'text', None))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"✅ تم إضافة رد لكلمة: {keyword}")

async def add_multireply_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    text = " ".join(context.args)
    parts = text.split("|")
    if len(parts) < 3:
        await update.message.reply_text("استخدم: اضف رد متعدد [الكلمة] | [رد1] | [رد2]")
        return
    keyword = parts[0].strip()
    replies = [r.strip() for r in parts[1:]]
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO replies VALUES (?,?,?,?,?)", (update.effective_chat.id, keyword, json.dumps(replies), 'multi', None))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"✅ تم إضافة {len(replies)} ردود لكلمة: {keyword}")

async def add_inline_reply_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    if not context.args or len(context.args) < 3:
        await update.message.reply_text("استخدم: اضف رد انلاين [الكلمة] [الرابط] [نص الزر]")
        return
    keyword = context.args[0]
    url = context.args[1]
    button_text = " ".join(context.args[2:])
    data = json.dumps({"url": url, "text": button_text})
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO replies VALUES (?,?,?,?,?)", (update.effective_chat.id, keyword, data, 'inline', None))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"✅ تم إضافة رد إنلاين لكلمة: {keyword}")

async def del_reply_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await can_manage(update, context):
        return
    if not context.args:
        await update.message.reply_text("استخدم: احذف رد [الكلمة]")
        return
    keyword = context.args[0]
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("DELETE FROM replies WHERE chat_id=? AND keyword=?", (update.effective_chat.id, keyword))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"✅ تم حذف رد الكلمة: {keyword}")

async def list_replies_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    replies = get_replies(update.effective_chat.id)
    if not replies:
        await update.message.reply_text("لا توجد ردود تلقائية")
        return
    text = "📝 الردود التلقائية:\n━━━━━━━━━━━\n"
    for keyword, _, reply_type, _ in replies:
        text += f"• {keyword} ({reply_type})\n"
    await update.message.reply_text(text[:4000])

# ======================[ التحميل ]======================
def _sync_download(url, audio_only):
    """تحميل متزامن مع إرجاع مسار الملف بشكل موثوق"""
    os.makedirs('downloads', exist_ok=True)

    # نسجل الملفات الموجودة قبل التحميل
    before = set(glob.glob('downloads/*'))

    ydl_opts = {
        'outtmpl': 'downloads/%(title).80s.%(ext)s',
        'quiet': True,
        'no_warnings': True,
        'noplaylist': True,
        'max_filesize': 49 * 1024 * 1024,
        'socket_timeout': 30,
        'nocheckcertificate': True,
        'geo_bypass': True,
        'extractor_retries': 3,
        'http_headers': {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
        },
    }
    if audio_only:
        ydl_opts['format'] = 'bestaudio[ext=m4a]/bestaudio/best'
        ydl_opts['postprocessors'] = [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '128',
        }]
        ydl_opts['outtmpl'] = 'downloads/%(title).80s.%(ext)s'
    else:
        ydl_opts['format'] = 'best[height<=480][ext=mp4]/best[height<=480]/mp4/best'

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.extract_info(url, download=True)

    # نجد الملف الجديد (الفرق بعد التحميل)
    after = set(glob.glob('downloads/*'))
    new_files = list(after - before)

    if not new_files:
        # fallback: أحدث ملف في downloads
        all_files = glob.glob('downloads/*')
        if all_files:
            new_files = [max(all_files, key=os.path.getmtime)]

    if not new_files:
        return None

    # لو صوت، نفضل .mp3
    if audio_only:
        mp3s = [f for f in new_files if f.endswith('.mp3')]
        if mp3s:
            return mp3s[0]
        # لو ffmpeg مش موجود، يرجع الملف كما هو
        return new_files[0]

    # فيديو: نفضل .mp4
    mp4s = [f for f in new_files if f.endswith('.mp4')]
    return mp4s[0] if mp4s else new_files[0]

async def youtube_download(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_setting(update.effective_chat.id, "download"):
        await update.message.reply_text("⚠️ نظام التحميل معطل")
        return
    text_input = (update.message.text or "").strip()

    # استخراج الاستعلام من بعد الأمر
    query = ""
    for prefix in ["يوت", "بحث", "تنزيل"]:
        if text_input.lower().startswith(prefix):
            query = text_input[len(prefix):].strip()
            break

    if not query:
        await update.message.reply_text(
            "استخدم:\n"
            "• يوت [رابط] — فيديو\n"
            "• يوت [رابط] صوت — صوت فقط\n"
            "• يوت [اسم] — بحث وتنزيل\n"
            "• بحث [اسم الأغنية]\n"
            "• تنزيل [اسم الأغنية]"
        )
        return

    audio_only = "صوت" in query or "mp3" in query
    query_clean = re.sub(r"\b(صوت|mp3)\b", "", query, flags=re.IGNORECASE).strip()

    # رابط مباشر أو بحث
    if not re.match(r"https?://", query_clean):
        search_query = f"ytsearch1:{query_clean}"
    else:
        search_query = query_clean

    msg = await update.message.reply_text("⏳ جاري البحث والتحميل... قد يستغرق دقيقة")
    file_path = None
    try:
        loop = asyncio.get_running_loop()
        # تشغيل التحميل في thread منفصل بدون تعطيل البوت
        file_path = await asyncio.wait_for(
            loop.run_in_executor(_download_executor, lambda: _sync_download(search_query, audio_only)),
            timeout=300  # 5 دقائق max
        )
        if file_path and os.path.exists(file_path):
            size_mb = os.path.getsize(file_path) / (1024 * 1024)
            if size_mb > 49:
                await msg.edit_text("❌ الملف أكبر من 50MB، جرب جودة أقل")
                os.remove(file_path)
                return
            await msg.edit_text("📤 جاري الإرسال...")
            title = os.path.splitext(os.path.basename(file_path))[0]
            with open(file_path, 'rb') as f:
                if audio_only or file_path.endswith('.mp3'):
                    await update.message.reply_audio(f, title=title, read_timeout=120, write_timeout=120, connect_timeout=60)
                else:
                    await update.message.reply_video(f, read_timeout=120, write_timeout=120, connect_timeout=60)
            try:
                os.remove(file_path)
            except:
                pass
            await msg.delete()
        else:
            await msg.edit_text(
                "❌ لم يتم العثور على النتيجة\n\n"
                "تأكد من:\n"
                "• اسم الأغنية صحيح\n"
                "• أو ضع رابط يوتيوب مباشرة"
            )
    except asyncio.TimeoutError:
        await msg.edit_text("❌ انتهت مهلة التحميل (أكثر من 5 دقائق)، جرب ملفاً أصغر")
    except Exception as e:
        err = str(e)
        if "File is too large" in err or "max_filesize" in err:
            await msg.edit_text("❌ الملف كبير جداً (أكثر من 50MB)")
        elif "Unable to extract" in err or "No video formats" in err:
            await msg.edit_text("❌ لا يمكن تحميل هذا المحتوى، جرب رابطاً آخر")
        elif "ffmpeg" in err.lower():
            await msg.edit_text("⚠️ ffmpeg غير مثبت — تحميل الصوت يحتاج ffmpeg\nجرب بدون كلمة 'صوت'")
        elif "HTTP Error 403" in err or "Sign in" in err:
            await msg.edit_text("❌ المحتوى محمي أو يتطلب تسجيل دخول")
        elif "429" in err:
            await msg.edit_text("❌ طلبات كثيرة، انتظر دقيقة وحاول مرة ثانية")
        else:
            await msg.edit_text(f"❌ فشل التحميل:\n{err[:200]}")
    finally:
        # تنظيف أي ملفات متبقية
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except:
                pass

async def _send_download(update, msg, url, audio_only=False, platform=""):
    """دالة مشتركة لإرسال أي ملف محمّل"""
    file_path = None
    try:
        loop = asyncio.get_running_loop()
        file_path = await asyncio.wait_for(
            loop.run_in_executor(_download_executor, lambda: _sync_download(url, audio_only)),
            timeout=300
        )
        if file_path and os.path.exists(file_path):
            size_mb = os.path.getsize(file_path) / (1024 * 1024)
            if size_mb > 49:
                await msg.edit_text("❌ الملف أكبر من 50MB")
                os.remove(file_path)
                return
            await msg.edit_text("📤 جاري الإرسال...")
            title = os.path.splitext(os.path.basename(file_path))[0]
            with open(file_path, 'rb') as f:
                if audio_only or file_path.endswith('.mp3'):
                    await update.message.reply_audio(f, title=title, read_timeout=120, write_timeout=120, connect_timeout=60)
                else:
                    await update.message.reply_video(f, read_timeout=120, write_timeout=120, connect_timeout=60)
            try:
                os.remove(file_path)
            except:
                pass
            await msg.delete()
        else:
            await msg.edit_text(f"❌ فشل تحميل {platform}")
    except asyncio.TimeoutError:
        await msg.edit_text(f"❌ انتهت مهلة التحميل من {platform}")
    except Exception as e:
        err = str(e)
        if "File is too large" in err:
            await msg.edit_text("❌ الملف كبير جداً")
        else:
            await msg.edit_text(f"❌ {err[:100]}")
    finally:
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except:
                pass

async def tiktok_download(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    url = text[len("تيك"):].strip() if text.startswith("تيك") else (context.args[0] if context.args else "")
    if not url:
        await update.message.reply_text("استخدم: تيك [الرابط]")
        return
    msg = await update.message.reply_text("⏳ جاري تحميل التيك توك...")
    # جرب API أولاً ثم yt-dlp
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"https://tikwm.com/api/?url={url}",
                timeout=aiohttp.ClientTimeout(total=20)
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    video_url = data.get('data', {}).get('play')
                    if video_url:
                        await msg.edit_text("📤 جاري الإرسال...")
                        await update.message.reply_video(video_url, read_timeout=60, write_timeout=60)
                        await msg.delete()
                        return
    except:
        pass
    # fallback yt-dlp
    await _send_download(update, msg, url, False, "تيك توك")

async def soundcloud_download(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    url = text[len("ساوند"):].strip() if text.startswith("ساوند") else (context.args[0] if context.args else "")
    if not url:
        await update.message.reply_text("استخدم: ساوند [الرابط]")
        return
    msg = await update.message.reply_text("⏳ جاري التحميل من SoundCloud...")
    await _send_download(update, msg, url, True, "ساوند كلاود")

async def twitter_download(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    url = text[len("تويتر"):].strip() if text.startswith("تويتر") else (context.args[0] if context.args else "")
    if not url:
        await update.message.reply_text("استخدم: تويتر [الرابط]")
        return
    msg = await update.message.reply_text("⏳ جاري التحميل من تويتر/X...")
    await _send_download(update, msg, url, False, "تويتر")

async def instagram_download(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    url = text[len("انستا"):].strip() if text.startswith("انستا") else (context.args[0] if context.args else "")
    if not url:
        await update.message.reply_text("استخدم: انستا [الرابط]")
        return
    msg = await update.message.reply_text("⏳ جاري التحميل من إنستغرام...")
    await _send_download(update, msg, url, False, "إنستغرام")

async def convert_to_audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.reply_to_message or not update.message.reply_to_message.video:
        await update.message.reply_text("⚠️ الرد على فيديو للتحويل إلى صوت")
        return
    msg = await update.message.reply_text("⏳ جاري التحويل...")
    try:
        video = update.message.reply_to_message.video
        file = await context.bot.get_file(video.file_id)
        await file.download_to_drive('temp_video.mp4')
        result = os.system('ffmpeg -i temp_video.mp4 -q:a 0 -map a temp_audio.mp3 -y 2>/dev/null')
        if result == 0 and os.path.exists('temp_audio.mp3'):
            with open('temp_audio.mp3', 'rb') as f:
                await update.message.reply_audio(f)
            await msg.delete()
        else:
            await msg.edit_text("❌ فشل التحويل (تأكد من تثبيت ffmpeg)")
    except Exception as e:
        await msg.edit_text(f"❌ خطأ: {str(e)[:100]}")
    finally:
        for f in ['temp_video.mp4', 'temp_audio.mp3']:
            if os.path.exists(f):
                os.remove(f)

async def convert_to_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.reply_to_message:
        await update.message.reply_text("⚠️ الرد على صوت أو فيديو")
        return
    msg = update.message.reply_to_message
    if msg.audio:
        await update.message.reply_voice(msg.audio.file_id)
    elif msg.video:
        await update.message.reply_voice(msg.video.file_id)
    else:
        await update.message.reply_text("⚠️ الرد على صوت أو فيديو فقط")

# ======================[ الزخرفة ]======================
DECORATIONS = {
    "bubble": dict(zip(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
        "ⓐⓑⓒⓓⓔⓕⓖⓗⓘⓙⓚⓛⓜⓝⓞⓟⓠⓡⓢⓣⓤⓥⓦⓧⓨⓩⒶⒷⒸⒹⒺⒻⒼⒽⒾⒿⓀⓁⓂⓃⓄⓅⓆⓇⓈⓉⓊⓋⓌⓍⓎⓏ⓪①②③④⑤⑥⑦⑧⑨"
    )),
    "bold": dict(zip(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙"
    )),
    "italic": dict(zip(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "𝑎𝑏𝑐𝑑𝑒𝑓𝑔ℎ𝑖𝑗𝑘𝑙𝑚𝑛𝑜𝑝𝑞𝑟𝑠𝑡𝑢𝑣𝑤𝑥𝑦𝑧𝐴𝐵𝐶𝐷𝐸𝐹𝐺𝐻𝐼𝐽𝐾𝐿𝐌𝑁𝑂𝑃𝑄𝑅𝑆𝑇𝑈𝑉𝑊𝑋𝑌𝑍"
    )),
    "mono": dict(zip(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "𝚊𝚋𝚌𝚍𝚎𝚏𝚐𝚑𝚒𝚓𝚔𝚕𝚖𝚗𝚘𝚙𝚚𝚛𝚜𝚝𝚞𝚟𝚠𝚡𝚢𝚣𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉"
    )),
    "wide": {c: c + "\u200a" for c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"},
}

ARABIC_DECO = [
    ("꧁༺ ", " ༻꧂"),
    ("『 ", " 』"),
    ("【 ", " 】"),
    ("✦ ", " ✦"),
    ("⋆ ", " ⋆"),
    ("🌸 ", " 🌸"),
    ("⚡ ", " ⚡"),
    ("🔥 ", " 🔥"),
]

def apply_decoration(text: str, style: str) -> str:
    mapping = DECORATIONS.get(style, {})
    return "".join(mapping.get(c, c) for c in text)

def apply_deco_style(text: str, style_num: int) -> str:
    """يطبق أحد أنماط الزخرفة الـ15 على النص"""
    t = text
    maps = [
        # 1 - italic serif
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "𝑎𝑏𝑐𝑑𝑒𝑓𝑔ℎ𝑖𝑗𝑘𝑙𝑚𝑛𝑜𝑝𝑞𝑟𝑠𝑡𝑢𝑣𝑤𝑥𝑦𝑧𝐴𝐵𝐶𝐷𝐸𝐹𝐺𝐻𝐼𝐽𝐾𝐿𝑀𝑁𝑂𝑃𝑄𝑅𝑆𝑇𝑈𝑉𝑊𝑋𝑌𝑍")),
        # 2 - monospace
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "𝚊𝚋𝚌𝚍𝚎𝚏𝚐𝚑𝚒𝚓𝚔𝚕𝚖𝚗𝚘𝚙𝚚𝚛𝚜𝚝𝚞𝚟𝚠𝚡𝚢𝚣𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉")),
        # 3 - small caps
        dict(zip("abcdefghijklmnopqrstuvwxyz",
                 "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀsᴛᴜᴠᴡxʏᴢ")),
        # 4 - bold italic
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "𝙖𝙗𝙘𝙙𝙚𝙛𝙜𝙝𝙞𝙟𝙠𝙡𝙢𝙣𝙤𝙥𝙦𝙧𝙨𝙩𝙪𝙫𝙬𝙭𝙮𝙯𝘼𝘽𝘾𝘿𝙀𝙁𝙂𝙃𝙄𝙅𝙆𝙇𝙈𝙉𝙊𝙋𝙌𝙍𝙎𝙏𝙐𝙑𝙒𝙓𝙔𝙕")),
        # 5 - bold script
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "𝒂𝒃𝒄𝒅𝒆𝒇𝒈𝒉𝒊𝒋𝒌𝒍𝒎𝒏𝒐𝒑𝒒𝒓𝒔𝒕𝒖𝒗𝒘𝒙𝒚𝒛𝑨𝑩𝑪𝑫𝑬𝑭𝑮𝑯𝑰𝑱𝑲𝑳𝑴𝑵𝑶𝑷𝑸𝑹𝑺𝑻𝑼𝑽𝑾𝑿𝒀𝒁")),
        # 6 - bold serif + italic caps
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳𝐒𝐂𝐎𝑳𝐃𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙")),
        # 7 - bold sans
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭")),
        # 8 - bold serif lower
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙")),
        # 9 - italic lower
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "𝑎𝑏𝑐𝑑𝑒𝑓𝑔ℎ𝑖𝑗𝑘𝑙𝑚𝑛𝑜𝑝𝑞𝑟𝑠𝑡𝑢𝑣𝑤𝑥𝑦𝑧𝐴𝐵𝐶𝐷𝐸𝐹𝐺𝐻𝐼𝐽𝐾𝐿𝑀𝑁𝑂𝑃𝑄𝑅𝑆𝑇𝑈𝑉𝑊𝑋𝑌𝑍")),
        # 10 - lontara (no direct map, use look-alike)
        {},  # placeholder - سيستخدم النص كما هو مع إطار
        # 11 - superscript
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖ𐞥ʳˢᵗᵘᵛʷˣʸᶻᴬᴮᶜᴰᴱᶠᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᵟᴿˢᵀᵁᵛᵂˣʸᶻ")),
        # 12 - italic sans
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "𝘢𝘣𝘤𝘥𝘦𝘧𝘨𝘩𝘪𝘫𝘬𝘭𝘮𝘯𝘰𝘱𝘲𝘳𝘴𝘵𝘶𝘷𝘸𝘹𝘺𝘻𝘈𝘉𝘊𝘋𝘌𝘍𝘎𝘏𝘐𝘑𝘒𝘓𝘔𝘕𝘖𝘗𝘘𝘙𝘚𝘛𝘜𝘝𝘞𝘟𝘠𝘡")),
        # 13 - fullwidth
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ")),
        # 14 - cherokee-like
        {},  # placeholder
        # 15 - double struck
        dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 "𝕒𝕓𝕔𝕕𝕖𝕗𝕘𝕙𝕚𝕛𝕜𝕝𝕞𝕟𝕠𝕡𝕢𝕣𝕤𝕥𝕦𝕧𝕨𝕩𝕪𝕫𝔸𝔹ℂ𝔻𝔼𝔽𝔾ℍ𝕀𝕁𝕂𝕃𝕄ℕ𝕆ℙℚℝ𝕊𝕋𝕌𝕍𝕎𝕏𝕐ℤ")),
    ]
    # الأنماط 10 و14 خاصة
    special = {
        10: lambda s: "".join({"s":"᥉","c":"ᥴ","o":"᥆","l":"ᥣ","d":"ძ"}.get(ch.lower(), ch) for ch in s),
        14: lambda s: "".join({"s":"Տ","c":"Ꮯ","o":"Ό","l":"Ꮮ","d":"Ꭰ"}.get(ch.upper(), ch) for ch in s),
    }
    idx = style_num - 1
    if style_num in special:
        return special[style_num](t)
    if idx < len(maps) and maps[idx]:
        return "".join(maps[idx].get(ch, ch) for ch in t)
    return t

DECO_STYLE_NAMES = [
    "𝑆𝐶𝑂𝐿𝐷", "𝚂𝙲𝙾𝙻𝙳", "sᴄᴏʟᴅ", "𝙎𝘾𝙊𝙇𝘿", "𝒔𝒄𝒐𝒍𝒅",
    "𝐒𝐂𝐎𝑳𝐃", "𝗦𝗖𝗢𝗟𝗗", "𝐬𝐜𝐨𝐥𝐝", "𝑠𝑐𝑜𝑙𝑑", "᥉ᥴ᥆ᥣძ",
    "ˢᶜᴼᴸᴰ", "𝘀𝗰𝗼𝗹𝗱", "ＳＣＯＬＤ", "ՏᏟΌᏞᎠ", "𝕊ℂ𝕆𝕃𝔻"
]

def build_deco_message(name: str) -> str:
    lines = [
        f"• أهلاً بك عزيزي .",
        f"• اختر الزخرفة المناسبة لأسمك واضغط عليه للنسخ  .",
        "━━━━━━━━━━━━",
    ]
    for i in range(1, 16):
        styled = apply_deco_style(name, i)
        lines.append(f"{i} - {styled}")
    return "\n".join(lines)

async def decorate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text_input = (update.message.text or "").strip()
    # زخرفة [اسم] أو زخرفة مباشرة
    parts = text_input.split(None, 1)
    if len(parts) < 2:
        # اطلب الاسم
        context.user_data["awaiting_deco"] = True
        await update.message.reply_text("• أرسل اسمك لزخرفته")
        return
    name = parts[1].strip()
    msg = build_deco_message(name)
    # أزرار inline للنسخ (أول 5 فقط كمثال)
    kb = []
    row = []
    for i in range(1, 16):
        row.append({"text": f"{i}", "callback_data": f"deco_copy_{i}_{name[:20]}", "style": "primary"})
        if len(row) == 5:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    await _send_msg(context.bot, update.effective_chat.id, msg, kb)

async def deco_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    if data.startswith("deco_copy_"):
        parts = data.split("_", 3)
        style_num = int(parts[2])
        name = parts[3] if len(parts) > 3 else "نص"
        styled = apply_deco_style(name, style_num)
        await query.answer(f"✅ تم النسخ: {styled}", show_alert=True)
    else:
        style = data.replace("deco_", "")
        style_names = {"bubble": "دائري ⓐ", "bold": "عريض 𝐁", "italic": "مائل 𝑖", "mono": "مونو 𝚖"}
        await query.edit_message_text(
            f"✅ اخترت {style_names.get(style, style)}\n\nأرسل: زخرفة {style} [نصك]\nمثال: زخرفة {style} سكولد"
        )

# ======================[ ميكو AI ]======================
async def miko(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("استخدم: ميكو [سؤالك]")
        return
    question = " ".join(context.args)
    msg = await update.message.reply_text("جاري التفكير...")
    apis = [
        f"https://api.yanzbotz.live/api/ai/gpt4?text={question}",
        f"https://api.helpqd.com/v2/gpt4?text={question}",
    ]
    answer = None
    async with aiohttp.ClientSession() as session:
        for api_url in apis:
            try:
                async with session.get(api_url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        answer = data.get('result') or data.get('message') or data.get('answer')
                        if answer:
                            break
            except:
                continue
    if answer:
        await msg.edit_text(f"ميكو:\n{str(answer)[:4000]}")
    else:
        await msg.edit_text("ميكو غير متاح حالياً، حاول لاحقاً")

# ======================[ التسلية ]======================
async def quote_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_setting(update.effective_chat.id, "quotes"):
        return
    await update.message.reply_text(random.choice(QUOTES))

async def poem_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(random.choice(POEMS))

async def story_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(random.choice(STORIES))

async def dhikr_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_setting(update.effective_chat.id, "dhikr"):
        return
    dhikr_list = [
        "سبحان الله وبحمده سبحان الله العظيم 🌿",
        "لا إله إلا الله وحده لا شريك له 💚",
        "اللهم صل وسلم على نبينا محمد 🌹",
        "الحمد لله رب العالمين 🕌",
        "أستغفر الله العظيم وأتوب إليه 🤲",
        "لا حول ولا قوة إلا بالله العلي العظيم ☁️",
    ]
    await update.message.reply_text(f"🌿 {random.choice(dhikr_list)}")

async def random_num(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        if context.args and len(context.args) >= 2:
            a, b = int(context.args[0]), int(context.args[1])
            result = random.randint(min(a, b), max(a, b))
        else:
            result = random.randint(1, 100)
        await update.message.reply_text(f"🎲 الرقم العشوائي: **{result}**", parse_mode=ParseMode.MARKDOWN)
    except:
        await update.message.reply_text("استخدم: عشوائي [من] [إلى]")

async def flip_coin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = random.choice(["👑 صورة", "🔢 كتابة"])
    await update.message.reply_text(f"🪙 {result}")

async def magic_ball(update: Update, context: ContextTypes.DEFAULT_TYPE):
    answers = ["نعم ✅", "لا ❌", "ربما 🤔", "بالتأكيد 💯", "لا أعرف 🤷", "حاول مرة أخرى 🔄", "الأمر محتمل 🌙"]
    await update.message.reply_text(f"🔮 الكرة السحرية تقول: {random.choice(answers)}")

async def fun_rank_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_setting(update.effective_chat.id, "fun"):
        return
    if not await can_manage(update, context):
        return
    target = await get_target_user(update, context)
    if not target or not context.args:
        await update.message.reply_text("استخدم: رتبة تسلية [الرتبة] + الرد على العضو")
        return
    role = " ".join(context.args) if update.message.reply_to_message else " ".join(context.args[1:])
    if not role:
        await update.message.reply_text("⚠️ أدخل الرتبة")
        return
    set_fun_role(update.effective_chat.id, target.id, role)
    mention = f'<a href="tg://user?id={target.id}">{decorate_name(target.first_name)}</a>'
    await update.message.reply_text(f"تم تعيين رتبة التسلية لـ {mention}: {role}", parse_mode=ParseMode.HTML)

async def show_fun_ranks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = get_all_fun_ranks(update.effective_chat.id)
    if not rows:
        await update.message.reply_text("لا توجد رتب تسلية")
        return
    text = "🎭 رتب التسلية:\n━━━━━━━━━━━\n"
    for user_id, role in rows:
        mention = f'<a href="tg://user?id={user_id}">{user_id}</a>'
        try:
            user = await context.bot.get_chat(user_id)
            dname = decorate_name(user.first_name or str(user_id))
            mention = f'<a href="tg://user?id={user_id}">{dname}</a>'
        except:
            pass
        text += f"• {mention}: {role}\n"
    await update.message.reply_text(text[:4000], parse_mode=ParseMode.HTML)

# ======================[ الآيدي والمعلومات ]======================
async def get_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not get_setting(update.effective_chat.id, "id"):
        return
    if update.message.reply_to_message:
        user = update.message.reply_to_message.from_user
        caption = (
            f"👤 معلومات المستخدم:\n━━━━━━━━━━━\n"
            f"• الاسم: {user.first_name}\n"
            f"• اليوزر: @{user.username or 'لا يوجد'}\n"
            f"• الآيدي: `{user.id}`"
        )
        await _reply_with_photo(update, context, user.id, caption)
    else:
        user = update.effective_user
        chat = update.effective_chat
        caption = (
            f"👤 معلوماتك:\n━━━━━━━━━━━\n"
            f"• الاسم: {user.first_name}\n"
            f"• اليوزر: @{user.username or 'لا يوجد'}\n"
            f"• الآيدي: `{user.id}`\n\n"
            f"💬 المجموعة: {chat.title or 'خاص'}\n"
            f"• الآيدي: `{chat.id}`"
        )
        await _reply_with_photo(update, context, user.id, caption)

async def _reply_with_photo(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int, caption: str):
    """يرسل رسالة مع صورة البروفايل لو موجودة"""
    try:
        photos = await context.bot.get_user_profile_photos(user_id, limit=1)
        if photos.total_count > 0:
            photo = photos.photos[0][-1]
            await update.message.reply_photo(
                photo.file_id,
                caption=caption,
                parse_mode=ParseMode.MARKDOWN
            )
            return
    except:
        pass
    await update.message.reply_text(caption, parse_mode=ParseMode.MARKDOWN)

async def user_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    target = await get_target_user(update, context)
    if not target:
        target = update.effective_user
    chat_id = update.effective_chat.id
    role = get_role(chat_id, target.id)
    fun_role = get_fun_role(chat_id, target.id)
    warns = get_warnings(chat_id, target.id)
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT user1, user2 FROM marriage WHERE chat_id=? AND (user1=? OR user2=?)", (chat_id, target.id, target.id))
    marriage_row = c.fetchone()
    conn.close()
    caption = (
        f"👤 معلومات المستخدم:\n━━━━━━━━━━━\n"
        f"• الاسم: {target.first_name}\n"
        f"• اليوزر: @{target.username or 'لا يوجد'}\n"
        f"• الآيدي: `{target.id}`\n"
        f"• الرتبة: {role}\n"
    )
    if fun_role:
        caption += f"• رتبة التسلية: {fun_role}\n"
    caption += f"• التحذيرات: {warns}/5\n"
    caption += f"• الحالة: {'متزوج 💍' if marriage_row else 'أعزب 🙃'}\n"
    await _reply_with_photo(update, context, target.id, caption)

async def show_my_role(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await user_info(update, context)

# ======================[ البث والإحصائيات ]======================
async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("⛔ هذا الأمر للمطور فقط")
        return
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT group_id FROM groups")
    groups = c.fetchall()
    conn.close()
    msg = await update.message.reply_text(f"📡 جاري البث لـ {len(groups)} مجموعة...")
    success = fail = 0
    for (group_id,) in groups:
        try:
            if update.message.reply_to_message:
                await update.message.reply_to_message.copy(group_id)
            elif context.args:
                await context.bot.send_message(group_id, " ".join(context.args))
            success += 1
        except:
            fail += 1
        await asyncio.sleep(0.1)
    await msg.edit_text(f"✅ تم البث:\n• نجح: {success}\n• فشل: {fail}")

async def bot_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("⛔ للمطور فقط")
        return
    conn = sqlite3.connect('scold_master.db')
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM groups")
    groups_count = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM ranks")
    ranks_count = c.fetchone()[0]
    conn.close()
    await update.message.reply_text(
        f"📊 إحصائيات {BOT_NAME}:\n━━━━━━━━━━━\n"
        f"• المجموعات: {groups_count}\n"
        f"• الرتب المسجلة: {ranks_count}\n"
        f"• المطور: @{OWNER_USER}"
    )

async def on_chat_member_updated(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = update.my_chat_member
    if not result:
        return
    if result.new_chat_member.status in ['member', 'administrator']:
        chat = update.effective_chat
        if chat.type in ['group', 'supergroup']:
            add_group(chat.id, chat.title, result.from_user.id)

# ======================[ قائمة الأوامر الجديدة ]======================
async def commands_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await check_sub(update, context):
        return
    text = (
        "‌‌‏أهلاً بك عزيزي في قائمة الاوامر :\n"
        "━━━━━━━━━━━━\n"
        " ⏺ ➊ ◂ اوامر الادمنيه\n"
        " ⏺ ➋ ◂ اوامر الاعدادات\n"
        " ⏺ ➌ ◂ اوامر القفل - الفتح\n"
        " ⏺ ➍ ◂ اوامر التسليه\n"
        "⏺ ➎ ◂ الاوامر الخدميه\n"
        "━━━━━━━━━━━━"
    )
    keyboard = [
        [
            {"text": "➊ الادمنيه",      "callback_data": "cmd_admin",    "style": "primary"},
            {"text": "➋ الاعدادات",     "callback_data": "cmd_settings", "style": "primary"},
        ],
        [
            {"text": "➌ القفل - الفتح", "callback_data": "cmd_locks",   "style": "primary"},
            {"text": "➍ التسليه",       "callback_data": "cmd_fun",     "style": "primary"},
        ],
        [{"text": "➎ الخدميه", "callback_data": "cmd_service", "style": "primary"}],
    ]
    await _send_msg(context.bot, update.effective_chat.id, text, keyboard)

CMD_TEXTS = {
    "cmd_admin": (
        "⏺ ➊ ◂ اوامر الادمنيه\n"
        "━━━━━━━━━━━━\n"
        "🔺 رفع مالك اساسي / مالك / منشئ / مدير / ادمن / مميز\n"
        "🔻 تنزيل مالك / منشئ / مدير / ادمن / مميز / الكل\n"
        "👁 المالكين / المنشئين / المدراء / المميزين\n"
        "🚫 حظر / الغاء الحظر / طرد / المحظورين\n"
        "🔇 كتم / الغاء كتم / تقييد / الغاء تقييد\n"
        "🤖 طرد البوتات / طرد المحذوفين\n"
        "🗑 مسح [عدد] / مسح الكل\n"
        "⚠️ تحذير / تحذير نهائي / مسح تحذير\n"
        "━━━━━━━━━━━━"
    ),
    "cmd_settings": (
        "⏺ ➋ ◂ اوامر الاعدادات\n"
        "━━━━━━━━━━━━\n"
        "✅ تفعيل / تعطيل + (الترحيب / التسلية / الردود / التحميل / الزواج / الحماية / الاقتباسات / الذكر)\n"
        "📝 ترحيب [النص] — تعيين رسالة الترحيب\n"
        "📋 قوانين [النص] — تعيين القوانين\n"
        "🔗 رابط [الرابط] — رابط المجموعة\n"
        "👁 القوانين — عرض القوانين\n"
        "🗑 مسح الترحيب / مسح الرابط / مسح الردود\n"
        "━━━━━━━━━━━━"
    ),
    "cmd_locks": (
        "⏺ ➌ ◂ اوامر القفل - الفتح\n"
        "━━━━━━━━━━━━\n"
        "🔒 قفل [نوع] — يقفل نوع معين\n"
        "🔓 فتح [نوع] — يفتح نوع معين\n"
        "🔒 قفل الكل — يقفل كل شيء\n"
        "🔓 فتح الكل — يفتح كل شيء\n"
        "👁 الاقفال — يعرض حالة الأقفال\n\n"
        "الأنواع المتاحة:\n"
        "الروابط | الصور | الفيديو | المتحركه\n"
        "الملصقات | البوتات | التوجيه | الجهات\n"
        "التاك | الكتابه | السب | الدردشه\n"
        "━━━━━━━━━━━━"
    ),
    "cmd_fun": (
        "⏺ ➍ ◂ اوامر التسليه\n"
        "━━━━━━━━━━━━\n"
        "💍 زواج — الزواج من عضو\n"
        "💔 طلاق — إنهاء الزواج\n"
        "💑 زوجي / زوجتي — عرض الشريك\n"
        "💑 الزيجات — قائمة الزيجات\n"
        "🗳 اكتم — تصويت لكتم عضو\n"
        "💬 اقتباس / قصيدة / قصة / ذكر\n"
        "🎲 عشوائي [من] [إلى]\n"
        "🪙 عملة — قلب عملة\n"
        "🔮 كرة — الكرة السحرية\n"
        "✨ زخرفة [النص] — زخرفة النصوص\n"
        "🤖 ميكو [سؤال] — الذكاء الاصطناعي\n"
        "🎭 رتبة تسلية / رتب التسلية\n"
        "━━━━━━━━━━━━"
    ),
    "cmd_service": (
        "⏺ ➎ ◂ الاوامر الخدميه\n"
        "━━━━━━━━━━━━\n"
        "📥 يوت [رابط/اسم] — يوتيوب\n"
        "📥 بحث [اسم] — بحث يوتيوب\n"
        "📥 تنزيل [اسم] — تنزيل مباشر\n"
        "📥 تيك [رابط] — تيك توك\n"
        "📥 ساوند [رابط] — ساوند كلاود\n"
        "📥 تويتر [رابط] — تويتر/X\n"
        "📥 انستا [رابط] — إنستغرام\n"
        "🔄 تحويل صوت — تحويل فيديو لصوت\n"
        "🆔 ايدي — معرفة الآيدي\n"
        "👤 معلومات — معلومات عضو\n"
        "👑 المالك — عرض معلومات المالك\n"
        "👨‍💻 المطور — معلومات المطور\n"
        "📋 الاوامر — قائمة الأوامر\n"
        "━━━━━━━━━━━━"
    ),
}

async def cmd_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    chat_id = query.message.chat_id
    msg_id  = query.message.message_id
    if data in CMD_TEXTS:
        keyboard = [[{"text": "🔙 رجوع", "callback_data": "cmd_back", "style": "primary"}]]
        await _edit_msg(context.bot, chat_id, msg_id, CMD_TEXTS[data], keyboard)
    elif data == "cmd_back":
        text = (
            "‌‌‏أهلاً بك عزيزي في قائمة الاوامر :\n"
            "━━━━━━━━━━━━\n"
            " ⏺ ➊ ◂ اوامر الادمنيه\n"
            " ⏺ ➋ ◂ اوامر الاعدادات\n"
            " ⏺ ➌ ◂ اوامر القفل - الفتح\n"
            " ⏺ ➍ ◂ اوامر التسليه\n"
            "⏺ ➎ ◂ الاوامر الخدميه\n"
            "━━━━━━━━━━━━"
        )
        keyboard = [
            [
                {"text": "➊ الادمنيه",      "callback_data": "cmd_admin",    "style": "primary"},
                {"text": "➋ الاعدادات",     "callback_data": "cmd_settings", "style": "primary"},
            ],
            [
                {"text": "➌ القفل - الفتح", "callback_data": "cmd_locks",   "style": "primary"},
                {"text": "➍ التسليه",       "callback_data": "cmd_fun",     "style": "primary"},
            ],
            [{"text": "➎ الخدميه", "callback_data": "cmd_service", "style": "primary"}],
        ]
        await _edit_msg(context.bot, chat_id, msg_id, text, keyboard)

# ======================[ تسجيل الأوامر ]======================
def make_filter(cmd: str):
    """
    فلتر دقيق: الأمر في بداية الرسالة، متبوع بمسافة أو نهاية النص.
    يمنع تعارض "تنزيل" مع "تنزيل مالك" لأن الأطول يُسجَّل أولاً.
    re.UNICODE مضاف لدعم العربية كاملاً (مهم لـ "الغاء").
    """
    pattern = re.compile(rf'^{re.escape(cmd)}(\s|$)', re.UNICODE)
    return filters.TEXT & filters.Regex(pattern)

def register_handlers(app):
    # /start و /help كـ CommandHandler احتياطي فقط
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", commands_list))

    # ===[ الأوامر مرتبة: الأطول أولاً لمنع التعارض ]===
    handlers = [
        # ── رفع رتب ──────────────────────────────
        ("رفع مالك اساسي",      set_owner),
        ("رفع مالك",            set_owner2),
        ("رفع منشئ",            set_creator),
        ("رفع مدير",            set_admin),
        ("رفع ادمن",            set_mod),
        ("رفع مميز",            set_vip),

        # ── تنزيل رتب ────────────────────────────
        ("تنزيل مالك اساسي",    remove_owner),
        ("تنزيل مالك",          remove_owner2),
        ("تنزيل منشئ",          remove_creator),
        ("تنزيل مدير",          remove_admin),
        ("تنزيل ادمن",          remove_mod),
        ("تنزيل مميز",          remove_vip),
        ("تنزيل الكل",          remove_all_roles),

        # ── مسح قوائم / بيانات ───────────────────
        ("مسح المنشئين",        clear_creators),
        ("مسح المحظورين",       clear_banned),
        ("مسح المكتومين",       clear_muted),
        ("مسح الترحيب",         clear_welcome_cmd),
        ("مسح المالكين",        clear_owners),
        ("مسح المميزين",        clear_vips),
        ("مسح المدراء",         clear_admins),
        ("مسح الردود",          clear_replies_cmd),
        ("مسح الرابط",          clear_link_cmd),
        ("مسح تحذير",           clear_warn_cmd),
        ("مسح الكل",            clear_all),
        ("مسح",                 clear_num),          # ← أقصر شيء يبدأ بـ "مسح"

        # ── تفعيل ────────────────────────────────
        ("تفعيل الاقتباسات",    toggle_quotes),
        ("تفعيل الترحيب",       toggle_welcome_cmd),
        ("تفعيل التسلية",       toggle_fun),
        ("تفعيل التحميل",       toggle_download),
        ("تفعيل الحماية",       toggle_protection),
        ("تفعيل الردود",        toggle_replies),
        ("تفعيل الزواج",        toggle_marriage),
        ("تفعيل الذكر",         toggle_dhikr),

        # ── تعطيل ────────────────────────────────
        ("تعطيل الاقتباسات",    toggle_quotes),
        ("تعطيل الترحيب",       toggle_welcome_cmd),
        ("تعطيل التسلية",       toggle_fun),
        ("تعطيل التحميل",       toggle_download),
        ("تعطيل الحماية",       toggle_protection),
        ("تعطيل الردود",        toggle_replies),
        ("تعطيل الزواج",        toggle_marriage),
        ("تعطيل الذكر",         toggle_dhikr),

        # ── أقفال ────────────────────────────────
        ("قفل الكل",            lock_all),
        ("فتح الكل",            unlock_all),
        ("قفل",                 lock_cmd),
        ("فتح",                 unlock_cmd),
        ("الاقفال",             show_locks),

        # ── تحذيرات ──────────────────────────────
        ("تحذير نهائي",         warn_final),
        ("تحذيرات",             show_warns),
        ("تحذير",               warn),

        # ── حظر / طرد / كتم ──────────────────────
        ("الغاء الحظر",         unban_user),
        ("الغاء تقييد",         unrestrict_user),
        ("الغاء كتم",           unmute_user),
        ("طرد البوتات",         kick_bots),
        ("طرد المحذوفين",       kick_deleted),
        ("حظر",                 ban_user),
        ("طرد",                 kick_user),
        ("كتم",                 mute_user),
        ("تقييد",               restrict_user),

        # ── عرض قوائم ────────────────────────────
        ("المالكين",            show_owners),
        ("المنشئين",            show_creators),
        ("المحظورين",           show_banned),
        ("المكتومين",           show_muted),
        ("المميزين",            show_vips),
        ("المدراء",             show_admins),
        ("رتب التسلية",         show_fun_ranks),
        ("رتبة تسلية",          fun_rank_cmd),
        ("رتبتي",               show_my_role),

        # ── مالك / مطور ──────────────────────────
        ("مطور السورس",         show_dev_info),
        ("المطور",              show_dev_info),
        ("المالك",              show_owner_info),

        # ── ترحيب وقوانين ────────────────────────
        ("ترحيب",               set_welcome_cmd),
        ("القوانين",            show_rules_cmd),
        ("قوانين",              set_rules_cmd),
        ("رابط",                set_link_cmd),

        # ── زواج ─────────────────────────────────
        ("الزيجات",             marriages_list),
        ("زوجتي",               my_spouse),
        ("زوجي",                my_spouse),
        ("زواج",                marry),
        ("طلاق",                divorce),

        # ── ردود تلقائية ─────────────────────────
        ("اضف رد متعدد",        add_multireply_cmd),
        ("اضف رد انلاين",       add_inline_reply_cmd),
        ("اضف رد",              add_reply_cmd),
        ("احذف رد",             del_reply_cmd),
        ("الردود",              list_replies_cmd),

        # ── تحميل ────────────────────────────────
        ("تحويل بصمة",          convert_to_voice),
        ("تحويل صوت",           convert_to_audio),
        ("يوت",                 youtube_download),
        ("بحث",                 youtube_download),   # بحث + اسم الأغنية
        ("تنزيل",               youtube_download),   # تنزيل + اسم الأغنية
        ("تيك",                 tiktok_download),
        ("ساوند",               soundcloud_download),
        ("تويتر",               twitter_download),
        ("انستا",               instagram_download),

        # ── تصويت ────────────────────────────────
        ("اكتم",                vote_mute),

        # ── AI ───────────────────────────────────
        ("ميكو",                miko),

        # ── المحتوى الحساس ────────────────────────
        ("المحتوى الحساس",      sensitive_panel),
        ("استثناء حساس",        sensitive_whitelist_cmd),

        # ── التنظيف ──────────────────────────────
        ("التنظيف",             clean_panel),

        # ── تسلية ────────────────────────────────
        ("اقتباس",              quote_cmd),
        ("قصيدة",               poem_cmd),
        ("قصة",                 story_cmd),
        ("ذكر",                 dhikr_cmd),
        ("عشوائي",              random_num),
        ("عملة",                flip_coin),
        ("كرة",                 magic_ball),
        ("زخرفة",               decorate_cmd),

        # ── معلومات ──────────────────────────────
        ("معلومات",             user_info),
        ("ايدي",                get_id),
        ("صورتي",               my_photo_cmd),
        ("افتاري",              my_photo_cmd),

        # ── الأوامر ──────────────────────────────
        ("الاوامر",             commands_list),

        # ── بث / إحصائيات (مطور) ─────────────────
        ("احصائيات",            bot_stats),
        ("بث",                  broadcast),
    ]

    # تسجيل كل أمر بفلتر دقيق (الترتيب في القائمة أعلاه هو الأولوية)
    for cmd, handler in handlers:
        app.add_handler(MessageHandler(make_filter(cmd), handler))

    # ── فلترة عامة (group أعلى رقم = أقل أولوية) ──
    app.add_handler(MessageHandler(
        filters.ALL & ~filters.COMMAND,
        filter_message
    ), group=1)
    app.add_handler(MessageHandler(
        filters.PHOTO | filters.VIDEO | filters.ANIMATION,
        filter_media_restrict
    ), group=2)

    # ── أعضاء جدد ────────────────────────────────
    app.add_handler(MessageHandler(
        filters.StatusUpdate.NEW_CHAT_MEMBERS,
        welcome_new_member
    ))

    # ── Callbacks ─────────────────────────────────
    app.add_handler(CallbackQueryHandler(verify_callback,  pattern=r"^verify$"))
    app.add_handler(CallbackQueryHandler(rules_callback,   pattern=r"^rules_"))
    app.add_handler(CallbackQueryHandler(vote_callback,    pattern=r"^vote_"))
    app.add_handler(CallbackQueryHandler(cmd_callback,     pattern=r"^cmd_"))
    app.add_handler(CallbackQueryHandler(deco_callback,    pattern=r"^deco_"))
    app.add_handler(CallbackQueryHandler(sensitive_callback, pattern=r"^sens_"))
    app.add_handler(CallbackQueryHandler(clean_callback,   pattern=r"^cl_"))

    # ── تحديث عضوية البوت ────────────────────────
    app.add_handler(ChatMemberHandler(
        on_chat_member_updated,
        ChatMemberHandler.MY_CHAT_MEMBER
    ))

# ======================[ تشغيل ]======================
def main():
    app = ApplicationBuilder().token(TOKEN).build()
    register_handlers(app)
    logger.info(f"✅ بوت {BOT_NAME} شغّال!")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
