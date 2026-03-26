import os
import telebot
from telebot import types
import sqlite3

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CREATOR_ID = 6814552164

bot = telebot.TeleBot(TOKEN)

conn = sqlite3.connect("bot.db", check_same_thread=False)
cursor = conn.cursor()

# ===== БАЗА =====
cursor.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER)")
cursor.execute("CREATE TABLE IF NOT EXISTS admins (user_id INTEGER, role TEXT)")
cursor.execute("CREATE TABLE IF NOT EXISTS banned (user_id INTEGER)")
conn.commit()

role_levels = {
    "moderator": 1,
    "admin": 2,
    "zam": 3,
    "main": 4,
    "creator": 5
}

cursor.execute("INSERT OR IGNORE INTO admins VALUES (?, ?)", (CREATOR_ID, "creator"))
conn.commit()

user_states = {}
reply_map = {}
processed_messages = set()

# ===== ФУНКЦИИ =====
def get_role(user_id):
    cursor.execute("SELECT role FROM admins WHERE user_id=?", (user_id,))
    res = cursor.fetchone()
    return res[0] if res else None

def has_access(user_id, role):
    r = get_role(user_id)
    if not r:
        return False
    return role_levels[r] >= role_levels[role]

def is_banned(user_id):
    cursor.execute("SELECT * FROM banned WHERE user_id=?", (user_id,))
    return cursor.fetchone() is not None

def get_admins_by_role(min_role="zam"):
    cursor.execute("SELECT user_id, role FROM admins")
    admins = cursor.fetchall()
    return [uid for uid, role in admins if role_levels[role] >= role_levels[min_role]]

# ===== МЕНЮ =====
def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("📩 Написать", "ℹ️ О боте", "❓ Помощь")
    return markup

# ===== СТАРТ =====
@bot.message_handler(commands=['start'])
def start(message):
    uid = message.from_user.id

    if is_banned(uid):
        return

    cursor.execute("INSERT OR IGNORE INTO users VALUES (?)", (uid,))
    conn.commit()

    bot.send_message(message.chat.id, "👋 Привет!", reply_markup=main_menu())

# ===== ЖАЛОБА =====
@bot.message_handler(commands=['report'])
def report(message):
    user_states[message.from_user.id] = "report"
    bot.send_message(message.chat.id,
"""Здравствуйте, для отправки жалобы заполните форму:

Ваш игровой Nickname:
Игровой Nickname нарушителя:
Описание нарушения:
Прикрепите скриншот!""")

# ===== ОБРАБОТКА =====
@bot.message_handler(content_types=['text', 'photo', 'sticker', 'animation'])
def handle(message):
    user_id = message.from_user.id
    text = message.text if message.text else ""

    # ===== ЗАЩИТА =====
    if message.from_user.is_bot:
        return

    if message.message_id in processed_messages:
        return
    processed_messages.add(message.message_id)

    if is_banned(user_id):
        return

    if text.startswith("/"):
        return

    # ===== ОТВЕТ АДМИНА =====
    if message.reply_to_message:
        msg_id = message.reply_to_message.message_id

        if msg_id in reply_map and has_access(user_id, "moderator"):
            target = reply_map[msg_id]

            bot.copy_message(target, message.chat.id, message.message_id)
            bot.send_message(message.chat.id, "✅ Ответ отправлен")

            # ===== СЛЕЖКА =====
            try:
                admin = message.from_user
                user_chat = bot.get_chat(target)

                admin_name = admin.first_name
                admin_username = f"@{admin.username}" if admin.username else "нет"

                user_name = user_chat.first_name
                user_username = f"@{user_chat.username}" if user_chat.username else "нет"

                bot.send_message(
                    CREATOR_ID,
                    f"👁 Слежка\n\n"
                    f"👮 Админ: {admin_name} ({admin_username}) [{user_id}]\n"
                    f"👤 Пользователь: {user_name} ({user_username}) [{target}]"
                )

                bot.copy_message(CREATOR_ID, message.chat.id, message.message_id)

            except:
                pass

            return

    # ===== ЖАЛОБА =====
    if user_states.get(user_id) == "report":
        for admin in get_admins_by_role("zam"):
            sent = bot.copy_message(admin, message.chat.id, message.message_id)
            reply_map[sent.message_id] = user_id

        bot.send_message(message.chat.id, "✅ Жалоба отправлена")
        user_states[user_id] = None
        return

    # ===== НАПИСАТЬ =====
    if user_states.get(user_id) == "waiting":
        for admin in get_admins_by_role("moderator"):
            sent = bot.copy_message(admin, message.chat.id, message.message_id)
            reply_map[sent.message_id] = user_id

        bot.send_message(message.chat.id, "✅ Отправлено")
        user_states[user_id] = None
        return

    # ===== КНОПКИ =====
    if text == "📩 Написать":
        user_states[user_id] = "waiting"
        bot.send_message(message.chat.id, "✉️ Напишите сообщение:")

    elif text == "ℹ️ О боте":
        bot.send_message(message.chat.id, "🤖 Бот поддержки")

    elif text == "❓ Помощь":
        bot.send_message(message.chat.id,
"""Здравствуйте! Я бот поддержки AVANGARD

📌 Команды:
/report — жалоба
/start — перезапуск""")

    else:
        bot.send_message(message.chat.id, "👇", reply_markup=main_menu())

bot.infinity_polling(skip_pending=True)
