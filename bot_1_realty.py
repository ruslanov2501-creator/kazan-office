import os
import sys
import subprocess
from pathlib import Path
from datetime import datetime

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

BASE = Path(__file__).resolve().parent
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ADMIN_ID = int(os.environ["TELEGRAM_ADMIN_ID"])
CHANNEL_ID = os.environ["TELEGRAM_CHANNEL_ID"]
GROUP_ID = os.environ.get("TELEGRAM_GROUP_ID", "")

groq_client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)
MODEL = "openai/gpt-oss-120b"

PUBLISH_WORDS = {"публикуй", "опубликуй", "опубликовать", "выложи", "в канал", "публикация"}
STATUS_WORDS = {"статус", "состояние", "как дела"}
PRICES_WORDS = {"цены", "справочник", "проверь цены"}
HELP_WORDS = {"помощь", "help", "команды", "что умеешь"}
PING_WORDS = {"пинг", "проверка", "связь"}
REFINE_PREFIXES = ("переделай:", "поправь:", "исправь:", "измени:")

GREETING_WORDS = {"привет", "здравствуйте", "добрый день", "добрый вечер", "доброе утро", "хай"}
HOT_LEAD_WORDS = {
    "хочу купить", "хочу снять", "хочу продать", "сколько стоит",
    "можно посмотреть", "есть варианты", "интересно", "позвоните",
    "напишите", "какая цена", "почём", "почем", "свободна ли",
    "можно ли", "актуально", "ещё есть", "еще есть",
}

CALL_TO_ACTION = "Задайте свой вопрос или поделитесь своим мнением — нам это важно."

COMMANDS_HINT = (
    "━━━━━━━━━━━━━━━━━━\n"
    "📌 Доступные действия:\n"
    "• публикуй — опубликовать последний пост в канал\n"
    "• переделай: <что менять> — исправить последний пост\n"
    "• статус — состояние системы\n"
    "• цены — проверить справочник цен\n"
    "• помощь — полный список\n"
    "• или просто напишите тему — сгенерирую пост"
)


def is_owner(update: Update) -> bool:
    if update.effective_user is None:
        return False
    return update.effective_user.id == ADMIN_ID


def extract_post_from_stdout(output: str) -> str:
    marker = "--- ГОТОВЫЙ ПОСТ ---"
    if marker in output:
        post_text = output.split(marker, 1)[1]
        post_text = post_text.split("Сохранено в:")[0].strip()
    else:
        post_text = output.strip()
    if len(post_text) > 3500:
        post_text = post_text[:3500] + "\n\n[...обрезано...]"
    return post_text


def get_last_post_path():
    output_dir = BASE / "output"
    if not output_dir.exists():
        return None
    files = sorted(output_dir.glob("*.txt"), key=lambda p: p.stat().st_mtime)
    if not files:
        return None
    return files[-1]


def get_last_post_text():
    p = get_last_post_path()
    if not p:
        return None
    return p.read_text(encoding="utf-8").strip()


def save_new_post(text: str, topic: str = "refined") -> Path:
    output_dir = BASE / "output"
    output_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in topic)[:40]
    path = output_dir / f"{ts}_{safe}.txt"
    path.write_text(text, encoding="utf-8")
    return path


def add_call_to_action(post_text: str) -> str:
    if CALL_TO_ACTION[:30] in post_text:
        return post_text
    lines = post_text.rstrip().split("\n")
    hashtag_idx = None
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip().startswith("#"):
            hashtag_idx = i
            break
    if hashtag_idx is not None:
        lines.insert(hashtag_idx, CALL_TO_ACTION)
        lines.insert(hashtag_idx + 1, "")
        return "\n".join(lines)
    return post_text.rstrip() + "\n\n" + CALL_TO_ACTION


