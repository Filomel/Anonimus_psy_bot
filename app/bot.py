from __future__ import annotations
import asyncio
import html
import logging
import os
import random
import string
from aiohttp import web

from telegram import Update
from telegram.constants import ChatType, ParseMode
from telegram.ext import (
    Application, ApplicationBuilder,
    CommandHandler, MessageHandler,
    ContextTypes, filters,
)

# === ENV ===
BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])  # единственный адресат

# === LOGGING (минимум) ===
logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
log = logging.getLogger("anonpsych")


def gen_code(n: int = 6) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(random.choice(alphabet) for _ in range(n))


# --- handlers ---

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat.type == ChatType.PRIVATE:
        await update.message.reply_text(
            "Привет! Это анонимный бот.\n\n"
            "Отправьте текст вопроса — я передам его психологу.\n"
            "Вы получите только подтверждение приёма. Ответы в канал вместе с вашими вопросами."
        )


async def on_private_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    if not msg or not (msg.text or msg.caption):
        return
    text = (msg.text or msg.caption or "").strip()
    if not text:
        return

    code = gen_code()

    # 1) подтверждение автору — единственное сообщение в ЛС
    await msg.reply_text("Сообщение принято.")

    # 2) отправка админу как НОВОЕ сообщение бота (без forward/copy)
    header = f"<b>Вопрос #{code}</b> (анонимно)"
    body = html.escape(text)
    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=f"{header}\n\n{body}",
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


# --- health server (liveness/readiness) ---

async def handle_health(request: web.Request) -> web.Response:
    return web.Response(text="ok")


async def main() -> None:
    tg_app: Application = ApplicationBuilder().token(BOT_TOKEN).build()

    tg_app.add_handler(CommandHandler("start", cmd_start))
    tg_app.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
            on_private_text
        )
    )

    # aiohttp на нестандартном локальном порту (только loopback)
    aio = web.Application()
    aio.router.add_get("/health", handle_health)
    runner = web.AppRunner(aio)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 18080)
    await site.start()

    log.warning("Bot starting")

    # Важно: запускаем PTB вручную в текущем event loop (без run_polling)
    await tg_app.initialize()
    await tg_app.start()
    await tg_app.updater.start_polling()

    try:
        # держим процесс живым
        await asyncio.Event().wait()
    finally:
        await tg_app.updater.stop()
        await tg_app.stop()
        await tg_app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
