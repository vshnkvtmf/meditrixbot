import asyncio
import base64
import difflib
import html
import io
import json
import logging
import os
import random
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import aiohttp
import aiosqlite
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardMarkup,
)
from dotenv import load_dotenv
from PIL import Image

load_dotenv()

# ====================== КОНФИГУРАЦИЯ ======================
BOT_TOKEN = os.getenv("BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не найден в переменных окружения")
if not GEMINI_API_KEY:
    logging.warning("GEMINI_API_KEY не найден. Автоматическая проверка заданий работать не будет.")

# ID всех админов сквада (получают итоги, имеют доступ к админке)
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]

# Все каналы сквада (бот должен быть добавлен туда админом с правом постинга)
CHANNELS = [
    {"id": "@channel1", "url": "https://t.me", "name": "kuro.king"},
    {"id": "@channel2", "url": "https://t.me", "name": "kuro.fl"},
]

# ID чатов обсуждений каналов и общего чата сквада
CHAT_IDS = [int(x) for x in os.getenv("CHAT_IDS", "").split(",") if x.strip()]

DA_LINK = "https://donationalerts.com"
TWITCH_URL = "https://twitch.tv"

REF_BONUS = 23.0
UNSUB_PENALTY = 15.0
TIKTOK_POINTS = 37.0
REPOST_POINTS = 27.0
DAILY_POINTS = 17.0
CHAT_POINTS = 9.0

MSK = ZoneInfo("Europe/Moscow")
GAME_START = datetime(2026, 12, 8, 0, 0, 0, tzinfo=MSK)
GAME_END = datetime(2027, 1, 1, 0, 0, 0, tzinfo=MSK)
FOG_START = datetime(2026, 12, 25, 0, 0, 0, tzinfo=MSK)

DB_PATH = "giveaway.db"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

DAILY_PRESETS = {
    "12-08": "1️⃣ Напиши в комментах под стартовым постом, какой приз хочешь больше всего\n2️⃣ Скинь скрин своего любимого трека за этот год\n3️⃣ Сделай новогодний мем про наш канал или сквад",
    "12-09": "1️⃣ Поставь любую реакцию на 5 последних постов в канале и пришли скрин\n2️⃣ Напиши в комментах 3 факта о себе (один должен быть ложью)\n3️⃣ Сфоткай свой рабочий стол или место, где обычно сидишь",
    "12-10": "1️⃣ Придумай смешную подпись к последнему посту/кружочку в канале\n2️⃣ Посоветуй 1 фильм или аниме с зимним вайбом\n3️⃣ Нарисуй новогоднюю аватарку для канала (хоть в Paint, хоть на листке)",
    "12-11": "1️⃣ Напиши в комментах, откуда ты попал на этот канал\n2️⃣ Скинь фото самой странной или прикольной вещи в комнате\n3️⃣ Сними короткий ролик в TikTok/Shorts с #kurofl под зимний звук",
    "12-12": "1️⃣ Оставь коммент под постом только из 3 эмодзи твоего настроения\n2️⃣ Скинь мем, который гарантированно рассмешит авторов\n3️⃣ Сфоткай улицу или вид из своего окна прямо сейчас",
    "12-13": "1️⃣ Поделись, какой вкус чипсов или газировки считаешь легендарным\n2️⃣ Скинь скрин своих обоев на телефоне\n3️⃣ Перешли пост о розыгрыше другу в ЛС и скинь скрин его реакции",
    "12-14": "1️⃣ Напиши свой главный итог или фейл за 2026 год\n2️⃣ Скинь фото кружки с чаем, кофе или какао\n3️⃣ Сделай эдит или нарезку под новогодний трек для #kuroking",
    "12-15": "1️⃣ Напиши игру, в которую готов залипать все каникулы\n2️⃣ Скинь самое смешное фото из своей галереи\n3️⃣ Напиши #kurofl на снегу, стекле или бумажке на улице и сфоткай",
    "12-16": "1️⃣ Задай любой вопрос авторам в комментах под последним постом\n2️⃣ Скинь фото своего питомца (или чужого кота)\n3️⃣ Придумай идею для нового новогоднего стикера комьюнити",
    "12-17": "1️⃣ Напиши в комментах, как тебе наш новогодний движ\n2️⃣ Скинь любимый новогодний трек для праздничного вайба\n3️⃣ Сними TikTok/Shorts с #kuroking о том, как фармишь баллы",
    "12-18": "1️⃣ Напиши самую переоцененную вещь в мире\n2️⃣ Скинь фото своей вечерней атмосферы (гирлянды, ночник, монитор)\n3️⃣ Сделай репост любого поста канала в свой ТГК или сторис",
    "12-19": "1️⃣ Угадай, какой у автора любимый новогодний салат\n2️⃣ Скинь скрин самой старой смешной картинки из галереи\n3️⃣ Слепи мини-снеговика (из снега, бумаги, пластилина или носков)",
    "12-20": "1️⃣ Напиши, какую суперспособность хотел бы на 1 день\n2️⃣ Скинь фото того, что ты сейчас ешь или пьешь\n3️⃣ Сделай мем про участников нашего розыгрыша",
    "12-21": "1️⃣ Напиши 1 вещь, которую нужно успеть сделать до 31 декабря\n2️⃣ Посоветуй аниме, книгу или YouTube-канал на вечер\n3️⃣ Скинь фото зимней улицы или новогодних витрин",
    "12-22": "1️⃣ Напиши, с кем и где планируешь встречать Новый год\n2️⃣ Скинь фото новогодней ёлки (своей, в ТЦ или на улице)\n3️⃣ Сними TikTok с #kurofl под новогодний ремикс",
    "12-23": "1️⃣ Напиши самую абсурдную новогоднюю примету\n2️⃣ Скинь скрин своего экранного времени за сегодня\n3️⃣ Нарисуй поздравительную открытку для канала",
    "12-24": "1️⃣ Опиши весь свой 2026 год одним предложением\n2️⃣ Скинь фото самого вкусного зимнего блюда или сладости\n3️⃣ Скинь скрин своего любимого поста в канале за этот месяц",
    "12-25": "1️⃣ Напиши, какой подарок в детстве запомнился больше всего (Сегодня включен Туман войны!)\n2️⃣ Скинь фото в новогодней шапке, мишуре или зимнем прикиде\n3️⃣ Залей ролик с #kuroking — таблица скрыта, вырывайся в топ!",
    "12-26": "1️⃣ Напиши пожелание самому себе на 2027 год\n2️⃣ Скинь смешной новогодний мем про оливье и мандарины\n3️⃣ Скинь скрин своего стрика в Duolingo или любой игре",
    "12-27": "1️⃣ Напиши топ-3 трека для новогодней ночи\n2️⃣ Скинь фото своего новогоднего лука или покупки с ВБ\n3️⃣ Сделай репост канала в свой ТГК или чат с друзьями",
    "12-28": "1️⃣ Напиши, за что ты благодарен 2026 году\n2️⃣ Скинь фото украшенной комнаты или рабочего места\n3️⃣ Сними TikTok с #kurofl — до финала осталось 3 дня!",
    "12-29": "1️⃣ Напиши, во сколько планируешь лечь спать 1 января\n2️⃣ Скинь фото своего любимого напитка на праздник\n3️⃣ Сделай мем про скрытый лидерборд и борьбу за топ-3",
    "12-30": "1️⃣ Напиши, что бы ты сказал себе в январе 2026 года\n2️⃣ Скинь фото предновогодней суеты или закупки продуктов\n3️⃣ Залей финальный ролик с #kuroking перед закрытием таблицы",
    "12-31": "1️⃣ Напиши большое новогоднее поздравление для сквада и всех участников!\n2️⃣ Скинь фото новогоднего стола или подготовки к курантам\n3️⃣ Сделай финальный мем о том, как ты выживал в этом марафоне до 1 января",
}