def run_critic(post_text: str) -> str:
    critic_path = BASE / "agents" / "critic.py"
    if not critic_path.exists():
        print("[bot] critic.py не найден, пропускаю проверку")
        return post_text
    try:
        result = subprocess.run(
            [sys.executable, str(critic_path), post_text],
            cwd=str(BASE),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        if result.returncode != 0:
            print(f"[bot] critic error: {result.stderr[:500]}")
            return post_text
        cleaned = result.stdout.strip()
        return cleaned or post_text
    except subprocess.TimeoutExpired:
        print("[bot] critic timeout")
        return post_text
    except Exception as e:
        print(f"[bot] critic exception: {e}")
        return post_text


def refine_post_with_groq(post_text: str, instruction: str) -> str:
    system_prompt = (
        "Ты — редактор постов для телеграм-канала о недвижимости Казани.\n"
        "Тебе дан готовый пост и инструкция, что в нём изменить.\n\n"
        "ПРАВИЛА:\n"
        "1. Внеси ТОЛЬКО те правки, о которых просит инструкция.\n"
        "2. НЕ меняй остальной текст без необходимости.\n"
        "3. НЕ добавляй новых фактов, цифр, названий.\n"
        "4. Сохрани структуру: заголовок, текст, вопрос, призыв, хештеги.\n"
        "5. Верни ТОЛЬКО исправленный пост.\n"
    )
    response = groq_client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"ИСХОДНЫЙ ПОСТ:\n\n{post_text}\n\nЧТО ИЗМЕНИТЬ:\n{instruction}\n\nВерни исправленный пост."},
        ],
        temperature=0.3,
    )
    return response.choices[0].message.content.strip()


async def publish_last_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    post_text = get_last_post_text()
    if not post_text:
        await update.message.reply_text(
            "Хозяин, в output/ нет постов. Сначала сгенерируй пост.\n\n" + COMMANDS_HINT
        )
        return
    post_text_with_cta = add_call_to_action(post_text)
    try:
        await context.bot.send_message(chat_id=CHANNEL_ID, text=post_text_with_cta)
        await update.message.reply_text(
            f"✅ Опубликовано в канал, хозяин.\n\n"
            f"Канал: {CHANNEL_ID}\n"
            f"Размер: {len(post_text_with_cta)} знаков\n"
            f"Призыв к действию: добавлен\n\n"
            f"{COMMANDS_HINT}"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка публикации, хозяин:\n\n{str(e)[:500]}")


async def show_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    prices_path = BASE / "data" / "prices.txt"
    prompts_path = BASE / "prompts" / "editor_v1.txt"
    critic_path = BASE / "agents" / "critic.py"
    output_dir = BASE / "output"

    prices_ok = "✅" if prices_path.exists() else "❌"
    prompt_ok = "✅" if prompts_path.exists() else "❌"
    critic_ok = "✅" if critic_path.exists() else "❌"
    group_ok = f"✅ {GROUP_ID}" if GROUP_ID else "❌ не указана"

    if output_dir.exists():
        posts_count = len(list(output_dir.glob("*.txt")))
    else:
        posts_count = 0

    text = (
        f"📊 Состояние системы, хозяин:\n\n"
        f"{prices_ok} Справочник цен: data/prices.txt\n"
        f"{prompt_ok} Промпт редактора: prompts/editor_v1.txt\n"
        f"{critic_ok} Корректор: agents/critic.py\n"
        f"📁 Постов в output: {posts_count}\n"
        f"📢 Канал: {CHANNEL_ID}\n"
        f"💬 Группа: {group_ok}\n"
        f"🤖 Бот: работает\n"
        f"🧠 Модель: Groq openai/gpt-oss-120b\n\n"
        f"{COMMANDS_HINT}"
    )
    await update.message.reply_text(text)


async def show_prices(update: Update, context: ContextTypes.DEFAULT_TYPE):
    import re
    prices_path = BASE / "data" / "prices.txt"
    if not prices_path.exists():
        await update.message.reply_text(
            "Хозяин, справочник цен не найден: data/prices.txt\n\n" + COMMANDS_HINT
        )
        return
    text = prices_path.read_text(encoding="utf-8")
    m = re.search(r"Обновлено:\s*(\d{4}-\d{2}-\d{2})", text)
    if not m:
        await update.message.reply_text(
            "В справочнике нет строки 'Обновлено: ГГГГ-ММ-ДД'.\n\n" + COMMANDS_HINT
        )
        return
    try:
        updated = datetime.strptime(m.group(1), "%Y-%m-%d")
    except ValueError:
        await update.message.reply_text("Дата в справочнике в неверном формате.")
        return
    age = (datetime.now() - updated).days
    if age > 30:
        status = f"⚠️ Устарел. Обновлён {age} дней назад."
    elif age > 20:
        status = f"⏰ Скоро устареет. Обновлён {age} дней назад."
    else:
        status = f"✅ Свежий. Обновлён {age} дней назад."
    await update.message.reply_text(
        f"📊 Справочник цен, хозяин:\n\n"
        f"Дата обновления: {m.group(1)}\n{status}\n\n"
        f"Файл: data/prices.txt\n\n{COMMANDS_HINT}"
    )


async def show_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "🆘 Полный список команд, хозяин:\n\n"
        "📝 Генерация постов:\n"
        "• Просто напишите тему — сгенерирую пост с кнопками\n"
        "• /post <тема> — то же самое\n\n"
        "🔘 Кнопки под постом:\n"
        "• ✅ Опубликовать — пост уйдёт в канал\n"
        "• ✏️ Править — я подскажу, как написать правку\n"
        "• ❌ Отклонить — пост помечается отклонённым\n\n"
        "✏️ Правка поста через текст:\n"
        "• переделай: <что менять> — исправить последний пост\n\n"
        "📢 Публикация в канал:\n"
        "• публикуй / опубликуй / выложи / в канал\n"
        "• /publish\n\n"
        "📊 Состояние:\n"
        "• статус / состояние\n"
        "• /status\n\n"
        "💰 Справочник цен:\n"
        "• цены / справочник\n"
        "• /prices\n\n"
        "🔧 Прочее:\n"
        "• пинг / проверка — проверка связи\n"
        "• /id — узнать свой ID\n"
        "• /start — приветствие\n"
        "• помощь — этот список"
    )
    await update.message.reply_text(text)


