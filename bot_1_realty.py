import os
from pathlib import Path

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from dotenv import load_dotenv

load_dotenv()

BASE = Path(__file__).resolve().parent
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ADMIN_ID = int(os.environ["TELEGRAM_ADMIN_ID"])


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_name = update.effective_user.first_name or "друг"

    if user_id == ADMIN_ID:
        text = (
            f"Привет, братан! 👋\n\n"
            f"Бот работает.\n"
            f"Твой ID: {user_id}\n"
            f"Роль: администратор\n\n"
            f"Доступные команды:\n"
            f"/start — это сообщение\n"
            f"/id — узнать свой ID\n"
            f"/ping — проверка связи"
        )
    else:
        text = (
            f"Привет, {user_name}!\n\n"
            f"Это бот канала «Казань · Недвижимость · Переезд».\n"
            f"Твой ID: {user_id}"
        )

    await update.message.reply_text(text)


async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    await update.message.reply_text(f"Твой Telegram ID: {user_id}")


async def cmd_ping(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("pong 🏓")


def main():
    print("Бот запускается...")
    print(f"Администратор ID: {ADMIN_ID}")
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("ping", cmd_ping))

    print("Бот запущен. Открой Telegram и напиши /start своему боту.")
    print("Чтобы остановить — нажми Ctrl+C в терминале.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()