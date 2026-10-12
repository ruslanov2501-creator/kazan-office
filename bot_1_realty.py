import os
from pathlib import Path

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from dotenv import load_dotenv

load_dotenv()

BASE = Path(__file__).resolve().parent
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ADMIN_ID = int(os.environ["TELEGRAM_ADMIN_ID"])


def is_owner(update: Update) -> bool:
    """Проверяет, пишет ли хозяин."""
    return update.effective_user.id == ADMIN_ID


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_name = update.effective_user.first_name or "друг"

    if is_owner(update):
        text = (
            f"Привет, хозяин! 🫡\n\n"
            f"Система на связи.\n"
            f"Ваш ID: {user_id}\n"
            f"Статус: администратор\n\n"
            f"Доступные команды:\n"
            f"/start — это сообщение\n"
            f"/id — узнать ID\n"
            f"/ping — проверка связи\n"
            f"/status — состояние системы\n\n"
            f"Скоро добавлю:\n"
            f"/post <тема> — сгенерировать пост\n"
            f"/prices — проверить справочник цен\n"
            f"/queue — очередь на публикацию"
        )
    else:
        text = (
            f"Здравствуйте, {user_name}!\n\n"
            f"Это официальный бот канала\n"
            f"«Казань · Недвижимость · Переезд».\n\n"
            f"Запросы принимаются через канал.\n"
            f"Если хотите связаться — напишите владельцу канала."
        )

    await update.message.reply_text(text)


async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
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

    prices_path = BASE / "data" / "prices.txt"
    prompts_path = BASE / "prompts" / "editor_v1.txt"
    output_dir = BASE / "output"

    prices_ok = "✅" if prices_path.exists() else "❌"
    prompt_ok = "✅" if prompts_path.exists() else "❌"

    if output_dir.exists():
        posts_count = len(list(output_dir.glob("*.txt")))
    else:
        posts_count = 0

    text = (
        f"📊 Состояние системы, хозяин:\n\n"
        f"{prices_ok} Справочник цен: data/prices.txt\n"
        f"{prompt_ok} Промпт редактора: prompts/editor_v1.txt\n"
        f"📁 Постов в output: {posts_count}\n"
        f"🤖 Бот: работает\n"
        f"🧠 Модель: Groq openai/gpt-oss-120b\n"
    )

    await update.message.reply_text(text)


def main():
    print("Бот запускается...")
    print(f"Хозяин (ID): {ADMIN_ID}")
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("ping", cmd_ping))
    app.add_handler(CommandHandler("status", cmd_status))

    print("Бот запущен. Открой Telegram и напиши /start своему боту.")
    print("Чтобы остановить — нажми Ctrl+C в терминале.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()