def make_post_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура с 3 кнопками под постом."""
    keyboard = [
        [
            InlineKeyboardButton("✅ Опубликовать", callback_data="post:publish"),
            InlineKeyboardButton("✏️ Править", callback_data="post:edit"),
            InlineKeyboardButton("❌ Отклонить", callback_data="post:reject"),
        ]
    ]
    return InlineKeyboardMarkup(keyboard)


async def generate_post(update: Update, topic: str):
    await update.message.reply_text(
        f"Принял, хозяин. Генерирую пост:\n«{topic}»\n\nПодождите 5–15 секунд..."
    )
    editor_path = BASE / "agents" / "editor.py"
    try:
        result = subprocess.run(
            [sys.executable, str(editor_path), topic],
            cwd=str(BASE),
            capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
    except subprocess.TimeoutExpired:
        await update.message.reply_text("Не успел за 2 минуты. Попробуйте ещё раз.")
        return
    if result.returncode != 0:
        error_text = (result.stderr or result.stdout or "без деталей")[-1500:]
        await update.message.reply_text(f"Ошибка при генерации, хозяин:\n\n{error_text}")
        return
    post_text = extract_post_from_stdout(result.stdout)
    await update.message.reply_text("🔍 Проверяю пост корректором...")
    cleaned_post = run_critic(post_text)
    post_text_with_cta = add_call_to_action(cleaned_post)

    # Обрезаем для отправки в Telegram, оставляя место под клавиатуру
    if len(post_text_with_cta) > 3500:
        post_text_with_cta = post_text_with_cta[:3500] + "\n\n[...обрезано...]"

    await update.message.reply_text(
        f"📝 Готовый пост (проверен корректором), хозяин:\n\n"
        f"{post_text_with_cta}\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👇 Выберите действие:",
        reply_markup=make_post_keyboard(),
    )


async def refine_last_post(update: Update, instruction: str):
    post_text = get_last_post_text()
    if not post_text:
        await update.message.reply_text(
            "Хозяин, в output/ нет постов. Сначала сгенерируй пост.\n\n" + COMMANDS_HINT
        )
        return
    await update.message.reply_text(
        f"Принял, хозяин. Переделываю последний пост:\n«{instruction}»\n\nПодождите 5–15 секунд..."
    )
    try:
        refined = refine_post_with_groq(post_text, instruction)
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка правки, хозяин:\n\n{str(e)[:500]}")
        return
    await update.message.reply_text("🔍 Проверяю корректором...")
    cleaned = run_critic(refined)
    new_path = save_new_post(cleaned, topic="refined")

    if len(cleaned) > 3500:
        cleaned = cleaned[:3500] + "\n\n[...обрезано...]"

    await update.message.reply_text(
        f"✏️ Готово, хозяин. Исправленный пост (проверен корректором):\n\n"
        f"{cleaned}\n\n"
        f"Файл: {new_path.name}\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👇 Выберите действие:",
        reply_markup=make_post_keyboard(),
    )


# ============ ОБРАБОТЧИК КНОПОК ============

async def handle_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка нажатий на кнопки ✅ / ✏️ / ❌."""
    query = update.callback_query
    if query is None:
        return

    # Только хозяин может нажимать
    if query.from_user is None or query.from_user.id != ADMIN_ID:
        await query.answer("Эти кнопки только для хозяина.", show_alert=True)
        return

    await query.answer()  # подтверждаем нажатие (убираем "часики")

    data = query.data or ""

    if data == "post:publish":
        post_text = get_last_post_text()
        if not post_text:
            await query.edit_message_reply_markup(reply_markup=None)
            await query.message.reply_text("Хозяин, пост не найден в output/.")
            return
        post_text_with_cta = add_call_to_action(post_text)
        try:
            await context.bot.send_message(chat_id=CHANNEL_ID, text=post_text_with_cta)
            await query.edit_message_reply_markup(reply_markup=None)
            await query.message.reply_text(
                f"✅ Опубликовано в канал, хозяин.\n"
                f"Канал: {CHANNEL_ID}\n"
                f"Размер: {len(post_text_with_cta)} знаков"
            )
        except Exception as e:
            await query.message.reply_text(f"❌ Ошибка публикации:\n{str(e)[:500]}")

    elif data == "post:edit":
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(
            "✏️ Хозяин, напишите, что изменить, в формате:\n\n"
            "переделай: убери слово «динамично», добавь абзац про школы\n\n"
            "Я исправлю и пришлю новый вариант."
        )

    elif data == "post:reject":
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(
            "❌ Пост отклонён, хозяин.\n"
            "Он останется в output/, но публиковать не будем.\n\n"
            "Напишите новую тему или «переделай: ...»."
        )


