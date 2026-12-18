import os
import json
import logging
from pathlib import Path

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
DB_PATH = Path("library.json")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
log = logging.getLogger(__name__)


def load_library():
    if DB_PATH.exists():
        try:
            return json.loads(DB_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            log.exception("Could not read library.json")
    return {}


def save_library(data):
    DB_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


library = load_library()


def is_admin(update: Update) -> bool:
    return bool(update.effective_user and update.effective_user.id == ADMIN_ID)


def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📚 المواد الدراسية", callback_data="all_subjects")],
        [InlineKeyboardButton("🔎 طريقة البحث", callback_data="help_search")]
    ])


def subject_keyboard():
    names = sorted(library.keys())
    rows = [
        [InlineKeyboardButton(f"📘 {name}", callback_data=f"subject:{name}")]
        for name in names
    ]
    rows.append([InlineKeyboardButton("⬅️ القائمة الرئيسية", callback_data="home")])
    return InlineKeyboardMarkup(rows)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "أهلاً بيج بمكتبة الملازم الجامعية 🌷\n\n"
        "اختاري المواد الدراسية، أو اكتبي اسم المادة حتى أبحث عنها.",
        reply_markup=main_menu()
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📚 طريقة الاستخدام:\n"
        "• اضغطي «المواد الدراسية» لعرض المواد.\n"
        "• أو اكتبي اسم المادة للبحث عنها.\n"
        "• اختاري المحاضرة حتى يصلك ملف PDF.\n\n"
        "لإضافة الملفات: المديرة ترسل ملف PDF إلى البوت "
        "وتكتب في وصفه:\n"
        "مادة: الاتصالات الرقمية | محاضرة: 1"
    )


async def handle_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "home":
        await query.edit_message_text(
            "أهلاً بيج بمكتبة الملازم الجامعية 🌷",
            reply_markup=main_menu()
        )
    elif data == "all_subjects":
        if not library:
            await query.edit_message_text(
                "ماكو مواد مضافة حالياً. راح تظهر المواد هنا من تضيفها المديرة.",
                reply_markup=main_menu()
            )
        else:
            await query.edit_message_text("اختاري المادة:", reply_markup=subject_keyboard())
    elif data == "help_search":
        await query.edit_message_text(
            "اكتبي اسم المادة برسالة، مثلاً: الاتصالات الرقمية",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("⬅️ رجوع", callback_data="home")]]
            )
        )
    elif data.startswith("subject:"):
        subject = data.split(":", 1)[1]
        docs = library.get(subject, [])
        if not docs:
            text = f"ماكو ملازم مضافة لمادة {subject} حالياً."
            keyboard = subject_keyboard()
        else:
            text = f"📘 مادة: {subject}\nاختاري المحاضرة:"
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton(f"📄 {d['title']}", callback_data=f"doc:{subject}:{i}")]
                for i, d in enumerate(docs)
            ] + [[InlineKeyboardButton("⬅️ المواد", callback_data="all_subjects")]])
        await query.edit_message_text(text, reply_markup=keyboard)
    elif data.startswith("doc:"):
        _, subject, index = data.split(":", 2)
        docs = library.get(subject, [])
        i = int(index)
        if i < 0 or i >= len(docs):
            await query.message.reply_text("الملف غير موجود حالياً.")
            return
        item = docs[i]
        await context.bot.send_document(
            chat_id=query.message.chat_id,
            document=item["file_id"],
            caption=f"📘 {subject}\n📄 {item['title']}"
        )


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        await update.message.reply_text("إضافة الملازم متاحة لمديرة المكتبة فقط.")
        return

    doc = update.message.document
    if not doc or not (doc.file_name or "").lower().endswith(".pdf"):
        await update.message.reply_text("أرسلي ملف PDF فقط.")
        return

    caption = update.message.caption or ""
    # Required caption format: مادة: اسم المادة | محاضرة: اسم المحاضرة
    parts = [p.strip() for p in caption.split("|")]
    subject = title = None
    for part in parts:
        if part.startswith("مادة:"):
            subject = part.replace("مادة:", "", 1).strip()
        elif part.startswith("محاضرة:"):
            title = part.replace("محاضرة:", "", 1).strip()

    if not subject or not title:
        await update.message.reply_text(
            "حتى أضيف الملف، اكتبي بوصفه بهذا الشكل:\n"
            "مادة: الاتصالات الرقمية | محاضرة: 1"
        )
        return

    library.setdefault(subject, []).append({
        "title": title,
        "file_id": doc.file_id,
        "file_name": doc.file_name or "lecture.pdf"
    })
    save_library(library)
    await update.message.reply_text(
        f"✅ تمت إضافة {title} إلى مادة {subject}."
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    if not text:
        return

    if is_admin(update) and text.startswith("/"):
        return

    matches = [name for name in library if text.casefold() in name.casefold()]
    if not matches:
        matches = [name for name in library if name.casefold() in text.casefold()]

    if matches:
        rows = [
            [InlineKeyboardButton(f"📘 {name}", callback_data=f"subject:{name}")]
            for name in matches
        ]
        await update.message.reply_text(
            "لقيت هاي المواد:",
            reply_markup=InlineKeyboardMarkup(rows)
        )
    else:
        await update.message.reply_text(
            "ما لكيت مادة بهذا الاسم. جربي تكتبين الاسم بشكل ثاني، "
            "أو اختاري «المواد الدراسية».",
            reply_markup=main_menu()
        )


async def my_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"Telegram user ID مالج هو: {update.effective_user.id}\n"
        "احتفظي بيه حتى تضيفيه كـ ADMIN_ID بإعدادات الاستضافة."
    )


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing. Set it as an environment variable.")
    if ADMIN_ID == 0:
        raise RuntimeError("ADMIN_ID is missing. Set it as an environment variable.")

    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("myid", my_id))
    app.add_handler(CallbackQueryHandler(handle_buttons))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    log.info("University library bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
