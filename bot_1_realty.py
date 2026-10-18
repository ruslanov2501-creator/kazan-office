"""Основной файл бота. Обработчики, команды, запуск."""
import os
import sys
import asyncio
import json
from pathlib import Path
from datetime import datetime, time

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)
from dotenv import load_dotenv

# Подключаем наши модули
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "agents"))

import db  # noqa: E402
import bot_config as cfg  # noqa: E402
import bot_utils as u  # noqa: E402
import market_updater as mu  # noqa: E402
import knowledge_updater as ku  # noqa: E402

load_dotenv()

BASE = Path(__file__).resolve().parent
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ADMIN_ID = int(os.environ["TELEGRAM_ADMIN_ID"])
CHANNEL_ID = os.environ["TELEGRAM_CHANNEL_ID"]
GROUP_ID = os.environ.get("TELEGRAM_GROUP_ID", "")


async def run_health_server(port: int = None):
    """Мини-HTTP-сервер для хостинга: отвечает OK."""
    from aiohttp import web

    if port is None:
        port = int(os.environ.get("PORT", 8000))

    async def handle(_request):
        return web.Response(text="OK", content_type="text/plain")

    app = web.Application()
    app.router.add_get("/", handle)
    app.router.add_get("/health", handle)
    app.router.add_get("/healthz", handle)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"[health] HTTP-сервер запущен на порту {port}")


def is_owner(update: Update) -> bool:
    if update.effective_user is None:
        return False
    return update.effective_user.id == ADMIN_ID


def make_post_keyboard(post_id: int) -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton("✅ Опубликовать", callback_data=f"post:publish:{post_id}"),
            InlineKeyboardButton("✏️ Править", callback_data=f"post:edit:{post_id}"),
            InlineKeyboardButton("❌ Отклонить", callback_data=f"post:reject:{post_id}"),
        ]
    ]
    return InlineKeyboardMarkup(keyboard)


# ============ ГЕНЕРАЦИЯ ПОСТА ============

def get_main_keyboard() -> ReplyKeyboardMarkup:
    """Постоянное меню внизу экрана."""
    keyboard = [
        [KeyboardButton("📚 База знаний"), KeyboardButton("📊 Данные"), KeyboardButton("⚙️ Действия")]
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True, is_persistent=True)


