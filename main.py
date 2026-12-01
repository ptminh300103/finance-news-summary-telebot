
import logging

from datetime import time as clock_time

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
)

from config import (
    TELEGRAM_TOKEN,
    TELEGRAM_CHAT_ID,
    TIMEZONE,
    BRIEFING_HOUR,
    BRIEFING_MINUTE,
    REGIONS,
)

from briefing_service import (
    NoRecentNewsError,
    generate_briefing,
)


logging.basicConfig(
    format=(
        "%(asctime)s - %(name)s - "
        "%(levelname)s - %(message)s"
    ),
    level=logging.INFO,
)

logging.getLogger("httpx").setLevel(
    logging.WARNING
)

logger = logging.getLogger(__name__)


# ----- send formatted briefing messages to telegram -----
async def send_briefing(bot, chat_id, region, days=1):
    messages = await generate_briefing(
        region=region,
        days=days,
    )

    for message in messages:
        await bot.send_message(
            chat_id=chat_id,
            text=message,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )


# ----- handle manually requested market briefings -----
async def briefing_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    command = update.message.text.split()[0]
    region = command.split("@")[0].lstrip("/").lower()

    if region == "morning":
        region = "global"

    if region not in REGIONS:
        await update.message.reply_text(
            "Unsupported market region."
        )
        return

    days = 1

    if context.args:
        if len(context.args) != 1:
            await update.message.reply_text(
                f"Usage: /{region} [days]"
            )
            return

        try:
            days = int(context.args[0])
        except ValueError:
            await update.message.reply_text(
                "Days must be a whole number."
            )
            return

        if not 1 <= days <= 30:
            await update.message.reply_text(
                "Choose between 1 and 30 days."
            )
            return

    await update.message.reply_text(
        f"Preparing {region.title()} market briefing..."
    )

    try:
        await send_briefing(
            context.bot,
            update.effective_chat.id,
            region,
            days,
        )

    except NoRecentNewsError:
        logger.info(
            "No qualifying recent news available for %s",
            region,
        )
        await update.message.reply_text(
            "No qualifying recent news articles are available "
            "for this region and time period."
        )

    except Exception:
        logger.exception(
            "Briefing command failed"
        )

        await update.message.reply_text(
            "Unable to generate the briefing. "
            "Please try again later."
        )


# ----- send the scheduled global morning briefing -----
async def morning_job(
    context: ContextTypes.DEFAULT_TYPE,
):
    if not TELEGRAM_CHAT_ID:
        logger.warning(
            "TELEGRAM_CHAT_ID missing; "
            "scheduled briefing skipped"
        )
        return

    logger.info(
        "Starting scheduled global market briefing"
    )

    try:
        await send_briefing(
            context.bot,
            TELEGRAM_CHAT_ID,
            "global",
            1,
        )

        logger.info(
            "Scheduled global briefing completed"
        )

    except NoRecentNewsError:
        logger.info(
            "No qualifying recent news available for scheduled briefing"
        )
        await context.bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text=(
                "No qualifying recent market news was available "
                "for the last 24 hours."
            ),
        )

    except Exception:
        logger.exception(
            "Scheduled morning briefing failed"
        )


# ----- display available commands and instructions -----
async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = (
        "📊 PTM Market Briefing\n\n"
        "Global macro and cross-asset market intelligence.\n\n"
        "Automatic briefing: 8:00 AM Singapore time.\n\n"
        "Available commands:\n"
        "/morning - Generate a global briefing now\n"
        "/singapore - Singapore markets\n"
        "/china - China markets\n"
        "/japan - Japan markets\n"
        "/taiwan - Taiwan markets\n"
        "/us - United States markets\n"
        "/europe - European markets\n\n"
        "Add a number to specify lookback days.\n"
        "Example: /japan 7\n\n"
        "Each briefing includes market-moving news, "
        "cross-asset implications and source links."
    )

    await update.message.reply_text(message)


# ----- initialize telegram commands and daily scheduler -----
def main():
    if not TELEGRAM_TOKEN:
        raise ValueError(
            "TELEGRAM_TOKEN missing from .env"
        )

    if not TELEGRAM_CHAT_ID:
        raise ValueError(
            "TELEGRAM_CHAT_ID missing from .env"
        )

    app = (
        ApplicationBuilder()
        .token(TELEGRAM_TOKEN)
        .build()
    )

    app.add_handler(
        CommandHandler("start", start)
    )

    app.add_handler(
        CommandHandler("help", start)
    )

    for command in [
        "morning",
        "singapore",
        "china",
        "japan",
        "taiwan",
        "us",
        "europe",
    ]:
        app.add_handler(
            CommandHandler(
                command,
                briefing_command,
            )
        )

    if app.job_queue is None:
        raise RuntimeError(
            "JobQueue unavailable. Install "
            "python-telegram-bot[job-queue]."
        )

    app.job_queue.run_daily(
        morning_job,
        time=clock_time(
            BRIEFING_HOUR,
            BRIEFING_MINUTE,
            tzinfo=TIMEZONE,
        ),
        name="daily_global_briefing",
    )

    logger.info(
        "Finance News Bot started"
    )

    logger.info(
        "Daily briefing scheduled for %02d:%02d SGT",
        BRIEFING_HOUR,
        BRIEFING_MINUTE,
    )

    app.run_polling()


if __name__ == "__main__":
    main()