# ====================== ЛОГИРОВАНИЕ ======================
logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("newyear_bot")

# ====================== УТИЛИТЫ ВРЕМЕНИ ======================
def now_msk() -> datetime:
    return datetime.now(MSK)

def today_msk_str() -> str:
    return now_msk().strftime("%Y-%m-%d")

def preset_key() -> str:
    return now_msk().strftime("%m-%d")

def is_game_active() -> bool:
    return GAME_START <= now_msk() < GAME_END

def is_fog() -> bool:
    return now_msk() >= FOG_START

def fmt_points(val: float) -> str:
    return str(round(val, 1))

# ====================== ХЭШИ ИЗОБРАЖЕНИЙ ======================
def phash(img_bytes: bytes) -> str:
    try:
        im = Image.open(io.BytesIO(img_bytes)).convert("L").resize((8, 8))
        pixels = list(im.getdata())
        avg = sum(pixels) / len(pixels)
        bits = "".join("1" if p > avg else "0" for p in pixels)
        return hex(int(bits, 2))[2:].zfill(16)
    except Exception:
        return ""

def hamming(h1: str, h2: str) -> int:
    if not h1 or not h2:
        return 999
    return bin(int(h1, 16) ^ int(h2, 16)).count("1")

# ====================== БАЗА ДАННЫХ ======================
class Database:
    def __init__(self, path: str):
        self.path = path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self):
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL")
        await self.init_schema()

    async def close(self):
        if self._conn:
            await self._conn.close()

    async def init_schema(self):
        await self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                anon_name TEXT,
                is_anon INTEGER DEFAULT 0,
                points REAL DEFAULT 0.0,
                last_update REAL DEFAULT 0.0,
                referrer_id INTEGER DEFAULT NULL,
                ref_paid INTEGER DEFAULT 0,
                last_spin REAL DEFAULT 0.0,
                is_sub INTEGER DEFAULT 1,
                streak INTEGER DEFAULT 0,
                last_task_time REAL DEFAULT 0.0,
                daily_date TEXT DEFAULT '',
                daily_mask TEXT DEFAULT '000',
                chat_count_today INTEGER DEFAULT 0,
                last_chat_time REAL DEFAULT 0.0,
                last_repost_time REAL DEFAULT 0.0,
                ref_penalized INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS used_content (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                ctype TEXT,
                val TEXT
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
        """)
        await self._conn.commit()

    async def get_user(self, user_id: int):
        cur = await self._conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        return await cur.fetchone()

    async def ensure_user(self, user_id: int, username: str, full_name: str, referrer_id: int | None = None):
        row = await self.get_user(user_id)
        if row:
            return row
        anon = f"{random.choice(['Снежный Лис', 'Тайный Санта', 'Ледяной Волк', 'Мандариновый Кот', 'Ночной Эльф', 'Северный Олень', 'Морозный Призрак', 'Зимний Самурай'])} #{random.randint(100, 999)}"
        await self._conn.execute(
            "INSERT INTO users(user_id, username, full_name, anon_name, referrer_id) VALUES(?,?,?,?,?)",
            (user_id, username, full_name, anon, referrer_id),
        )
        await self._conn.commit()
        return await self.get_user(user_id)

    async def update(self, user_id: int, **fields):
        if not fields:
            return
        sets = ", ".join(f"{k}=?" for k in fields)
        vals = list(fields.values()) + [user_id]
        await self._conn.execute(f"UPDATE users SET {sets} WHERE user_id=?", vals)
        await self._conn.commit()

    async def add_points(self, user_id: int, delta: float):
        row = await self.get_user(user_id)
        if not row:
            return
        new_val = max(0.0, round(row["points"] + delta, 1))
        await self._conn.execute(
            "UPDATE users SET points=?, last_update=? WHERE user_id=?",
            (new_val, time.time(), user_id),
        )
        await self._conn.commit()

    async def get_setting(self, key: str) -> str | None:
        cur = await self._conn.execute("SELECT value FROM settings WHERE key=?", (key,))
        row = await cur.fetchone()
        return row["value"] if row else None

    async def set_setting(self, key: str, value: str):
        await self._conn.execute(
            "INSERT INTO settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        await self._conn.commit()

    async def used_exists(self, user_id: int, ctype: str, val: str) -> bool:
        cur = await self._conn.execute(
            "SELECT 1 FROM used_content WHERE user_id=? AND ctype=? AND val=? LIMIT 1",
            (user_id, ctype, val),
        )
        return (await cur.fetchone()) is not None

    async def used_similar_text(self, user_id: int, text: str, threshold: float = 0.75) -> bool:
        norm = re.sub(r"[^a-zа-яё0-9]", "", text.lower())
        cur = await self._conn.execute(
            "SELECT val FROM used_content WHERE user_id=? AND ctype='text'", (user_id,)
        )
        for row in await cur.fetchall():
            old = re.sub(r"[^a-zа-яё0-9]", "", row["val"].lower())
            if difflib.SequenceMatcher(None, norm, old).ratio() >= threshold:
                return True
        return False

    async def used_img_duplicate(self, user_id: int, h: str) -> bool:
        cur = await self._conn.execute(
            "SELECT val FROM used_content WHERE user_id=? AND ctype='img_hash'", (user_id,)
        )
        for row in await cur.fetchall():
            if hamming(h, row["val"]) <= 6:
                return True
        return False

    async def save_used(self, user_id: int, ctype: str, val: str):
        await self._conn.execute(
            "INSERT INTO used_content(user_id, ctype, val) VALUES(?,?,?)", (user_id, ctype, val)
        )
        await self._conn.commit()

    async def top_users(self, limit: int = 10):
        cur = await self._conn.execute(
            "SELECT * FROM users ORDER BY points DESC, last_update ASC LIMIT ?", (limit,)
        )
        return await cur.fetchall()

    async def all_sub_users(self):
        cur = await self._conn.execute("SELECT * FROM users WHERE is_sub=1")
        return await cur.fetchall()

    async def stats(self) -> dict:
        total = (await (await self._conn.execute("SELECT COUNT(*) c FROM users")).fetchone())["c"]
        subs = (await (await self._conn.execute("SELECT COUNT(*) c FROM users WHERE is_sub=1")).fetchone())["c"]
        refs = (await (await self._conn.execute("SELECT COUNT(*) c FROM users WHERE referrer_id IS NOT NULL AND ref_paid=1")).fetchone())["c"]
        done = (await (await self._conn.execute("SELECT COUNT(*) c FROM used_content")).fetchone())["c"]
        return {"total": total, "subs": subs, "refs": refs, "done": done}

db = Database(DB_PATH)

# ====================== GEMINI ======================
async def gemini_text(prompt: str) -> str | None:
    if not GEMINI_API_KEY:
        return None
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    headers = {"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY}
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as s:
            async with s.post(url, headers=headers, json=payload) as r:
                data = await r.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        logger.warning(f"Gemini text error: {e}")
        return None

async def gemini_json(prompt: str) -> dict | None:
    raw = await gemini_text(prompt + "\nОтветь ТОЛЬКО валидным JSON без пояснений.")
    if not raw:
        return None
    try:
        return json.loads(raw[raw.find("{") : raw.rfind("}") + 1])
    except Exception:
        return None

async def gemini_vision(prompt: str, img_bytes: bytes) -> dict | None:
    if not GEMINI_API_KEY:
        return None
    b64 = base64.b64encode(img_bytes).decode()
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    headers = {"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY}
    payload = {
        "contents": [{
            "parts": [
                {"text": prompt + "\nОтветь ТОЛЬКО валидным JSON."},
                {"inline_data": {"mime_type": "image/jpeg", "data": b64}},
            ]
        }]
    }
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as s:
            async with s.post(url, headers=headers, json=payload) as r:
                data = await r.json()
        raw = data["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(raw[raw.find("{") : raw.rfind("}") + 1])
    except Exception as e:
        logger.warning(f"Gemini vision error: {e}")
        return None

# ====================== ПРОВЕРКА ПОДПИСКИ ======================
async def check_subscription(bot: Bot, user_id: int) -> bool:
    for ch in CHANNELS:
        try:
            member = await bot.get_chat_member(ch["id"], user_id)
            if member.status not in ("member", "administrator", "creator"):
                return False
        except Exception:
            return False
    return True

def sub_keyboard():
    rows = [[InlineKeyboardButton(text=f"📢 {ch['name']}", url=ch["url"])] for ch in CHANNELS]
    rows.append([InlineKeyboardButton(text="✅ Я подписался", callback_data="check_sub")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

async def require_sub(bot: Bot, message: Message) -> bool:
    if message.from_user.id in ADMIN_IDS:
        return True
    if await check_subscription(bot, message.from_user.id):
        return True
    await message.answer(
        "⚠️ <b>Для участия подпишись на все каналы сквада:</b>\n\nПосле подписки нажми «✅ Я подписался».",
        reply_markup=sub_keyboard(),
    )
    return False

# ====================== ОГОНЁК ======================
def streak_mult(streak: int) -> float:
    if streak >= 10:
        return 2.0
    if streak >= 7:
        return 1.7
    if streak >= 5:
        return 1.5
    if streak >= 3:
        return 1.2
    if streak >= 1:
        return 1.1
    return 1.0

async def update_streak(user_id: int) -> int:
    row = await db.get_user(user_id)
    if not row:
        return 0
    now_ts = time.time()
    last_task = row["last_task_time"]
    last_dt = datetime.fromtimestamp(last_task, MSK) if last_task else None
    now_dt = datetime.fromtimestamp(now_ts, MSK)
    streak = row["streak"]

    if last_task and (now_ts - last_task) > 36 * 3600:
        streak = 0

    if last_dt is None or last_dt.date() < now_dt.date():
        streak += 1
    elif streak == 0:
        streak = 1

    await db.update(user_id, streak=streak, last_task_time=now_ts)
    return streak

# ====================== КЛАВИАТУРЫ ======================
def main_kb(user_id: int, is_anon: int) -> ReplyKeyboardMarkup:
    kb = [
        ["🔥 Сдать задание", "🎲 Барабан удачи"],
        ["📋 Задания дня", "🏆 Лидерборд"],
        ["👤 Мой профиль", "👥 Пригласить друга"],
        [f"🕶 Невидимка: {'ON' if is_anon else 'OFF'}", "💖 Поддержать автора"],
    ]
    if user_id in ADMIN_IDS:
        kb.append(["👑 Админ-панель"])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def cancel_kb():
    return ReplyKeyboardMarkup(keyboard=[["❌ Отмена"]], resize_keyboard=True)

def task_menu_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            ["🎬 TikTok / Shorts (+37 б.)"],
            ["📢 Репост в свой ТГК (+27 б.)"],
            ["📅 Ежедневное задание — 1 из 3 (+17 б.)"],
            ["⬅️ Назад"],
        ],
        resize_keyboard=True,
    )

def admin_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            ["📢 Отправить пост", "📋 Изменить 3 задания"],
            ["📣 Рассылка в личку", "💎 Начислить/Снять б."],
            ["🧹 Аудит и ТОП-итоги", "📊 Статистика бота"],
            ["⬅️ Назад"],
        ],
        resize_keyboard=True,
    )

# ====================== FSM ======================
class AdminStates(StatesGroup):
    post = State()
    daily_tasks = State()
    broadcast = State()
    points = State()

class TaskStates(StatesGroup):
    tiktok = State()
    repost = State()
    daily = State()

# ====================== РОУТЕР ======================
router = Router()

# ---------- /start ----------
async def grant_ref_bonus_if_pending(bot: Bot, user_id: int):
    row = await db.get_user(user_id)
    if not row:
        return
    if row["referrer_id"] and row["ref_paid"] == 0 and not row["ref_penalized"]:
        await db.update(user_id, ref_paid=1)
        await db.add_points(row["referrer_id"], REF_BONUS)
        try:
            await bot.send_message(
                row["referrer_id"],
                f"🎉 Твой друг подтвердил подписку! Тебе начислено <b>+{fmt_points(REF_BONUS)}</b> б.",
            )
        except Exception:
            pass

async def show_main_menu(bot: Bot, chat_id: int, user, ref_id: int | None = None):
    existing = await db.get_user(user.id)
    if not existing:
        await db.ensure_user(
            user.id, user.username or "", user.full_name or "",
            ref_id if ref_id and ref_id != user.id else None,
        )
    elif ref_id and ref_id != user.id:
        row = await db.get_user(user.id)
        if row["referrer_id"] is None:
            await db.update(user.id, referrer_id=ref_id)

    await grant_ref_bonus_if_pending(bot, user.id)

    row = await db.get_user(user.id)
    await bot.send_message(
        chat_id,
        f"🎄 <b>Добро пожаловать в новогодний марафон!</b>\n\n"
        f"Привет, <b>{html.escape(user.full_name)}</b>!\n"
        f"Фарми баллы, держи Огонёк и залетай в Топ-3!\n\n"
        f"🔥 Огонёк: <b>{row['streak']} дн.</b>\n"
        f"⭐ Баллы: <b>{fmt_points(row['points'])}</b>",
        reply_markup=main_kb(user.id, row["is_anon"]),
    )

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    args = message.text.split(maxsplit=1)
    payload = args[1] if len(args) > 1 else ""
    ref_id = None
    if payload.startswith("ref_"):
        try:
            ref_id = int(payload[4:])
        except ValueError:
            pass

    user = message.from_user

    existing = await db.get_user(user.id)
    if not existing:
        await db.ensure_user(
            user.id, user.username or "", user.full_name or "",
            ref_id if ref_id and ref_id != user.id else None,
        )
    elif ref_id and ref_id != user.id:
        row = await db.get_user(user.id)
        if row["referrer_id"] is None:
            await db.update(user.id, referrer_id=ref_id)

    if not await require_sub(message.bot, message):
        return

    if not is_game_active():
        if now_msk() >= GAME_END:
            await message.answer(
                "🏁 <b>Марафон завершён!</b>\n\nСмотри итоги на Twitch 1 января в 19:00 МСК.",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[[InlineKeyboardButton(text="🟣 Смотреть итоги на Twitch", url=TWITCH_URL)]]
                ),
            )
        else:
            await message.answer("⏳ Марафон стартует 8 декабря 2026 в 00:00 МСК. Жди!")
        return

    await show_main_menu(message.bot, message.chat.id, user)

# ---------- callback подписки ----------
@router.callback_query(F.data == "check_sub")
async def cb_check_sub(call: CallbackQuery):
    if await check_subscription(call.bot, call.from_user.id):
        try:
            await call.message.edit_text("✅ Подписка подтверждена! Добро пожаловать в марафон.")
        except Exception:
            pass
        await show_main_menu(call.bot, call.message.chat.id, call.from_user)
    else:
        await call.answer("❌ Ты ещё не подписан на все каналы!", show_alert=True)

# ---------- Сдать задание ----------
@router.message(F.text == "🔥 Сдать задание")
async def task_menu(message: Message, state: FSMContext):
    await state.clear()
    if not await require_sub(message.bot, message):
        return
    await message.answer(
        "💬 <b>Комменты и общение в наших чатах засчитываются автоматически каждые 2 часа!</b>\n\n"
        "Выбери задание:",
        reply_markup=task_menu_kb(),
    )

# ---------- Барабан ----------
@router.message(F.text == "🎲 Барабан удачи")
async def spin(message: Message):
    if not await require_sub(message.bot, message):
        return
    row = await db.get_user(message.from_user.id)
    if time.time() - row["last_spin"] < 86400:
        left = int(86400 - (time.time() - row["last_spin"]))
        await message.answer(f"⏳ Барабан будет доступен через <b>{left // 3600} ч {left % 3600 // 60} мин</b>.")
        return

    msg = await message.answer("🎰 <b>Барабан крутится...</b>\n\n[ ⚪️ | ⚪️ | ⚪️ ]")
    await asyncio.sleep(0.7)
    await msg.edit_text("🎰 <b>Барабан крутится...</b>\n\n[ 🍋 | ⭐️ | 🍒 ]")
    await asyncio.sleep(0.7)
    reward = random.choice([4, 5, 6, 7, 8, 9, 11, 13, 19])
    await msg.edit_text(
        f"🎉 <b>Выпало {reward} баллов!</b>\n\nБарабан снова доступен через 24 часа.",
    )
    await db.add_points(message.from_user.id, reward)
    await db.update(message.from_user.id, last_spin=time.time())

# ---------- Задания дня ----------
@router.message(F.text == "📋 Задания дня")
async def daily_tasks(message: Message):
    if not await require_sub(message.bot, message):
        return
    key = preset_key()
    custom = await db.get_setting("custom_daily_text")
    custom_date = await db.get_setting("custom_daily_date")
    tasks = custom if (custom and custom_date == today_msk_str()) else DAILY_PRESETS.get(key, "Задания на сегодня ещё не добавлены.")
    await message.answer(
        f"📅 <b>Задания на {today_msk_str()}:</b>\n\n{html.escape(tasks)}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔥 Сдать задание", callback_data="open_tasks")]]),
    )

@router.callback_query(F.data == "open_tasks")
async def cb_open_tasks(call: CallbackQuery):
    await call.message.answer("Выбери задание:", reply_markup=task_menu_kb())
    await call.answer()

# ---------- Лидерборд ----------
@router.message(F.text == "🏆 Лидерборд")
async def leaderboard(message: Message):
    if not await require_sub(message.bot, message):
        return
    user_id = message.from_user.id
    row = await db.get_user(user_id)
    if is_fog() and user_id not in ADMIN_IDS:
        await message.answer(
            f"🌫 <b>Включен Туман войны!</b>\n\n"
            f"С 25 декабря таблица лидеров скрыта до самого стрима, чтобы сохранить интригу.\n\n"
            f"⭐ Твои баллы: <b>{fmt_points(row['points'])}</b>\n"
            f"🔥 Огонёк: <b>{row['streak']} дн.</b>",
        )
        return

    top = await db.top_users(10)
    lines = ["🏆 <b>Топ-10 марафона:</b>\n"]
    for i, u in enumerate(top, 1):
        name = u["anon_name"] if u["is_anon"] else html.escape(u["full_name"] or "Игрок")
        lines.append(f"{i}. {name} — <b>{fmt_points(u['points'])}</b> б. (🔥 {u['streak']} дн.)")
    await message.answer("\n".join(lines))

# ---------- Профиль ----------
@router.message(F.text == "👤 Мой профиль")
async def profile(message: Message):
    if not await require_sub(message.bot, message):
        return
    row = await db.get_user(message.from_user.id)
    name = row["anon_name"] if row["is_anon"] else html.escape(row["full_name"] or "Игрок")
    await message.answer(
        f"👤 <b>Твой профиль</b>\n\n"
        f"Имя: <b>{name}</b>\n"
        f"🆔 <code>{row['user_id']}</code>\n"
        f"⭐ Баллы: <b>{fmt_points(row['points'])}</b>\n"
        f"🔥 Огонёк: <b>{row['streak']} дн.</b> (×{streak_mult(row['streak'])})\n"
        f"📅 Заданий сегодня: <b>{row['daily_mask'].count('1')}/3</b>\n"
        f"💬 Актив в чате сегодня: <b>{row['chat_count_today']}/4</b>",
    )

# ---------- Пригласить ----------
@router.message(F.text == "👥 Пригласить друга")
async def invite(message: Message):
    if not await require_sub(message.bot, message):
        return
    me = await message.bot.get_me()
    link = f"https://t.me/{me.username}?start=ref_{message.from_user.id}"
    await message.answer(
        f"👥 <b>Твоя реферальная ссылка:</b>\n\n<code>{link}</code>\n\n"
        f"За каждого друга, который подпишется на все каналы, ты получишь <b>+{fmt_points(REF_BONUS)}</b> б.\n"
        f"⚠️ Если друг отпишется — бонус снимется."
    )

# ---------- Невидимка ----------
@router.message(F.text.startswith("🕶 Невидимка:"))
async def toggle_anon(message: Message):
    if not await require_sub(message.bot, message):
        return
    row = await db.get_user(message.from_user.id)
    new_val = 0 if row["is_anon"] else 1
    await db.update(message.from_user.id, is_anon=new_val)
    await message.answer(
        f"🕶 Режим невидимки: <b>{'ON' if new_val else 'OFF'}</b>",
        reply_markup=main_kb(message.from_user.id, new_val),
    )

# ---------- Поддержать ----------
@router.message(F.text == "💖 Поддержать автора")
async def support(message: Message):
    await message.answer(
        f"💖 <b>Спасибо за поддержку!</b>\n\n<align=center><a href='{DA_LINK}'>DonationAlerts</a></align>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💖 Поддержать", url=DA_LINK)]]),
    )

# ---------- Автоматический учет чата ----------
@router.message(F.chat.id.in_(CHAT_IDS), F.text)
async def auto_chat(message: Message):
    if not message.text or message.from_user.is_bot or message.forward_from or message.forward_from_chat:
        return
    if not is_game_active():
        return
    uid = message.from_user.id
    if uid in ADMIN_IDS:
        return
    row = await db.get_user(uid)
    if not row or not row["is_sub"]:
        return
    now_ts = time.time()
    today = today_msk_str()
    if row["chat_count_today"] >= 4:
        return
    if now_ts - row["last_chat_time"] < 7200:
        return
    text = message.text.strip()
    if len(text) < 15 or "http" in text.lower() or "t.me" in text.lower():
        return
    if await db.used_similar_text(uid, text):
        return

    verdict = await gemini_json(
        f'Оцени сообщение из чата Telegram-канала. Это живое осмысленное общение/комментарий по теме или искусственный спам/набор символов? Сообщение: "{text}". Ответь JSON: {{"ok": true/false}}'
    )
    if not verdict or not verdict.get("ok"):
        return

    await db.save_used(uid, "text", text)
    streak = await update_streak(uid)
    added = round(CHAT_POINTS * streak_mult(streak), 1)
    await db.add_points(uid, added)
    count = row["chat_count_today"] + 1 if row["daily_date"] == today else 1
    await db.update(uid, chat_count_today=count, last_chat_time=now_ts, daily_date=today)
    try:
        await message.bot.send_message(
            uid,
            f"💬 Твой актив в чате засчитан! +{fmt_points(added)} б. (🔥 Огонёк: {streak} дн.)",
        )
    except Exception:
        pass

# ---------- FSM: TikTok ----------
@router.message(F.text == "🎬 TikTok / Shorts (+37 б.)")
async def task_tiktok_start(message: Message, state: FSMContext):
    if not await require_sub(message.bot, message):
        return
    await state.set_state(TaskStates.tiktok)
    await message.answer("🔗 Пришли ссылку на TikTok / Shorts с хештегом <b>#kurofl</b> или <b>#kuroking</b>:", reply_markup=cancel_kb())

@router.message(TaskStates.tiktok, F.text == "❌ Отмена")
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    row_now = await db.get_user(message.from_user.id)
    await message.answer("Отменено.", reply_markup=main_kb(message.from_user.id, row_now["is_anon"] if row_now else 0))

@router.message(TaskStates.tiktok, F.text)
async def task_tiktok_handle(message: Message, state: FSMContext):
    uid = message.from_user.id
    url = message.text.strip()
    clean = url.split("?")[0]
    if not clean.startswith("http"):
        await message.answer("❌ Нужна ссылка (http...).")
        return
    if await db.used_exists(uid, "link", clean):
        await message.answer("❌ Эта ссылка уже сдана.")
        return
    hashtag_ok = False
    try:
        async with aiohttp.ClientSession(headers={"User-Agent": USER_AGENT}) as s:
            async with s.get(url, timeout=15) as r:
                page = await r.text(errors="ignore")
        if "#kurofl" in page.lower() or "#kuroking" in page.lower():
            hashtag_ok = True
    except Exception:
        pass
    if not hashtag_ok:
        await message.answer("❌ Хештег #kurofl или #kuroking не найден в описании. Проверь, что профиль открыт.")
        return
    await db.save_used(uid, "link", clean)
    streak = await update_streak(uid)
    added = round(TIKTOK_POINTS * streak_mult(streak), 1)
    await db.add_points(uid, added)
    await state.clear()
    row_now = await db.get_user(uid)
    await message.answer(f"✅ TikTok засчитан! +{fmt_points(added)} б. (🔥 Огонёк: {streak} дн.)", reply_markup=main_kb(uid, row_now["is_anon"] if row_now else 0))

# ---------- FSM: Репост ----------
@router.message(F.text == "📢 Репост в свой ТГК (+27 б.)")
async def task_repost_start(message: Message, state: FSMContext):
    if not await require_sub(message.bot, message):
        return
    row = await db.get_user(message.from_user.id)
    if time.time() - row["last_repost_time"] < 259200:
        left = int(259200 - (time.time() - row["last_repost_time"]))
        await message.answer(f"⏳ Репост будет доступен через <b>{left // 3600} ч {left % 3600 // 60} мин</b>.")
        return
    await state.set_state(TaskStates.repost)
    await message.answer(
        "📢 Пришли ссылку на пост с репостом <b>(https://t.me/...)</b> ИЛИ скриншот репоста.",
        reply_markup=cancel_kb(),
    )

@router.message(TaskStates.repost, F.text == "❌ Отмена")
async def cancel_repost(message: Message, state: FSMContext):
    await state.clear()
    row_now = await db.get_user(message.from_user.id)
    await message.answer("Отменено.", reply_markup=main_kb(message.from_user.id, row_now["is_anon"] if row_now else 0))

@router.message(TaskStates.repost, F.text)
async def repost_link(message: Message, state: FSMContext):
    uid = message.from_user.id
    url = message.text.strip()
    if not url.startswith("https://t.me"):
        await message.answer("❌ Нужна ссылка вида https://t.me/...")
        return
    if await db.used_exists(uid, "link", url):
        await message.answer("❌ Эта ссылка уже сдана.")
        return
    ok = False
    try:
        async with aiohttp.ClientSession(headers={"User-Agent": USER_AGENT}) as s:
            async with s.get(url, timeout=15) as r:
                page = await r.text(errors="ignore")
        page_low = page.lower()
        if "kuro" in page_low or any(ch["name"].lower() in page_low for ch in CHANNELS):
            ok = True
    except Exception:
        pass
    if not ok:
        await message.answer("❌ Не удалось подтвердить репост канала. Проверь ссылку или пришли скриншот.")
        return
    await db.save_used(uid, "link", url)
    streak = await update_streak(uid)
    added = round(REPOST_POINTS * streak_mult(streak), 1)
    await db.add_points(uid, added)
    await db.update(uid, last_repost_time=time.time())
    await state.clear()
    row_now = await db.get_user(uid)
    await message.answer(f"✅ Репост засчитан! +{fmt_points(added)} б. (🔥 Огонёк: {streak} дн.)", reply_markup=main_kb(uid, row_now["is_anon"] if row_now else 0))

@router.message(TaskStates.repost, F.photo)
async def repost_photo(message: Message, state: FSMContext):
    uid = message.from_user.id
    photo = message.photo[-1]
    file = await message.bot.get_file(photo.file_id)
    buf = io.BytesIO()
    await message.bot.download_file(file.file_path, buf)
    img = buf.getvalue()
    h = phash(img)
    if not h or await db.used_img_duplicate(uid, h):
        await message.answer("❌ Этот скриншот уже был использован.")
        return
    verdict = await gemini_vision(
        "На скриншоте должен быть репост поста нашего Telegram-канала (kuro.king или kuro.fl) в другой ТГК или чат. Это действительно репост? JSON: {\"ok\": true/false}",
        img,
    )
    if not verdict or not verdict.get("ok"):
        await message.answer("❌ Не удалось подтвердить репост на скрине. Пришли ссылку на пост или другой скриншот.")
        return
    await db.save_used(uid, "img_hash", h)
    streak = await update_streak(uid)
    added = round(REPOST_POINTS * streak_mult(streak), 1)
    await db.add_points(uid, added)
    await db.update(uid, last_repost_time=time.time())
    await state.clear()
    row_now = await db.get_user(uid)
    await message.answer(f"✅ Репост по скриншоту засчитан! +{fmt_points(added)} б. (🔥 Огонёк: {streak} дн.)", reply_markup=main_kb(uid, row_now["is_anon"] if row_now else 0))

# ---------- FSM: Ежедневка ----------
@router.message(F.text == "📅 Ежедневное задание — 1 из 3 (+17 б.)")
async def daily_start(message: Message, state: FSMContext):
    if not await require_sub(message.bot, message):
        return
    await state.set_state(TaskStates.daily)
    key = preset_key()
    custom = await db.get_setting("custom_daily_text")
    custom_date = await db.get_setting("custom_daily_date")
    tasks = custom if (custom and custom_date == today_msk_str()) else DAILY_PRESETS.get(key, "Задания не найдены.")
    await message.answer(
        f"📅 <b>Задания на сегодня:</b>\n\n{html.escape(tasks)}\n\n"
        f"Пришли скриншот/фото или текстовый ответ.",
        reply_markup=cancel_kb(),
    )

@router.message(TaskStates.daily, F.text == "❌ Отмена")
async def cancel_daily(message: Message, state: FSMContext):
    await state.clear()
    row_now = await db.get_user(message.from_user.id)
    await message.answer("Отменено.", reply_markup=main_kb(message.from_user.id, row_now["is_anon"] if row_now else 0))

@router.message(TaskStates.daily, F.text | F.photo)
async def daily_handle(message: Message, state: FSMContext):
    uid = message.from_user.id
    row = await db.get_user(uid)
    today = today_msk_str()
    if row["daily_date"] != today:
        await db.update(uid, daily_date=today, daily_mask="000")
        row = await db.get_user(uid)

    key = preset_key()
    custom = await db.get_setting("custom_daily_text")
    custom_date = await db.get_setting("custom_daily_date")
    tasks_text = custom if (custom and custom_date == today) else DAILY_PRESETS.get(key, "")

    text_val = message.text or message.caption or ""
    img_bytes = None
    if message.photo:
        file = await message.bot.get_file(message.photo[-1].file_id)
        buf = io.BytesIO()
        await message.bot.download_file(file.file_path, buf)
        img_bytes = buf.getvalue()
        h = phash(img_bytes)
        if not h or await db.used_img_duplicate(uid, h):
            await message.answer("❌ Это изображение уже было использовано.")
            return
        content_for_check = "[изображение]"
    else:
        if len(text_val) < 5:
            await message.answer("❌ Слишком короткий ответ.")
            return
        if await db.used_similar_text(uid, text_val):
            await message.answer("❌ Похожий ответ уже был.")
            return
        content_for_check = text_val

    prompt = (
        f"Ты судья новогоднего розыгрыша. Вот 3 задания на сегодня:\n{tasks_text}\n"
        f"Игрок прислал ответ: {content_for_check}\n"
        f'Определи, какому из 3 заданий (1, 2 или 3) соответствует ответ и является ли он честным выполнением (не спам, не черный экран). '
        f'Ответь строго JSON: {{"approved": true/false, "task_num": 1, "reply": "короткий дружелюбный ответ игроку (1 предложение)"}}'
    )

    if img_bytes:
        verdict = await gemini_vision(prompt, img_bytes)
    else:
        verdict = await gemini_json(prompt)

    if not verdict:
        for adm in ADMIN_IDS:
            try:
                await message.bot.send_message(
                    adm,
                    f"⚠️ Gemini недоступен. Ручная проверка ежедневки от @{message.from_user.username or uid}:\n{content_for_check[:500]}",
                )
            except Exception:
                pass
        await message.answer("⏳ Не удалось автоматически проверить. Отчёт отправлен админам, ожидай.")
        return

    if not verdict.get("approved"):
        await message.answer(f"❌ Не засчитано: {html.escape(verdict.get('reply', 'попробуй ещё раз'))}")
        return

    task_num = int(verdict.get("task_num", 1))
    if task_num < 1 or task_num > 3:
        task_num = 1
    bit = task_num - 1
    mask = list(row["daily_mask"].ljust(3, "0"))
    if mask[bit] == "1":
        await message.answer(f"❌ Задание №{task_num} сегодня уже сдано! Выбери другое.")
        return
    mask[bit] = "1"
    new_mask = "".join(mask)

    if img_bytes:
        await db.save_used(uid, "img_hash", phash(img_bytes))
    else:
        await db.save_used(uid, "text", text_val)

    streak = await update_streak(uid)
    added = round(DAILY_POINTS * streak_mult(streak), 1)
    await db.add_points(uid, added)
    await db.update(uid, daily_mask=new_mask, daily_date=today)
    await state.clear()
    row_now = await db.get_user(uid)
    await message.answer(
        f"✅ {html.escape(verdict.get('reply', 'Засчитано!'))}\n"
        f"➕ <b>+{fmt_points(added)}</b> б. (🔥 Огонёк: {streak} дн.)\n"
        f"📅 Сегодня сдано: <b>{new_mask.count('1')}/3</b>",
        reply_markup=main_kb(uid, row_now["is_anon"] if row_now else 0),
    )

# ====================== АДМИН-ПАНЕЛЬ ======================
@router.message(F.text == "👑 Админ-панель", F.from_user.id.in_(ADMIN_IDS))
async def admin_panel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("👑 <b>Админ-панель</b>", reply_markup=admin_kb())

@router.message(F.text == "⬅️ Назад")
async def back(message: Message, state: FSMContext):
    await state.clear()
    row = await db.get_user(message.from_user.id)
    await message.answer("Главное меню", reply_markup=main_kb(message.from_user.id, row["is_anon"] if row else 0))

# ---------- Отправить пост ----------
@router.message(F.text == "📢 Отправить пост", F.from_user.id.in_(ADMIN_IDS))
async def admin_post_start(message: Message, state: FSMContext):
    await state.set_state(AdminStates.post)
    await message.answer("Пришли пост (текст/фото/видео/кружок) для публикации во все каналы:", reply_markup=cancel_kb())

@router.message(AdminStates.post, F.text == "❌ Отмена")
async def admin_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Отменено.", reply_markup=admin_kb())

@router.message(AdminStates.post)
async def admin_post_send(message: Message, state: FSMContext):
    me = await message.bot.get_me()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🎄 Участвовать в розыгрыше", url=f"https://t.me/{me.username}?start=post")]]
    )
    sent = 0
    for ch in CHANNELS:
        try:
            await message.bot.copy_message(
                chat_id=ch["id"],
                from_chat_id=message.chat.id,
                message_id=message.message_id,
                reply_markup=kb,
            )
            sent += 1
        except Exception as e:
            logger.warning(f"Post to {ch['id']} failed: {e}")
    await state.clear()
    await message.answer(f"✅ Опубликовано в {sent}/{len(CHANNELS)} каналов.", reply_markup=admin_kb())

# ---------- Изменить 3 задания ----------
@router.message(F.text == "📋 Изменить 3 задания", F.from_user.id.in_(ADMIN_IDS))
async def admin_daily_start(message: Message, state: FSMContext):
    await state.set_state(AdminStates.daily_tasks)
    await message.answer("Пришли 3 задания на сегодня (каждое с новой строки):", reply_markup=cancel_kb())

@router.message(AdminStates.daily_tasks, F.text == "❌ Отмена")
async def admin_cancel2(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Отменено.", reply_markup=admin_kb())

@router.message(AdminStates.daily_tasks, F.text)
async def admin_daily_save(message: Message, state: FSMContext):
    await db.set_setting("custom_daily_date", today_msk_str())
    await db.set_setting("custom_daily_text", message.text.strip())
    await state.clear()
    await message.answer("✅ Задания на сегодня обновлены.", reply_markup=admin_kb())

# ---------- Рассылка ----------
@router.message(F.text == "📣 Рассылка в личку", F.from_user.id.in_(ADMIN_IDS))
async def admin_broadcast_start(message: Message, state: FSMContext):
    await state.set_state(AdminStates.broadcast)
    await message.answer("Пришли пост для рассылки всем игрокам:", reply_markup=cancel_kb())

@router.message(AdminStates.broadcast, F.text == "❌ Отмена")
async def admin_cancel3(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Отменено.", reply_markup=admin_kb())

@router.message(AdminStates.broadcast)
async def admin_broadcast_send(message: Message, state: FSMContext):
    users = await db.all_sub_users()
    ok = fail = 0
    for u in users:
        try:
            await message.bot.copy_message(u["user_id"], message.chat.id, message.message_id)
            ok += 1
            await asyncio.sleep(0.05)
        except TelegramForbiddenError:
            fail += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
            fail += 1
        except Exception:
            fail += 1
    await state.clear()
    await message.answer(f"📣 Рассылка: ✅ {ok} | ❌ {fail}", reply_markup=admin_kb())

# ---------- Начислить/Снять ----------
@router.message(F.text == "💎 Начислить/Снять б.", F.from_user.id.in_(ADMIN_IDS))
async def admin_points_start(message: Message, state: FSMContext):
    await state.set_state(AdminStates.points)
    await message.answer("Введи user_id (или @username) и сумму, например: <code>123456789 +50</code>", reply_markup=cancel_kb())

@router.message(AdminStates.points, F.text == "❌ Отмена")
async def admin_cancel4(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Отменено.", reply_markup=admin_kb())

@router.message(AdminStates.points, F.text)
async def admin_points_apply(message: Message, state: FSMContext):
    parts = message.text.split()
    if len(parts) != 2:
        await message.answer("Формат: <code>user_id +50</code>")
        return
    target, delta_s = parts
    try:
        delta = float(delta_s.replace(",", "."))
    except ValueError:
        await message.answer("Сумма должна быть числом.")
        return
    row = None
    if target.startswith("@"):
        async with db._conn.execute("SELECT * FROM users WHERE username=?", (target[1:],)) as cur:
            row = await cur.fetchone()
    else:
        row = await db.get_user(int(target))
    if not row:
        await message.answer("❌ Игрок не найден.")
        return
    await db.add_points(row["user_id"], delta)
    await state.clear()
    await message.answer(f"✅ {row['user_id']}: {'+' if delta > 0 else ''}{fmt_points(delta)} б.", reply_markup=admin_kb())

# ---------- Аудит и ТОП ----------
@router.message(F.text == "🧹 Аудит и ТОП-итоги", F.from_user.id.in_(ADMIN_IDS))
async def admin_audit(message: Message):
    users = await db.all_sub_users()
    lost = 0
    for u in users:
        if not await check_subscription(message.bot, u["user_id"]):
            await db.update(u["user_id"], is_sub=0, streak=0)
            await db.add_points(u["user_id"], -UNSUB_PENALTY)
            lost += 1
            if u["referrer_id"] and u["ref_paid"] == 1 and not u["ref_penalized"]:
                await db.add_points(u["referrer_id"], -REF_BONUS)
                await db.update(u["user_id"], ref_penalized=1, ref_paid=0)
            try:
                await message.bot.send_message(u["user_id"], f"⚠️ Ты отписался от каналов! Штраф −{fmt_points(UNSUB_PENALTY)} б. Вернись в каналы, чтобы продолжить.")
            except Exception:
                pass
    top = await db.top_users(10)
    lines = [f"🧹 Аудит завершён. Отписок: {lost}\n\n🏆 <b>Топ-10:</b>"]
    for i, u in enumerate(top, 1):
        lines.append(f"{i}. <a href='tg://user?id={u['user_id']}'>{html.escape(u['full_name'] or 'Игрок')}</a> (@{u['username'] or '—'}) — <b>{fmt_points(u['points'])}</b> б.")
    await message.answer("\n".join(lines))

# ---------- Статистика ----------
@router.message(F.text == "📊 Статистика бота", F.from_user.id.in_(ADMIN_IDS))
async def admin_stats(message: Message):
    s = await db.stats()
    await message.answer(
        f"📊 <b>Статистика</b>\n\n"
        f"👥 Всего игроков: <b>{s['total']}</b>\n"
        f"✅ Активных подписчиков: <b>{s['subs']}</b>\n"
        f"🔗 Рефералов (оплачено): <b>{s['refs']}</b>\n"
        f"📝 Выполнено заданий: <b>{s['done']}</b>",
        reply_markup=admin_kb(),
    )

# ====================== ФОНОВЫЕ ЗАДАЧИ ======================
async def background_sub_check(bot: Bot):
    while True:
        await asyncio.sleep(900)
        try:
            users = await db.all_sub_users()
            for u in users:
                if not await check_subscription(bot, u["user_id"]):
                    await db.update(u["user_id"], is_sub=0, streak=0)
                    await db.add_points(u["user_id"], -UNSUB_PENALTY)
                    if u["referrer_id"] and u["ref_paid"] == 1 and not u["ref_penalized"]:
                        await db.add_points(u["referrer_id"], -REF_BONUS)
                        await db.update(u["user_id"], ref_penalized=1, ref_paid=0)
                    try:
                        await bot.send_message(u["user_id"], f"⚠️ Обнаружена отписка! Штраф −{fmt_points(UNSUB_PENALTY)} б. Вернись в каналы!")
                    except Exception:
                        pass
        except Exception as e:
            logger.error(f"Sub check error: {e}")

async def background_final(bot: Bot):
    while True:
        if now_msk() >= GAME_END and await db.get_setting("game_status") != "finished":
            await db.set_setting("game_status", "finished")
            top = await db.top_users(10)
            lines = ["🏁 <b>МАРАФОН ЗАВЕРШЁН!</b>\n\n🏆 <b>Топ-3 победителей:</b>"]
            for i, u in enumerate(top[:3], 1):
                lines.append(
                    f"{i}. <a href='tg://user?id={u['user_id']}'>{html.escape(u['full_name'] or 'Игрок')}</a> "
                    f"(@{u['username'] or '—'}) — <b>{fmt_points(u['points'])}</b> б."
                )
            lines.append("\n📋 <b>Резерв (4–10):</b>")
            for i, u in enumerate(top[3:], 4):
                lines.append(f"{i}. <a href='tg://user?id={u['user_id']}'>{html.escape(u['full_name'] or 'Игрок')}</a> — {fmt_points(u['points'])} б.")
            text = "\n".join(lines)
            for adm in ADMIN_IDS:
                try:
                    await bot.send_message(adm, text)
                except Exception:
                    pass
            break
        await asyncio.sleep(60)

# ====================== MAIN ======================
async def main():
    await db.connect()

    # Настройка сессии с поддержкой прокси (если указан в .env)
    proxy_url = os.getenv("PROXY_URL")
    if proxy_url:
        session = AiohttpSession(proxy=proxy_url)
        logger.info(f"Используется прокси: {proxy_url}")
    else:
        session = AiohttpSession()

    bot = Bot(
        token=BOT_TOKEN,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    asyncio.create_task(background_sub_check(bot))
    asyncio.create_task(background_final(bot))

    logger.info("🚀 Бот запущен")
    try:
        await dp.start_polling(bot)
    finally:
        await db.close()
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())