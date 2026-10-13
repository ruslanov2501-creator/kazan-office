import os
import sys
import subprocess
from pathlib import Path
from datetime import datetime, time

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

# Импортируем нашу БД
sys.path.insert(0, str(Path(__file__).resolve().parent / "agents"))
import db  # noqa: E402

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
QUEUE_WORDS = {"очередь", "посты", "список"}

GREETING_WORDS = {"привет", "здравствуйте", "добрый день", "добрый вечер", "доброе утро", "хай"}
HOT_LEAD_WORDS = {
    "хочу купить", "хочу снять", "хочу продать", "сколько стоит",
    "можно посмотреть", "есть варианты", "интересно", "позвоните",
    "напишите", "какая цена", "почём", "почем", "свободна ли",
    "можно ли", "актуально", "ещё есть", "еще есть",
}
# Служебные вопросы к боту — не темы постов
BOT_QUESTIONS = {
    "ты робот?", "ты бот?", "ты человек?", "ты робот", "ты бот",
    "робот?", "бот?", "ты кто?", "кто ты?", "ты живой?",
}
HOW_ARE_YOU = {
    "как дела?", "как дела", "как ты?", "как ты", "как жизнь?",
    "что нового?", "как сам?",
}
WHAT_CAN_YOU = {
    "что умеешь?", "что ты умеешь?", "что можешь?", "что ты можешь?",
    "что умеешь", "что можешь", "возможности?",
}

BOT_ANSWER = (
    "Я бот-помощник, хозяин 🤖\n\n"
    "Моя задача — генерировать посты, публиковать их в канал, "
    "следить за справочником цен и обрабатывать комментарии в группе.\n\n"
    "Не человек, но работаю на вас.\n\n"
    "Чтобы создать пост — напишите тему, например:\n"
    "«Разбор Приволжского района Казани»"
)
HOW_ARE_YOU_ANSWER = "Всё в порядке, хозяин. Готов к работе. 🫡"
CALL_TO_ACTION = "Задайте свой вопрос или поделитесь своим мнением — нам это важно."

COMMANDS_HINT = (
    "━━━━━━━━━━━━━━━━━━\n"
    "📌 Доступные действия:\n"
    "• публикуй — опубликовать последний пост в канал\n"
    "• переделай: <что менять> — исправить последний пост\n"
    "• статус — состояние системы\n"
    "• цены — проверить справочник цен\n"
    "• очередь — последние посты и их статусы\n"
    "• помощь — полный список\n"
    "• или просто напишите тему — сгенерирую пост"
)


def is_owner(update):
    if update.effective_user is None:
        return False
    return update.effective_user.id == ADMIN_ID


def extract_post_from_stdout(output):
    marker = "--- ГОТОВЫЙ ПОСТ ---"
    if marker in output:
        post_text = output.split(marker, 1)[1]
        post_text = post_text.split("Сохранено в:")[0].strip()
    else:
        post_text = output.strip()
    if len(post_text) > 3500:
        post_text = post_text[:3500] + "\n\n[...обрезано...]"
    return post_text


def get_last_post_text():
    """Возвращает текст последнего поста из output/ (для обратной совместимости)."""
    output_dir = BASE / "output"
    if not output_dir.exists():
        return None
    files = sorted(output_dir.glob("*.txt"), key=lambda p: p.stat().st_mtime)
    if not files:
        return None
    return files[-1].read_text(encoding="utf-8").strip()


def save_new_post(text, topic="refined"):
    output_dir = BASE / "output"
    output_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in topic)[:40]
    path = output_dir / f"{ts}_{safe}.txt"
    path.write_text(text, encoding="utf-8")
    return path


def add_call_to_action(post_text):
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


def run_critic(post_text):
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


def refine_post_with_groq(post_text, instruction):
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


def make_post_keyboard(post_id: int):
    """Клавиатура с 3 кнопками под постом. post_id — ID поста в БД."""
    keyboard = [
        [
            InlineKeyboardButton("✅ Опубликовать", callback_data=f"post:publish:{post_id}"),
            InlineKeyboardButton("✏️ Править", callback_data=f"post:edit:{post_id}"),
            InlineKeyboardButton("❌ Отклонить", callback_data=f"post:reject:{post_id}"),
        ]
    ]
    return InlineKeyboardMarkup(keyboard)


async def publish_last_post(update, context):
    """Публикует последний пост из output/ (обратная совместимость)."""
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
            f"Размер: {len(post_text_with_cta)} знаков\n\n"
            f"{COMMANDS_HINT}"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка публикации, хозяин:\n\n{str(e)[:500]}")


