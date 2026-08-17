import os
import re
import requests

from telegram import Update, InputFile
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# ============================================================
# SETTINGS
# ============================================================

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
SUPADATA_API_KEY = os.environ["SUPADATA_API_KEY"]


# ============================================================
# YOUTUBE URL
# ============================================================

def extract_youtube_url(text):
    patterns = [
        r"https?://(?:www\.)?youtube\.com/watch\?v=[^\s&]+",
        r"https?://(?:www\.)?youtu\.be/[^\s?]+",
        r"https?://(?:www\.)?youtube\.com/shorts/[^\s?]+",
    ]

    for pattern in patterns:
        match = re.search(pattern, text)

        if match:
            return match.group(0)

    return None


# ============================================================
# SRT TIME
# ============================================================

def format_srt_time(milliseconds):
    milliseconds = int(milliseconds)

    hours = milliseconds // 3_600_000

    milliseconds %= 3_600_000

    minutes = milliseconds // 60_000

    milliseconds %= 60_000

    seconds = milliseconds // 1_000

    milliseconds %= 1_000

    return (
        f"{hours:02}:"
        f"{minutes:02}:"
        f"{seconds:02},"
        f"{milliseconds:03}"
    )


# ============================================================
# GET PERSIAN TRANSCRIPT
# ============================================================

def get_persian_transcript(youtube_url):

    response = requests.get(
        "https://api.supadata.ai/v1/youtube/transcript",
        params={
            "url": youtube_url,
            "lang": "fa",
        },
        headers={
            "x-api-key": SUPADATA_API_KEY,
        },
        timeout=90,
    )

    print(
        "Supadata status:",
        response.status_code
    )

    print(
        "Supadata response:",
        response.text[:1000]
    )

    if not response.ok:
        raise Exception(
            f"Supadata HTTP "
            f"{response.status_code}: "
            f"{response.text[:500]}"
        )

    data = response.json()

    # زبان واقعی‌ای که Supadata برگردانده
    returned_language = (
        data.get("lang") or ""
    ).lower()

    # زبان‌های موجود برای ویدئو
    available_languages = [
        str(x).lower()
        for x in data.get(
            "availableLangs",
            []
        )
    ]

    print(
        "Returned language:",
        returned_language
    )

    print(
        "Available languages:",
        available_languages
    )

    # --------------------------------------------------------
    # VERY IMPORTANT
    #
    # اگر Supadata به جای فارسی یک زبان دیگر برگرداند،
    # آن را قبول نمی‌کنیم.
    # --------------------------------------------------------

    if returned_language not in (
        "fa",
        "fa-ir",
        "persian",
    ):

        raise Exception(
            "NO_PERSIAN_TRANSCRIPT"
        )

    content = data.get(
        "content",
        []
    )

    if not isinstance(
        content,
        list
    ):

        raise Exception(
            "Transcript content is not segmented."
        )

    if not content:

        raise Exception(
            "NO_PERSIAN_TRANSCRIPT"
        )

    segments = []

    for item in content:

        text = str(
            item.get(
                "text",
                ""
            )
        ).strip()

        if not text:
            continue

        # Supadata timestamps are milliseconds
        start = int(
            item.get(
                "offset",
                0
            )
        )

        duration = int(
            item.get(
                "duration",
                0
            )
        )

        end = start + duration

        segments.append(
            {
                "start": start,
                "end": end,
                "text": text,
            }
        )

    if not segments:

        raise Exception(
            "NO_PERSIAN_TRANSCRIPT"
        )

    return segments


# ============================================================
# CREATE SRT
# ============================================================

def create_srt(segments):

    output = []

    for index, segment in enumerate(
        segments,
        start=1
    ):

        output.append(
            str(index)
        )

        output.append(
            f"{format_srt_time(segment['start'])}"
            f" --> "
            f"{format_srt_time(segment['end'])}"
        )

        output.append(
            segment["text"]
        )

        output.append("")

    return "\n".join(
        output
    )


# ============================================================
# START
# ============================================================

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    await update.message.reply_text(
        "سلام 👋\n\n"
        "لینک YouTube را بفرست.\n"
        "اگر زیرنویس فارسی خود ویدئو موجود باشد، "
        "همان را به صورت فایل SRT می‌فرستم."
    )


# ============================================================
# HANDLE VIDEO LINK
# ============================================================

async def handle_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    youtube_url = extract_youtube_url(
        update.message.text
    )

    if not youtube_url:

        await update.message.reply_text(
            "❌ لینک YouTube معتبر نیست."
        )

        return

    status = await update.message.reply_text(
        "🔎 در حال بررسی زیرنویس فارسی..."
    )

    try:

        # ----------------------------------------------------
        # GET PERSIAN TRANSCRIPT
        # ----------------------------------------------------

        segments = get_persian_transcript(
            youtube_url
        )

        # ----------------------------------------------------
        # CREATE SRT
        # ----------------------------------------------------

        srt_content = create_srt(
            segments
        )

        filename = (
            "subtitle-fa.srt"
        )

        with open(
            filename,
            "w",
            encoding="utf-8-sig"
        ) as file:

            file.write(
                srt_content
            )

        # ----------------------------------------------------
        # SEND FILE
        # ----------------------------------------------------

        await status.edit_text(
            "✅ زیرنویس فارسی پیدا شد!\n"
            "📥 در حال ارسال فایل..."
        )

        with open(
            filename,
            "rb"
        ) as file:

            await update.message.reply_document(
                document=InputFile(
                    file,
                    filename=filename
                ),
                caption=(
                    "🇮🇷 زیرنویس فارسی آماده است."
                )
            )

        # ----------------------------------------------------
        # DELETE TEMP FILE
        # ----------------------------------------------------

        try:

            os.remove(
                filename
            )

        except OSError:

            pass

        try:

            await status.delete()

        except Exception:

            pass

    except Exception as e:

        print(
            "ERROR:",
            repr(e)
        )

        if str(e) == (
            "NO_PERSIAN_TRANSCRIPT"
        ):

            await status.edit_text(
                "❌ این ویدئو زیرنویس فارسی "
                "قابل دریافت ندارد.\n\n"
                "فعلاً ترجمه خودکار را انجام "
                "نمی‌دهم."
            )

        else:

            await status.edit_text(
                "❌ خطا رخ داد:\n\n"
                f"{type(e).__name__}: "
                f"{str(e)[:700]}"
            )


# ============================================================
# BOT
# ============================================================

app = (
    Application
    .builder()
    .token(
        TELEGRAM_TOKEN
    )
    .build()
)

app.add_handler(
    CommandHandler(
        "start",
        start
    )
)

app.add_handler(
    MessageHandler(
        filters.TEXT
        & ~filters.COMMAND,
        handle_message
    )
)

print(
    "Bot is running..."
)

app.run_polling()