def get_kb_menu() -> InlineKeyboardMarkup:
    """Меню действий с базой знаний."""
    keyboard = [
        [InlineKeyboardButton("👁 Показать", callback_data="menu_kb:show")],
        [InlineKeyboardButton("➕ Добавить", callback_data="menu_kb:add")],
        [InlineKeyboardButton("✏️ Заменить", callback_data="menu_kb:replace")],
        [InlineKeyboardButton("🗑 Удалить", callback_data="menu_kb:delete")],
        [InlineKeyboardButton("❌ Закрыть", callback_data="menu_kb:close")],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_kb_files_menu(action: str) -> InlineKeyboardMarkup:
    """Выбор файла базы знаний."""
    rows = []
    files = list(cfg.KNOWLEDGE_FILES.keys())
    for i in range(0, len(files), 2):
        row = []
        for f in files[i:i+2]:
            # Если действие "show", передаем showfile:, иначе - kb:
            cb_data = f"showfile:{f}" if action == "show" else f"kb:{action}:{f}"
            row.append(InlineKeyboardButton(f, callback_data=cb_data))
        rows.append(row)
    rows.append([InlineKeyboardButton("⬅️ Назад", callback_data="menu_kb:back")])
    return InlineKeyboardMarkup(rows)


def get_data_menu() -> InlineKeyboardMarkup:
    """Меню данных."""
    keyboard = [
        [InlineKeyboardButton("💰 Обновить цены", callback_data="menu_data:prices")],
        [InlineKeyboardButton("📈 Рыночный пульс", callback_data="menu_data:market")],
        [InlineKeyboardButton("⏰ Возраст справочника", callback_data="menu_data:age")],
        [InlineKeyboardButton("❌ Закрыть", callback_data="menu_data:close")],
    ]
    return InlineKeyboardMarkup(keyboard)


def get_actions_menu() -> InlineKeyboardMarkup:
    """Меню действий."""
    keyboard = [
        [InlineKeyboardButton("📢 Опубликовать последний пост", callback_data="menu_action:publish")],
        [InlineKeyboardButton("📋 Очередь постов", callback_data="menu_action:queue")],
        [InlineKeyboardButton("📊 Статус системы", callback_data="menu_action:status")],
        [InlineKeyboardButton("🔄 Проверка связи", callback_data="menu_action:ping")],
        [InlineKeyboardButton("❓ Помощь", callback_data="menu_action:help")],
        [InlineKeyboardButton("❌ Закрыть", callback_data="menu_action:close")],
    ]
    return InlineKeyboardMarkup(keyboard)


async def generate_post(update: Update, topic: str):
    await update.message.reply_text(
        f"Принял, хозяин. Генерирую пост:\n«{topic}»\n\nПодождите 5–15 секунд..."
    )
    try:
        post_text, _ = u.run_editor(topic)
    except Exception as e:
        await update.message.reply_text(f"Ошибка при генерации, хозяин:\n\n{str(e)[:1500]}")
        return

    await update.message.reply_text("🔍 Проверяю пост корректором...")
    cleaned = u.run_critic(post_text)
    with_cta = u.add_call_to_action(cleaned)

    file_path = u.save_new_post(with_cta, topic=topic)
    post_id = db.add_post(topic=topic, text=with_cta, file_name=file_path.name)

    if len(with_cta) > 3500:
        with_cta = with_cta[:3500] + "\n\n[...обрезано...]"

    await update.message.reply_text(
        f"📝 Готовый пост (проверен корректором), хозяин:\n"
        f"🆔 ID поста: {post_id}\n\n"
        f"{with_cta}\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👇 Выберите действие:",
        reply_markup=make_post_keyboard(post_id),
    )


async def refine_last_post(update: Update, instruction: str):
    posts = db.list_posts(limit=1)
    if not posts:
        await update.message.reply_text(
            "Хозяин, в базе нет постов. Сначала сгенерируй пост.\n\n" + cfg.COMMANDS_HINT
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
        refined = u.refine_post_with_groq(row["text"], instruction)
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка правки, хозяин:\n\n{str(e)[:500]}")
        return

    await update.message.reply_text("🔍 Проверяю корректором...")
    cleaned = u.run_critic(refined)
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


# ============ ПУБЛИКАЦИЯ ============

async def publish_last_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    post_text = u.get_last_post_text()
    if not post_text:
        await update.message.reply_text(
            "Хозяин, в output/ нет постов. Сначала сгенерируй пост.\n\n" + cfg.COMMANDS_HINT
        )
        return
    with_cta = u.add_call_to_action(post_text)
    try:
        await context.bot.send_message(chat_id=CHANNEL_ID, text=with_cta)
        await update.message.reply_text(
            f"✅ Опубликовано в канал, хозяин.\n\n"
            f"Канал: {CHANNEL_ID}\n"
            f"Размер: {len(with_cta)} знаков\n\n"
            f"{cfg.COMMANDS_HINT}"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка публикации, хозяин:\n\n{str(e)[:500]}")


# ============ СТАТУС / ЦЕНЫ / ОЧЕРЕДЬ / ПОМОЩЬ ============

async def show_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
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

    await update.message.reply_text(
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
        f"{cfg.COMMANDS_HINT}"
    )


async def show_prices(update: Update, context: ContextTypes.DEFAULT_TYPE):
    age, date_str = u.get_prices_age()
    if date_str is None:
        await update.message.reply_text(
            "Хозяин, справочник цен не найден или в нём нет даты.\n\n" + cfg.COMMANDS_HINT
        )
        return
    if age is None:
        status = "⚠️ Не могу определить возраст"
    elif age > 30:
        status = f"⚠️ Устарел. Обновлён {age} дней назад."
    elif age > 20:
        status = f"⏰ Скоро устареет. Обновлён {age} дней назад."
    else:
        status = f"✅ Свежий. Обновлён {age} дней назад."

    await update.message.reply_text(
        f"📊 Справочник цен, хозяин:\n\n"
        f"Дата обновления: {date_str}\n{status}\n\n"
        f"Файл: data/prices.txt\n\n{cfg.COMMANDS_HINT}"
    )


async def show_queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    posts = db.list_posts(limit=10)
    if not posts:
        await update.message.reply_text(
            "Очередь пуста, хозяин. Сгенерируйте пост.\n\n" + cfg.COMMANDS_HINT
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
        lines.append(f"#{p['id']}  {st}\n   {p['topic'][:50]}")
    lines.append(f"\n{cfg.COMMANDS_HINT}")
    await update.message.reply_text("\n".join(lines))


async def show_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "🆘 Полный список команд, хозяин:\n\n"
        "📝 Генерация постов:\n"
        "• Просто напишите тему — сгенерирую пост с кнопками\n"
        "• /post <тема> — то же самое\n\n"
        "🔘 Кнопки под постом:\n"
        "• ✅ Опубликовать — пост уйдёт в канал\n"
        "• ✏️ Править — подскажу формат\n"
        "• ❌ Отклонить — пост помечается отклонённым\n\n"
        "✏️ Правка поста:\n"
        "• переделай: <что менять> — исправить последний пост\n\n"
        "💰 Обновление цен:\n"
        "• обнови цены: <список> — обновить справочник\n\n"
        "📊 Обновление Рыночного пульса на сайте:\n"
        "• обнови рынок: new_build=220000, secondary=150000, "
        "primary=15,7%, one_room=7800000\n\n"
        "📚 База знаний сайта:\n"
        "• базы — список файлов и кнопки выбора\n"
        "• добавь в базу <файл>: <текст> — добавить в конец\n\n"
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


# ============ ОБРАБОТЧИК КНОПОК ПОСТА ============
async def handle_menu_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка постоянных кнопок внизу экрана."""
    if not is_owner(update):
        return

    text = (update.message.text or "").strip()

    if text == "📚 База знаний":
        await update.message.reply_text(
            "📚 *База знаний*\nВыбери действие:",
            reply_markup=get_kb_menu(),
            parse_mode="Markdown"
        )
    elif text == "📊 Данные":
        await update.message.reply_text(
            "📊 *Данные*\nВыбери действие:",
            reply_markup=get_data_menu(),
            parse_mode="Markdown"
        )
    elif text == "⚙️ Действия":
        await update.message.reply_text(
            "⚙️ *Действия*\nВыбери действие:",
            reply_markup=get_actions_menu(),
            parse_mode="Markdown"
        )


async def handle_menu_inline(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка нажатий на Inline-кнопки меню (Показать, Добавить и т.д.)."""
    query = update.callback_query
    if query is None:
        return

    if query.from_user is None or query.from_user.id != ADMIN_ID:
        await query.answer("Только для хозяина.", show_alert=True)
        return

    await query.answer()

    data = query.data or ""
    if not data.startswith("menu_"):
        return

    parts = data.split(":")
    if len(parts) != 2:
        return

    action = parts[0]
    sub = parts[1]

    if action == "menu_kb":
        if sub == "close":
            await query.edit_message_text("Закрыто.")
            return
        if sub == "back":
            await query.edit_message_text(
                "📚 *База знаний*\nВыбери действие:",
                reply_markup=get_kb_menu(),
                parse_mode="Markdown"
            )
            return
        # show / add / replace / delete — показываем файлы
        action_map = {
            "show": "показать",
            "add": "добавить",
            "replace": "заменить",
            "delete": "удалить",
        }
        label = action_map.get(sub, sub)
        await query.edit_message_text(
            f"📁 Выбери файл, чтобы *{label}*:",
            reply_markup=get_kb_files_menu(sub),
            parse_mode="Markdown"
        )

    elif action == "menu_data":
        if sub == "close":
            await query.edit_message_text("Закрыто.")
            return
        if sub == "age":
            await query.edit_message_text("⏰ Проверяю возраст справочника...")
            age, date_str = u.get_prices_age()
            if date_str is None:
                await query.edit_message_text("Справочник не найден.")
                return
            status = f"Обновлён {age} дней назад" if age is not None else "возраст не определён"
            await query.edit_message_text(
                f"📊 Справочник цен\nДата: {date_str}\n{status}"
            )
        elif sub == "prices":
            await query.edit_message_text(
                "💰 Напишите боту:\n`обнови цены: <список>`\nили `/prices` для проверки.",
                parse_mode="Markdown"
            )
        elif sub == "market":
            await query.edit_message_text(
                "📈 Напишите боту:\n`обнови рынок: new_build=220000, secondary=150000`",
                parse_mode="Markdown"
            )

    elif action == "menu_action":
        if sub == "close":
            await query.edit_message_text("Закрыто.")
            return
        elif sub == "queue":
            await query.edit_message_text("📋 Проверяю очередь...")
            # Здесь можно вызвать логику show_queue, но проще отправить текстом
            await query.message.reply_text("Проверьте команду «очередь» или /status.")
        elif sub == "status":
            await query.edit_message_text("📊 Проверяю статус...")
            await query.message.reply_text("Проверьте команду «статус» или /status.")
        elif sub == "ping":
            await query.edit_message_text("pong 🏓")
        elif sub == "help":
            await query.edit_message_text(
                "🆘 Список: /start, /status, /prices, «очередь», «помощь»"
            )
        elif sub == "publish":
            await query.edit_message_text(
                "📢 Напишите боту «публикуй» или /publish."
            )

# ============ ОБРАБОТЧИК КНОПОК БАЗЫ ЗНАНИЙ ============
async def handle_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query is None:
        return

    if query.from_user is None or query.from_user.id != ADMIN_ID:
        await query.answer("Эти кнопки только для хозяина.", show_alert=True)
        return

    await query.answer()

    data = query.data or ""
    if data.startswith("kb:"):
        return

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
            f"переделай: убери слово «динамично», добавь абзац про школы"
        )

    elif action == "reject":
        db.set_status(post_id, "rejected")
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(
            f"❌ Пост #{post_id} отклонён, хозяин.\n"
            f"Напишите новую тему или «переделай: ...»."
        )


async def handle_show_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отправка файла базы знаний как документа."""
    query = update.callback_query
    if query is None:
        return

    if query.from_user is None or query.from_user.id != ADMIN_ID:
        await query.answer("Только для хозяина.", show_alert=True)
        return

    await query.answer()
    
    data = query.data or ""
    if not data.startswith("showfile:"):
        return
        
    filename = data.split(":")[1]
    
    # Пробуем найти файл в разных папках (на всякий случай)
    possible_paths = [
        filename,
        f"knowledge_base/{filename}",
        f"kb/{filename}",
        f"data/{filename}"
    ]
    
    file_path = None
    for path in possible_paths:
        if os.path.exists(path):
            file_path = path
            break
            
    if not file_path:
        await query.message.reply_text(f"❌ Файл `{filename}` не найден на сервере.")
        return

    try:
        with open(file_path, "rb") as f:
            await query.message.reply_document(
                document=f,
                filename=filename,
                caption=f"📄 Файл: {filename}"
            )
        # Удаляем старое сообщение с кнопками, чтобы не мешало
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception as e:
        await query.message.reply_text(f"❌ Ошибка при отправке файла:\n{str(e)[:300]}")


async def handle_kb_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка кнопок базы знаний (добавление)."""
    query = update.callback_query
    if query is None:
        return

    if query.from_user is None or query.from_user.id != ADMIN_ID:
        await query.answer("Только для хозяина.", show_alert=True)
        return

    await query.answer()

    data = query.data or ""
    if not data.startswith("kb:"):
        return

    target = data[3:]

    if target == "cancel":
        context.user_data.pop("kb_target", None)
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text("❌ Отменено.")
        return

    context.user_data["kb_target"] = target
    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(
        f"✏️ Файл: {target}\n\n"
        f"Напишите текст — я добавлю его в конец файла.\n"
        f"Чтобы отменить — напишите «отмена»."
    )


# ============ ОБРАБОТЧИК ГРУППЫ ============

async def handle_group_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user is None or update.message is None:
        return

    if update.effective_user.id == context.bot.id:
        return

    text = (update.message.text or "").strip()
    if not text:
        return

    if update.effective_user.id == ADMIN_ID:
        low_test = text.lower().strip(" !?.,;:")
        if low_test not in cfg.GREETING_WORDS:
            return

    user_name = update.effective_user.first_name or "Кто-то"
    username = f"@{update.effective_user.username}" if update.effective_user.username else "(без username)"
    low = text.lower()

    print(f"[group] {user_name} {username}: {text[:100]}")

    if any(w in low for w in cfg.HOT_LEAD_WORDS):
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"🔥 ГОРЯЧИЙ ЛИД в группе!\n\n👤 {user_name} {username}\n💬 {text}",
            )
        except Exception as e:
            print(f"[bot] не смог уведомить: {e}")
        return

    if any(w in low for w in cfg.GREETING_WORDS):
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

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user is None:
        return
    user_id = update.effective_user.id
    user_name = update.effective_user.first_name or "друг"

    if is_owner(update):
        await update.message.reply_text(
            f"Привет, хозяин! 🫡\n\n"
            f"Система на связи.\n"
            f"Ваш ID: {user_id}\n"
            f"Канал: {CHANNEL_ID}\n"
            f"Группа: {GROUP_ID or 'не указана'}\n\n"
            f"Как пользоваться:\n"
            f"• Напишите тему — сгенерирую пост с кнопками\n"
            f"• Жмите ✅ — пост уйдёт в канал\n"
            f"• Напишите «базы» — выберу файл базы знаний\n"
            f"• Напишите «обнови рынок: ...» — обновлю цены на сайте\n\n"
            f"{cfg.COMMANDS_HINT}",
            reply_markup=get_main_keyboard(),
        )
    else:
        await update.message.reply_text(
            f"Здравствуйте, {user_name}!\n\n"
            f"Это официальный бот канала «Казань · Недвижимость · Переезд».\n\n"
            f"Запросы принимаются через канал."
        )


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
            + cfg.COMMANDS_HINT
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

    # 0. Ждём текст для выбранного файла базы знаний (после нажатия кнопки)
    kb_target = context.user_data.get("kb_target")
    if kb_target:
        if low.strip(" !?.,;:") in {"отмена", "cancel", "стоп"}:
            context.user_data.pop("kb_target", None)
            await update.message.reply_text("❌ Отменено.")
            return
        ok, msg = ku.append_to_knowledge(kb_target, text)
        context.user_data.pop("kb_target", None)
        await update.message.reply_text(f"✅ {msg}" if ok else f"❌ {msg}")
        return

    # 1. Показ списка баз с кнопками
    if low.strip(" !?.,;:") in {"базы", "база", "список баз", "какие базы"}:
        lines = ["📚 База знаний сайта:\n"]
        for fname, desc in cfg.KNOWLEDGE_FILES.items():
            lines.append(f"• {fname} — {desc}")

        keyboard = [
            [InlineKeyboardButton(fname, callback_data=f"kb:{fname}")]
            for fname in cfg.KNOWLEDGE_FILES
        ]
        keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data="kb:cancel")])

        await update.message.reply_text(
            "\n".join(lines) + "\n\n👇 Выбери файл, куда добавить:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    # 2. Правка поста: «переделай: ...»
    for prefix in cfg.REFINE_PREFIXES:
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

    # 3. Обновление цен: «обнови цены: ...»
    for prefix in cfg.PRICE_UPDATE_PREFIXES:
        if low.startswith(prefix):
            new_prices = text[len(prefix):].strip()
            if not new_prices:
                await update.message.reply_text(
                    "Хозяин, укажите новые цены после «обнови цены:».\n"
                    "Пример:\n"
                    "обнови цены:\n"
                    "Студия новостройка: от 6 000 000\n"
                    "1-комн вторичка: от 5 000 000"
                )
                return
            try:
                count, path = u.update_prices_from_text(new_prices)
                await update.message.reply_text(
                    f"✅ Принял новые цены, хозяин.\n\n"
                    f"Обновлено позиций: {count}\n"
                    f"Дата обновления: сегодня\n"
                    f"Файл: {path}\n\n"
                    f"Справочник теперь актуален."
                )
            except FileNotFoundError as e:
                await update.message.reply_text(f"❌ {e}")
            except ValueError as e:
                await update.message.reply_text(f"❌ Не могу разобрать цены: {e}")
            except Exception as e:
                await update.message.reply_text(f"❌ Ошибка обновления: {str(e)[:500]}")
            return

    # 4. Обновление market.json (Рыночный пульс на сайте)
    for prefix in cfg.MARKET_UPDATE_PREFIXES:
        if low.startswith(prefix):
            data_text = text[len(prefix):].strip()
            if not data_text:
                await update.message.reply_text(
                    "Хозяин, пришлите данные после «обнови рынок:».\n\n"
                    "Формат через запятую:\n"
                    "обнови рынок: new_build=220000, secondary=150000, "
                    "primary=15,7%, secondary_mort=16%, one_room=7800000\n\n"
                    "Ключи:\n"
                    "• new_build — цена новостройки за кв.м\n"
                    "• secondary — цена вторички за кв.м\n"
                    "• primary — ставка ипотеки новостройки\n"
                    "• secondary_mort — ставка ипотеки вторички\n"
                    "• family — семейная ипотека\n"
                    "• it — IT-ипотека\n"
                    "• studio, one_room, two_room — средние цены по комнатам"
                )
                return
            try:
                old = {}
                if mu.LOCAL_PATH.exists():
                    old = json.loads(mu.LOCAL_PATH.read_text(encoding="utf-8"))

                for chunk in data_text.replace("\n", ",").split(","):
                    if "=" not in chunk:
                        continue
                    k, v = chunk.split("=", 1)
                    k, v = k.strip(), v.strip()
                    if not k:
                        continue
                    if k == "new_build":
                        old.setdefault("price_per_sqm", {})["new_build_median"] = int(v)
                    elif k == "secondary":
                        old.setdefault("price_per_sqm", {})["secondary_median"] = int(v)
                    elif k == "primary":
                        old.setdefault("mortgage", {})["primary"] = v
                    elif k == "secondary_mort":
                        old.setdefault("mortgage", {})["secondary"] = v
                    elif k == "family":
                        old.setdefault("mortgage", {})["family"] = v
                    elif k == "it":
                        old.setdefault("mortgage", {})["it"] = v
                    elif k == "one_room":
                        old.setdefault("average_price", {})["one_room"] = int(v)
                    elif k == "two_room":
                        old.setdefault("average_price", {})["two_room"] = int(v)
                    elif k == "studio":
                        old.setdefault("average_price", {})["studio"] = int(v)

                old["updated"] = datetime.now().strftime("%Y-%m-%d")

                ok, msg = mu.update_market(old)
                if ok:
                    await update.message.reply_text(f"✅ {msg}")
                else:
                    await update.message.reply_text(f"❌ {msg}")
            except Exception as e:
                await update.message.reply_text(f"❌ Ошибка: {str(e)[:300]}")
            return

    # 5. Добавление в базу знаний (без кнопок, текстом)
    for prefix in cfg.KNOWLEDGE_ADD_PREFIXES:
        if low.startswith(prefix):
            payload = text[len(prefix):].strip()
            if not payload:
                await update.message.reply_text(
                    "Хозяин, формат такой:\n"
                    "добавь в базу districts.txt: Ново-Савиновский — самый густонаселённый\n\n"
                    "Или напишите «базы» — там кнопки выбора файла."
                )
                return
            if ":" in payload:
                filename, content = payload.split(":", 1)
                filename = filename.strip()
                content = content.strip()
            else:
                filename = "faq.txt"
                content = payload

            if not content:
                await update.message.reply_text("Хозяин, текст после имени файла пустой.")
                return

            ok, msg = ku.append_to_knowledge(filename, content)
            await update.message.reply_text(f"✅ {msg}" if ok else f"❌ {msg}")
            return
    # 4.5. Показать файл: «покажи metro.txt»
    for prefix in cfg.KNOWLEDGE_SHOW_PREFIXES:
        if low.startswith(prefix):
            fname = text[len(prefix):].strip()
            if not fname:
                await update.message.reply_text(
                    "Хозяин, укажите имя файла: покажи metro.txt"
                )
                return
            content, msg = ku.show_file(fname)
            if content is None:
                await update.message.reply_text(f"❌ {msg}")
                return
            if len(content) > 3800:
                preview = content[:3800] + "\n\n[...обрезано, файл длинный...]"
            else:
                preview = content
            await update.message.reply_text(f"📄 {msg}:\n\n{preview}")
            return
    # 4.55. ПЕРЕЗАПИСЬ ФАЙЛА: «перезапиши файл prices.txt: <текст>»
    if low.startswith("перезапиши файл"):
        payload = text[len("перезапиши файл"):].strip()
        if ":" not in payload:
            await update.message.reply_text(
                "Хозяин, формат такой:\nперезапиши файл prices.txt: \n<ваш новый текст>"
            )
            return
        
        filename, new_content = payload.split(":", 1)
        filename = filename.strip()
        new_content = new_content.strip()
        
        if not new_content:
            await update.message.reply_text("❌ Хозяин, вы не прислали новый текст для файла.")
            return
            
        ok, msg = ku.overwrite_knowledge(filename, new_content)
        if ok:
            await update.message.reply_text(f"✅ {msg}\n(Файл полностью перезаписан)")
        else:
            await update.message.reply_text(f"❌ {msg}")
        return
    # 4.6. Удалить из файла
    for prefix in cfg.KNOWLEDGE_DELETE_PREFIXES:
        if low.startswith(prefix):
            payload = text[len(prefix):].strip()
            if ":" not in payload:
                await update.message.reply_text(
                    "Хозяин, формат:\nудали из metro.txt: фрагмент"
                )
                return
            fname, fragment = payload.split(":", 1)
            ok, msg = ku.delete_from_knowledge(fname.strip(), fragment.strip())
            await update.message.reply_text(f"✅ {msg}" if ok else f"❌ {msg}")
            return

    # 4.7. Заменить в файле
    for prefix in cfg.KNOWLEDGE_REPLACE_PREFIXES:
        if low.startswith(prefix):
            payload = text[len(prefix):].strip()
            if ":" not in payload or "->" not in payload:
                await update.message.reply_text(
                    "Хозяин, формат:\nзамени в metro.txt: старое -> новое"
                )
                return
            fname, rest = payload.split(":", 1)
            old_frag, new_frag = rest.split("->", 1)
            ok, msg = ku.replace_in_knowledge(
                fname.strip(), old_frag.strip(), new_frag.strip()
            )
            await update.message.reply_text(f"✅ {msg}" if ok else f"❌ {msg}")
            return

    # 6. Служебные вопросы
    low_norm = low.strip()
    if low_norm in cfg.BOT_QUESTIONS:
        await update.message.reply_text(cfg.BOT_ANSWER)
        return
    if low_norm in cfg.HOW_ARE_YOU:
        await update.message.reply_text(cfg.HOW_ARE_YOU_ANSWER)
        return
    if low_norm in cfg.WHAT_CAN_YOU:
        await show_help(update, context)
        return

    # 7. Горячие слова
    low_clean = low.strip(" !?.,;:")

    if low_clean in cfg.PING_WORDS:
        await update.message.reply_text("Слушаюсь, хозяин. pong 🏓")
        return
    if low_clean in cfg.PUBLISH_WORDS:
        await publish_last_post(update, context)
        return
    if low_clean in cfg.STATUS_WORDS:
        await show_status(update, context)
        return
    if low_clean in cfg.PRICES_WORDS:
        await show_prices(update, context)
        return
    if low_clean in cfg.QUEUE_WORDS:
        await show_queue(update, context)
        return
    if low_clean in cfg.HELP_WORDS:
        await show_help(update, context)
        return

    # 8. Короткие проверки
    if len(text) < 5:
        await update.message.reply_text(
            "Хозяин, тема слишком короткая. Напишите подробнее.\n\n" + cfg.COMMANDS_HINT
        )
        return

    if text.endswith("?") and len(text) < 40:
        await update.message.reply_text(cfg.BOT_ANSWER)
        return

    # 9. Тема поста
    await generate_post(update, text)


# ============ ПЛАНИРОВЩИКИ ============

async def check_prices_monthly(context: ContextTypes.DEFAULT_TYPE):
    """Напоминание 2-го числа каждого месяца про справочник цен."""
    age, date_str = u.get_prices_age()
    if date_str is None:
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text="⚠️ Хозяин, 2-е число. Справочник цен не найден или в нём нет даты.",
            )
        except Exception:
            pass
        return

    if age is None:
        msg = "⚠️ Хозяин, 2-е число. Не могу определить возраст справочника."
    elif age > 30:
        msg = (
            f"📅 Хозяин, 2-е число.\n\n"
            f"⚠️ Справочник цен устарел.\n"
            f"Обновлён {age} дней назад.\n\n"
            f"Пора обновить — напишите боту: «обнови цены: ...»"
        )
    elif age > 25:
        msg = (
            f"📅 Хозяин, 2-е число.\n\n"
            f"⏰ Скоро устареет. Обновлён {age} дней назад."
        )
    else:
        msg = (
            f"📅 Хозяин, 2-е число.\n\n"
            f"✅ Справочник свежий. Обновлён {age} дней назад."
        )

    try:
        await context.bot.send_message(chat_id=ADMIN_ID, text=msg)
    except Exception as e:
        print(f"[bot] не смог отправить напоминание: {e}")