async def show_status(update, context):
    prices_path = BASE / "data" / "prices.txt"
    prompts_path = BASE / "prompts" / "editor_v1.txt"
    critic_path = BASE / "agents" / "critic.py"
    db_path = BASE / "data" / "office.db"

    prices_ok = "✅" if prices_path.exists() else "❌"
    prompt_ok = "✅" if prompts_path.exists() else "❌"
    critic_ok = "✅" if critic_path.exists() else "❌"
    db_ok = "✅" if db_path.exists() else "❌"
    group_ok = f"✅ {GROUP_ID}" if GROUP_ID else "❌ не указана"

    st = db.stats()

    text = (
        f"📊 Состояние системы, хозяин:\n\n"
        f"{prices_ok} Справочник цен: data/prices.txt\n"
        f"{prompt_ok} Промпт редактора: prompts/editor_v1.txt\n"
        f"{critic_ok} Корректор: agents/critic.py\n"
        f"{db_ok} База постов: data/office.db\n"
        f"   • черновики: {st['draft']}\n"
        f"   • опубликовано: {st['published']}\n"
        f"   • отклонено: {st['rejected']}\n"
        f"   • всего: {st['total']}\n"
        f"📢 Канал: {CHANNEL_ID}\n"
        f"💬 Группа: {group_ok}\n"
        f"🤖 Бот: работает\n"
        f"🧠 Модель: Groq openai/gpt-oss-120b\n\n"
        f"{COMMANDS_HINT}"
    )
    await update.message.reply_text(text)


async def show_prices(update, context):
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


async def show_queue(update, context):
    """Показывает последние 10 постов и их статусы."""
    posts = db.list_posts(limit=10)
    if not posts:
        await update.message.reply_text(
            "Очередь пуста, хозяин. Сгенерируйте пост.\n\n" + COMMANDS_HINT
        )
        return

    status_map = {
        "draft": "📝 черновик",
        "published": "✅ опубликован",
        "rejected": "❌ отклонён",
    }

    lines = ["📋 Последние 10 постов:\n"]
    for p in posts:
        st = status_map.get(p["status"], p["status"])
        topic = p["topic"][:50]
        lines.append(f"#{p['id']}  {st}\n   {topic}")

    lines.append(f"\n{COMMANDS_HINT}")
    await update.message.reply_text("\n".join(lines))