# ============ ОБРАБОТЧИК ГРУППЫ ============

async def handle_group_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ловит сообщения из группы обсуждений."""
    if update.effective_user is None or update.message is None:
        return

    if update.effective_user.id == context.bot.id:
        return

    text = (update.message.text or "").strip()
    if not text:
        return

    # Хозяин в группе: на «привет» отвечаем (тестовый режим), на всё остальное молчим
    if update.effective_user.id == ADMIN_ID:
        low_test = text.lower().strip(" !?.,;:")
        if low_test not in GREETING_WORDS:
            return

    user_name = update.effective_user.first_name or "Кто-то"
    username = f"@{update.effective_user.username}" if update.effective_user.username else "(без username)"
    low = text.lower()

    print(f"[group] {user_name} {username}: {text[:100]}")

    # 1. ГОРЯЧИЙ ЛИД
    if any(w in low for w in HOT_LEAD_WORDS):
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=(
                    f"🔥 ГОРЯЧИЙ ЛИД в группе!\n\n"
                    f"👤 {user_name} {username}\n"
                    f"💬 {text}"
                ),
            )
        except Exception as e:
            print(f"[bot] не смог уведомить: {e}")
        return

    # 2. ПРИВЕТСТВИЕ
    if any(w in low for w in GREETING_WORDS):
        try:
            await update.message.reply_text(
                "Здравствуйте! Мы — Агентство недвижимости «Новоселье», "
                "на рынке недвижимости Казани с 2012 года. Задайте, "
                "пожалуйста, вопрос здесь — ответим вам в личных сообщениях."
            )
        except Exception as e:
            print(f"[bot] не смог ответить в группе: {e}")
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"💬 {user_name} написал в группе:\n{text}",
            )
        except Exception:
            pass
        return

    # 3. ВОПРОС
    if text.endswith("?"):
        try:
            await update.message.reply_text(
                "Спасибо за вопрос. Дмитрий или Неля свяжутся с вами "
                "в личных сообщениях в ближайшее время."
            )
        except Exception as e:
            print(f"[bot] не смог ответить: {e}")
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"❓ Вопрос в группе:\n👤 {user_name} {username}\n💬 {text}",
            )
        except Exception:
            pass
        return

    # 4. ВСЁ ПРОЧЕЕ
    try:
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=f"💬 Сообщение в группе:\n👤 {user_name} {username}\n💬 {text}",
        )
    except Exception:
        pass


# ============ КОМАНДЫ ДЛЯ ЛИЧКИ ============

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user is None:
        return
    user_id = update.effective_user.id
    user_name = update.effective_user.first_name or "друг"

    if is_owner(update):
        text = (
            f"Привет, хозяин! 🫡\n\n"
            f"Система на связи.\n"
            f"Ваш ID: {user_id}\n"
            f"Канал: {CHANNEL_ID}\n"
            f"Группа: {GROUP_ID or 'не указана'}\n\n"
            f"Как пользоваться:\n"
            f"• Напишите тему — сгенерирую пост с кнопками\n"
            f"• Жмите ✅ — пост уйдёт в канал\n"
            f"• Жмите ✏️ — я подскажу, как править\n"
            f"• Жмите ❌ — пост отклонён\n\n"
            f"{COMMANDS_HINT}"
        )
    else:
        text = (
            f"Здравствуйте, {user_name}!\n\n"
            f"Это официальный бот канала «Казань · Недвижимость · Переезд».\n\n"
            f"Запросы принимаются через канал."
        )
    await update.message.reply_text(text)


async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user is None:
        return
    user_id = update.effective_user.id
    role = "хозяин" if is_owner(update) else "гость"
    await update.message.reply_text(f"Ваш Telegram ID: {user_id}\nРоль: {role}")


async def cmd_ping(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_owner(update):
        await update.message.reply_text("Слушаюсь, хозяин. pong 🏓")
    else:
        await update.message.reply_text("pong 🏓")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        await update.message.reply_text("Команда доступна только хозяину.")
        return
    await show_status(update, context)


async def cmd_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        await update.message.reply_text("Команда доступна только хозяину.")
        return
    topic = " ".join(context.args).strip() if context.args else ""
    if not topic:
        await update.message.reply_text(
            "Хозяин, укажите тему поста.\nПример: /post Разбор района Ново-Савиновский\n\n"
            + COMMANDS_HINT
        )
        return
    await generate_post(update, topic)


async def cmd_publish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        await update.message.reply_text("Команда доступна только хозяину.")
        return
    await publish_last_post(update, context)


async def cmd_prices(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        await update.message.reply_text("Команда доступна только хозяину.")
        return
    await show_prices(update, context)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user is None:
        return
    if not is_owner(update):
        await update.message.reply_text(
            "Извините, я принимаю команды только от хозяина канала."
        )
        return

    text = (update.message.text or "").strip()
    if not text:
        return

    low = text.lower().strip()

    for prefix in REFINE_PREFIXES:
        if low.startswith(prefix):
            instruction = text[len(prefix):].strip()
            if not instruction:
                await update.message.reply_text(
                    "Хозяин, укажите, что именно менять.\n"
                    "Пример: переделай: убери слово «динамично», добавь про школы"
                )
                return
            await refine_last_post(update, instruction)
            return

    low_clean = low.strip(" !?.,;:")

    if low_clean in PING_WORDS:
        await update.message.reply_text("Слушаюсь, хозяин. pong 🏓")
        return
    if low_clean in PUBLISH_WORDS:
        await publish_last_post(update, context)
        return
    if low_clean in STATUS_WORDS:
        await show_status(update, context)
        return
    if low_clean in PRICES_WORDS:
        await show_prices(update, context)
        return
    if low_clean in HELP_WORDS:
        await show_help(update, context)
        return
    if len(text) < 5:
        await update.message.reply_text(
            "Хозяин, тема слишком короткая. Напишите подробнее.\n\n" + COMMANDS_HINT
        )
        return

    await generate_post(update, text)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    err = context.error
    print(f"[ОШИБКА] {type(err).__name__}: {err}")
    if isinstance(update, Update) and is_owner(update):
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"⚠️ Ошибка в боте:\n{type(err).__name__}: {str(err)[:500]}",
            )
        except Exception:
            pass


def main():
    print("Бот запускается...")
    print(f"Хозяин (ID): {ADMIN_ID}")
    print(f"Канал: {CHANNEL_ID}")
    print(f"Группа: {GROUP_ID or 'не указана'}")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("ping", cmd_ping))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("post", cmd_post))
    app.add_handler(CommandHandler("publish", cmd_publish))
    app.add_handler(CommandHandler("prices", cmd_prices))

    # Кнопки под постами
    app.add_handler(CallbackQueryHandler(handle_button))

    # Личные сообщения
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE,
            handle_message,
        )
    )

    # Группы
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS,
            handle_group_message,
        )
    )
    print("[bot] Обработчик групп подключён")

    app.add_error_handler(on_error)

    print("Бот запущен. Открой Telegram и напиши /start своему боту.")
    print("Чтобы остановить — нажми Ctrl+C в терминале.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()