async def check_github_token_daily(context: ContextTypes.DEFAULT_TYPE):
    """Раз в день проверяет срок действия GitHub-токена."""
    days = mu.days_until_expire()
    if days is None:
        return
    if days <= 10:
        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=(
                    f"⚠️ Хозяин, GitHub-токен истекает через {days} дней.\n\n"
                    f"Пора создать новый: github.com/settings/tokens\n"
                    f"И обновить в:\n"
                    f"• .env (локально)\n"
                    f"• Render → kazan-bot-realty → Environment"
                ),
            )
        except Exception as e:
            print(f"[bot] не смог напомнить про токен: {e}")


# ============ ОШИБКИ ============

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


# ============ ЗАПУСК ============

def main():
    print("Бот запускается...")
    print(f"Хозяин (ID): {ADMIN_ID}")
    print(f"Канал: {CHANNEL_ID}")
    print(f"Группа: {GROUP_ID or 'не указана'}")

    st = db.stats()
    print(f"[db] Постов: {st['total']}, черновиков {st['draft']}, опубликовано {st['published']}, отклонено {st['rejected']}")

    days = mu.days_until_expire()
    if days is not None:
        print(f"[github] Токен истекает через {days} дней")

    app = Application.builder().token(TOKEN).build()

    # Постоянные кнопки внизу
    from telegram.ext import MessageHandler as _MH, filters as _f
    app.add_handler(_MH(_f.TEXT & _f.Regex(r"^(📚 База знаний|📊 Данные|⚙️ Действия)$"), handle_menu_button))
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("ping", cmd_ping))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("post", cmd_post))
    app.add_handler(CommandHandler("publish", cmd_publish))
    app.add_handler(CommandHandler("prices", cmd_prices))

    # Кнопки базы знаний — регистрируем ПЕРВЫМИ, чтобы не перехватились другими
    app.add_handler(CallbackQueryHandler(handle_menu_inline, pattern=r"^menu_"))
    app.add_handler(CallbackQueryHandler(handle_kb_button, pattern=r"^kb:"))
    app.add_handler(CallbackQueryHandler(handle_show_file, pattern=r"^showfile:"))
    # Кнопки постов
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

    # Планировщики
    try:
        app.job_queue.run_monthly(
            check_prices_monthly,
            when=time(hour=9, minute=0),
            day=2,
            name="monthly_prices_check",
        )
        print("[job] Напоминание про цены: 2-е число, 9:00")
    except Exception as e:
        print(f"[job] Не смог запланировать напоминание про цены: {e}")

    try:
        app.job_queue.run_daily(
            check_github_token_daily,
            time=time(hour=10, minute=0),
            name="daily_github_token_check",
        )
        print("[job] Проверка GitHub-токена: каждый день в 10:00")
    except Exception as e:
        print(f"[job] Не смог запланировать проверку токена: {e}")

    print("Бот запущен. Открой Telegram и напиши /start своему боту.")
    print("Чтобы остановить — нажми Ctrl+C в терминале.")

    async def start_all():
        asyncio.create_task(run_health_server())
        await app.initialize()
        await app.start()
        await app.updater.start_polling(allowed_updates=Update.ALL_TYPES)
        while True:
            await asyncio.sleep(3600)

    try:
        asyncio.run(start_all())
    except (KeyboardInterrupt, SystemExit):
        print("Бот остановлен.")


if __name__ == "__main__":
    main()