async def show_help(update, context):
    text = (
        "🆘 Полный список команд, хозяин:\n\n"
        "📝 Генерация постов:\n"
        "• Просто напишите тему — сгенерирую пост с кнопками\n"
        "• /post <тема> — то же самое\n\n"
        "🔘 Кнопки под постом:\n"
        "• ✅ Опубликовать — именно этот пост уйдёт в канал\n"
        "• ✏️ Править — подскажу формат правки\n"
        "• ❌ Отклонить — пост помечается отклонённым\n\n"
        "✏️ Правка поста через текст:\n"
        "• переделай: <что менять> — исправить последний пост\n\n"
        "📋 Очередь:\n"
        "• очередь — последние 10 постов и статусы\n\n"
        "📢 Публикация в канал:\n"
        "• публикуй — опубликовать последний пост\n"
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


async def generate_post(update, topic):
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

    # Сохраняем в файл
    file_path = save_new_post(post_text_with_cta, topic=topic)

    # Сохраняем в БД
    post_id = db.add_post(topic=topic, text=post_text_with_cta, file_name=file_path.name)

    if len(post_text_with_cta) > 3500:
        post_text_with_cta = post_text_with_cta[:3500] + "\n\n[...обрезано...]"

    await update.message.reply_text(
        f"📝 Готовый пост (проверен корректором), хозяин:\n"
        f"🆔 ID поста: {post_id}\n\n"
        f"{post_text_with_cta}\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👇 Выберите действие:",
        reply_markup=make_post_keyboard(post_id),
    )


async def refine_last_post(update, instruction):
    """Правка последнего поста из БД (или output/, если базы нет)."""
    posts = db.list_posts(limit=1)
    if not posts:
        await update.message.reply_text(
            "Хозяин, в базе нет постов. Сначала сгенерируй пост.\n\n" + COMMANDS_HINT
        )
        return

    post_id = posts[0]["id"]
    row = db.get_post(post_id)
    if not row:
        await update.message.reply_text("Пост не найден в базе.")
        return

    await update.message.reply_text(
        f"Принял, хозяин. Переделываю пост #{post_id}:\n«{instruction}»\n\n"
        f"Подождите 5–15 секунд..."
    )
    try:
        refined = refine_post_with_groq(row["text"], instruction)
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка правки, хозяин:\n\n{str(e)[:500]}")
        return

    await update.message.reply_text("🔍 Проверяю корректором...")
    cleaned = run_critic(refined)

    # Обновляем текст в БД
    db.update_post_text(post_id, cleaned)

    if len(cleaned) > 3500:
        cleaned = cleaned[:3500] + "\n\n[...обрезано...]"

    await update.message.reply_text(
        f"✏️ Готово, хозяин. Пост #{post_id} обновлён:\n\n"
        f"{cleaned}\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👇 Выберите действие:",
        reply_markup=make_post_keyboard(post_id),
    )


# ============ ОБРАБОТЧИК КНОПОК ============
async def check_prices_monthly(context: ContextTypes.DEFAULT_TYPE):
    """Напоминание 2-го числа каждого месяца про справочник цен."""
    import re
    prices_path = BASE / "data" / "prices.txt"
    if not prices_path.exists():
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text="⚠️ Хозяин, 2-е число. Справочник цен не найден: data/prices.txt.",
            )
        except Exception:
            pass
        return

    text = prices_path.read_text(encoding="utf-8")
    m = re.search(r"Обновлено:\s*(\d{4}-\d{2}-\d{2})", text)
    if not m:
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text="⚠️ Хозяин, 2-е число. В справочнике нет даты обновления.",
            )
        except Exception:
            pass
        return

    try:
        updated = datetime.strptime(m.group(1), "%Y-%m-%d")
    except ValueError:
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text="⚠️ Хозяин, 2-е число. Дата в справочнике в неверном формате.",
        )
        return

    age = (datetime.now() - updated).days

    if age > 30:
        msg = (
            f"📅 Хозяин, 2-е число.\n\n"
            f"⚠️ Справочник цен устарел.\n"
            f"Обновлён {age} дней назад.\n\n"
            f"Пора обновить — напишите боту новые цены или откройте "
            f"data/prices.txt."
        )
    elif age > 25:
        msg = (
            f"📅 Хозяин, 2-е число.\n\n"
            f"⏰ Скоро устареет. Обновлён {age} дней назад.\n\n"
            f"Скоро придётся обновить."
        )
    else:
        msg = (
            f"📅 Хозяин, 2-е число.\n\n"
            f"✅ Справочник свежий. Обновлён {age} дней назад.\n"
            f"Всё в порядке."
        )

    try:
        await context.bot.send_message(chat_id=ADMIN_ID, text=msg)
    except Exception as e:
        print(f"[bot] не смог отправить напоминание: {e}")


async def handle_button(update, context):
    """Обработка нажатий на кнопки ✅ / ✏️ / ❌."""
    query = update.callback_query
    if query is None:
        return

    if query.from_user is None or query.from_user.id != ADMIN_ID:
        await query.answer("Эти кнопки только для хозяина.", show_alert=True)
        return

    await query.answer()

    data = query.data or ""
    # Формат: post:publish:123
    parts = data.split(":")
    if len(parts) != 3 or parts[0] != "post":
        await query.message.reply_text("Неизвестное действие.")
        return

    action = parts[1]
    try:
        post_id = int(parts[2])
    except ValueError:
        await query.message.reply_text("Ошибка: неверный ID поста.")
        return

    row = db.get_post(post_id)
    if not row:
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(f"Пост #{post_id} не найден в базе.")
        return

    if action == "publish":
        post_text = row["text"]
        try:
            await context.bot.send_message(chat_id=CHANNEL_ID, text=post_text)
            db.set_status(post_id, "published")
            await query.edit_message_reply_markup(reply_markup=None)
            await query.message.reply_text(
                f"✅ Пост #{post_id} опубликован, хозяин.\n"
                f"Канал: {CHANNEL_ID}\n"
                f"Размер: {len(post_text)} знаков"
            )
        except Exception as e:
            await query.message.reply_text(f"❌ Ошибка публикации:\n{str(e)[:500]}")

    elif action == "edit":
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(
            f"✏️ Хозяин, вы правите пост #{post_id}.\n\n"
            f"Напишите что изменить в формате:\n"
            f"переделай: убери слово «динамично», добавь абзац про школы\n\n"
            f"Я исправлю последний пост в базе."
        )

    elif action == "reject":
        db.set_status(post_id, "rejected")
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(
            f"❌ Пост #{post_id} отклонён, хозяин.\n"
            f"Напишите новую тему или «переделай: ...»."
        )


