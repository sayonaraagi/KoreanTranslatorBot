import os
import logging
import requests
from dotenv import load_dotenv
from deep_translator import GoogleTranslator
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

load_dotenv()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

HANGUL_RANGE = (0xAC00, 0xD7A3)
HANGUL_BASE = 0xAC00

INITIALS = [
    "к", "кк", "н", "т", "тт", "р", "м", "п", "пп", "с",
    "сс", "", "ч", "чч", "чх", "кх", "тх", "пх", "х",
]

MEDIALS = [
    "а", "э", "я", "йэ", "о", "е", "ё", "е", "о", "ва",
    "вэ", "ве", "ё", "у", "во", "вэ", "ви", "ю", "ы", "ый", "и",
]

FINALS = [
    "",   # (нет финали)
    "к",  # ㄱ
    "к",  # ㄲ
    "к",  # ㄳ
    "н",  # ㄴ
    "н",  # ㄵ
    "н",  # ㄶ
    "т",  # ㄷ
    "ль", # ㄹ
    "к",  # ㄺ
    "м",  # ㄻ
    "ль", # ㄼ
    "ль", # ㄽ
    "ль", # ㄾ
    "п",  # ㄿ
    "ль", # ㅀ
    "м",  # ㅁ
    "п",  # ㅂ
    "п",  # ㅄ
    "т",  # ㅅ
    "т",  # ㅆ
    "н",  # ㅇ
    "т",  # ㅈ
    "т",  # ㅊ
    "к",  # ㅋ
    "т",  # ㅌ
    "п",  # ㅍ
    "т",  # ㅎ
]


def transcribe_korean(text: str) -> str:
    LIAISON = {
        0:  ("", None),
        1:  ("", "г"),        # ㄱ
        2:  ("", "кк"),       # ㄲ
        3:  ("к", "с"),       # ㄳ
        4:  ("", "н"),        # ㄴ
        5:  ("н", "ч"),       # ㄵ
        6:  ("н", "ELIDE"),   # ㄶ (ㄴ+ㅎ, ㅎ выпадает)
        7:  ("", "д"),        # ㄷ
        8:  ("", "р"),        # ㄹ
        9:  ("ль", "г"),      # ㄺ
        10: ("ль", "м"),      # ㄻ
        11: ("ль", "б"),      # ㄼ
        12: ("ль", "с"),      # ㄽ
        13: ("ль", "тх"),     # ㄾ
        14: ("ль", "пх"),     # ㄿ
        15: ("ль", "ELIDE"),  # ㅀ (ㄹ+ㅎ, ㅎ выпадает)
        16: ("", "м"),        # ㅁ
        17: ("", "б"),        # ㅂ
        18: ("п", "с"),       # ㅄ
        19: ("", "с"),        # ㅅ
        20: ("", "сс"),       # ㅆ
        21: ("н", None),      # ㅇ (ng не может быть начальной, не переносится)
        22: ("", "ч"),        # ㅈ
        23: ("", "чх"),       # ㅊ
        24: ("", "кх"),       # ㅋ
        25: ("", "тх"),       # ㅌ
        26: ("", "пх"),       # ㅍ
        27: ("", "ELIDE"),    # ㅎ выпадает перед гласной
    }

    parsed = []
    for ch in text:
        code = ord(ch)
        if HANGUL_RANGE[0] <= code <= HANGUL_RANGE[1]:
            offset = code - HANGUL_BASE
            initial_idx = offset // (21 * 28)
            medial_idx = (offset % (21 * 28)) // 28
            final_idx = offset % 28
            parsed.append(["hangul", INITIALS[initial_idx], MEDIALS[medial_idx], final_idx])
        else:
            parsed.append(["other", ch])

    for i in range(len(parsed) - 1):
        cur = parsed[i]
        nxt = parsed[i + 1]
        if cur[0] != "hangul" or nxt[0] != "hangul":
            continue
        final_idx = cur[3]
        if final_idx == 0:
            continue
        if nxt[1] != "":
            continue

        retain, move = LIAISON[final_idx]
        if move is None:
            continue
        if move == "ELIDE":
            cur.append(retain)
        else:
            cur.append(retain)
            nxt[1] = move

    result = []
    for item in parsed:
        if item[0] == "hangul":
            final_str = item[4] if len(item) > 4 else FINALS[item[3]]
            result.append(item[1] + item[2] + final_str)
        else:
            result.append(item[1])
    return "".join(result)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def contains_korean(text: str) -> bool:
    """Проверяет, есть ли в тексте корейские символы."""
    return any(HANGUL_RANGE[0] <= ord(ch) <= HANGUL_RANGE[1] for ch in text)


def translate_text(text: str) -> tuple[str, str]:
    if contains_korean(text):
        source, dest = "ko", "ru"
        direction = "🇰🇷 → 🇷🇺"
    else:
        source, dest = "ru", "ko"
        direction = "🇷🇺 → 🇰🇷"

    translator = GoogleTranslator(source=source, target=dest)
    result = translator.translate(text)
    return result, direction


def get_alternative_meanings(text: str, source: str, target: str) -> list[str]:
    try:
        resp = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={
                "client": "gtx",
                "sl": source,
                "tl": target,
                "dt": ["t", "bd"],
                "q": text,
            },
            timeout=5,
        )
        data = resp.json()
    except Exception as e:
        logger.warning(f"Не удалось получить альтернативы: {e}")
        return []

    alternatives = []
    if len(data) > 1 and data[1]:
        for entry in data[1]:
            if len(entry) > 1 and isinstance(entry[1], list):
                alternatives.extend(entry[1])

    seen = set()
    unique = []
    for word in alternatives:
        if word not in seen:
            seen.add(word)
            unique.append(word)
    return unique


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "안녕하세요! 👋 Я бот-переводчик кореец↔русский.\n\n"
        "Просто отправь мне текст:\n"
        "• на корейском — переведу на русский\n"
        "• на русском — переведу на корейский"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Команды:\n"
        "/start — приветствие\n"
        "/help — помощь\n\n"
        "Просто пиши текст на русском или корейском — я переведу автоматически."
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if not text or not text.strip():
        return

    try:
        result, direction = translate_text(text)

        if contains_korean(text):
            source, dest = "ko", "ru"
            transcription = transcribe_korean(text)
        else:
            source, dest = "ru", "ko"
            transcription = transcribe_korean(result)

        reply = f"{direction}\n{result}\n\n🔊 Произношение: {transcription}"

        is_single_word = len(text.strip().split()) == 1
        if is_single_word:
            alternatives = get_alternative_meanings(text, source, dest)
            # убираем из списка то, что уже показали как основной перевод
            alternatives = [w for w in alternatives if w.lower() != result.lower()]
            if alternatives:
                alt_list = ", ".join(alternatives[:8])  # не более 8 штук, чтобы не спамить
                reply += f"\n\n📖 Другие значения: {alt_list}"

        await update.message.reply_text(reply)
    except Exception as e:
        logger.error(f"Ошибка перевода: {e}")
        await update.message.reply_text(
            "⚠️ Не удалось перевести текст. Попробуй ещё раз."
        )


def main():
    if not BOT_TOKEN:
        print(
            "ОШИБКА: не найден токен бота.\n"
            "Создай файл .env рядом со скриптом и добавь строку:\n"
            "TELEGRAM_BOT_TOKEN=твой_токен_от_BotFather"
        )
        return

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("Бот запущен. Нажми Ctrl+C для остановки.")
    app.run_polling()


if __name__ == "__main__":
    main()