# ============ ОБРАБОТЧИК ГРУППЫ ============

async def handle_group_message(update, context):
    if update.effective_user is None or update.message is None:
        return

    if update.effective_user.id == context.bot.id:
        return

    text = (update.message.text or "").strip()
    if not text:
        return

    if update.effective_user.id == ADMIN_ID:
        low_test = text.lower().strip(" !?.,;:")
        if low_test not in GREETING_WORDS:
            return

    user_name = update.effective_user.first_name or "Кто-то"
    username = f"@{update.effective_user.username}" if update.effective_user.username else "(без username)"
    low = text.lower()

    print(f"[group] {user_name} {username}: {text[:100]}")

    if any(w in low for w in HOT_LEAD_WORDS):
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"🔥 ГОРЯЧИЙ ЛИД в группе!\n\n👤 {user_name} {username}\n💬 {text}",
            )
        except Exception as e:
            print(f"[bot] не смог уведомить: {e}")
        return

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

    try:
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=f"💬 Сообщение в группе:\n👤 {user_name} {username}\n💬 {text}",
        )
    except Exception:
        pass


# ============ КОМАНДЫ ДЛЯ ЛИЧКИ ============

async def cmd_start(update, context):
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
            f"• Жмите ✅ — именно этот пост уйдёт в канал\n"
            f"• Жмите ✏️ — подскажу, как править\n"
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


async def cmd_id(update, context):
    if update.effective_user is None:
        return
    user_id = update.effective_user.id
    role = "хозяин" if is_owner(update) else "гость"
    await update.message.reply_text(f"Ваш Telegram ID: {user_id}\nРоль: {role}")


async def cmd_ping(update, context):
    if is_owner(update):
        await update.message.reply_text("Слушаюсь, хозяин. pong 🏓")
    else:
        await update.message.reply_text("pong 🏓")


async def cmd_status(update, context):
    if not is_owner(update):
        await update.message.reply_text("Команда доступна только хозяину.")
        return
    await show_status(update, context)


async def cmd_post(update, context):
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


async def cmd_publish(update, context):
    if not is_owner(update):
        await update.message.reply_text("Команда доступна только хозяину.")
        return
    await publish_last_post(update, context)


async def cmd_prices(update, context):
    if not is_owner(update):
        await update.message.reply_text("Команда доступна только хозяину.")
        return
    await show_prices(update, context)


async def handle_message(update, context):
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
        # Служебные вопросы к боту — не генерировать пост
    low_norm = low.strip()
    if low_norm in BOT_QUESTIONS:
        await update.message.reply_text(BOT_ANSWER)
        return
    if low_norm in HOW_ARE_YOU:
        await update.message.reply_text(HOW_ARE_YOU_ANSWER)
        return
    if low_norm in WHAT_CAN_YOU:
        await show_help(update, context)
        return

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
    if low_clean in QUEUE_WORDS:
        await show_queue(update, context)
        return
    if low_clean in HELP_WORDS:
        await show_help(update, context)
        return
    if len(text) < 5:
        await update.message.reply_text(
            "Хозяин, тема слишком короткая. Напишите подробнее.\n\n" + COMMANDS_HINT
        )
        return

    # Короткий вопрос (<40 знаков, заканчивается на ?) — не тема поста
    if text.endswith("?") and len(text) < 40:
        await update.message.reply_text(BOT_ANSWER)
        return

    await generate_post(update, text)


async def on_error(update, context):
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

    st = db.stats()
    print(f"[db] Постов в базе: всего {st['total']}, черновиков {st['draft']}, опубликовано {st['published']}, отклонено {st['rejected']}")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("ping", cmd_ping))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("post", cmd_post))
    app.add_handler(CommandHandler("publish", cmd_publish))
    app.add_handler(CommandHandler("prices", cmd_prices))

    app.add_handler(CallbackQueryHandler(handle_button))

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE,
            handle_message,
        )
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS,
            handle_group_message,
        )
    )
    print("[bot] Обработчик групп подключён")

    app.add_error_handler(on_error)

        # Напоминание 2-го числа каждого месяца в 9:00
    try:
        app.job_queue.run_monthly(
            check_prices_monthly,
            when=time(hour=9, minute=0),
            day=2,
            name="monthly_prices_check",
        )
        print("[job] Напоминание про цены запланировано: 2-е число, 9:00")
    except Exception as e:
        print(f"[job] Не смог запланировать напоминание: {e}")

    print("Бот запущен. Открой Telegram и напиши /start своему боту.")
    print("Чтобы остановить — нажми Ctrl+C в терминале.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()