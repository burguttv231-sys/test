import telebot
from telebot import types
import sqlite3
import os
from flask import Flask
from threading import Thread

# --- RENDER UCHUN WEB SERVER (BOT O'CHIB QOLMASLIGI UCHUN) ---
app = Flask('')

@app.route('/')
def home():
    return "Bot is running!"

def run():
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run)
    t.start()

# --- KONFIGURATSIYA ---
# Tokenni bevosita shu yerga yozsangiz ham bo'ladi
BOT_TOKEN = "8684826092:AAEPLRGSoJ4oAsXof_1WOWSJ0HjXKCKPZY8"
ADMIN_ID = 8577162147 

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# --- MA'LUMOTLAR BAZASI ---
def get_db():
    # Renderda ma'lumotlar o'chib ketmasligi uchun DB fayli nomi
    conn = sqlite3.connect('cinema_pro.db', check_same_thread=False)
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    cursor.executescript('''
    CREATE TABLE IF NOT EXISTS movies (code TEXT PRIMARY KEY, file_id TEXT, name TEXT, description TEXT, ad_text TEXT);
    CREATE TABLE IF NOT EXISTS channels (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT, url TEXT, name TEXT);
    CREATE TABLE IF NOT EXISTS apps (id INTEGER PRIMARY KEY AUTOINCREMENT, file_id TEXT, description TEXT);
    ''')
    conn.commit()
    conn.close()

init_db()

# --- OBUNANI TEKSHIRISH ---
def check_status(user_id):
    conn = get_db()
    curr = conn.cursor()
    curr.execute("SELECT chat_id FROM channels")
    rows = curr.fetchall()
    
    not_joined = []
    for row in rows:
        c_id = row[0]
        try:
            member = bot.get_chat_member(c_id, user_id)
            if member.status in ['left', 'kicked', 'None']:
                not_joined.append(c_id)
        except:
            not_joined.append(c_id)
    conn.close()
    return not_joined

def sub_markup(unsubs):
    markup = types.InlineKeyboardMarkup(row_width=1)
    conn = get_db()
    curr = conn.cursor()
    curr.execute("SELECT chat_id, url, name FROM channels")
    all_chans = curr.fetchall()
    
    for c_id, url, name in all_chans:
        if str(c_id) in [str(x) for x in unsubs]:
            markup.add(types.InlineKeyboardButton(text=f"📢 {name}", url=url))
    
    markup.add(types.InlineKeyboardButton(text="✅ Obunani tasdiqlash", callback_data="check_me"))
    conn.close()
    return markup

# --- ADMIN PANEL ---
def admin_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🎬 Kino qo'shish", callback_data="add_m"),
        types.InlineKeyboardButton("🗑 Kinoni o'chirish", callback_data="del_m"),
        types.InlineKeyboardButton("📢 Homiy qo'shish", callback_data="add_c"),
        types.InlineKeyboardButton("🗑 Homiyni o'chirish", callback_data="manage_c"),
        types.InlineKeyboardButton("📦 Dastur qo'shish", callback_data="add_a"),
        types.InlineKeyboardButton("🗑 Dasturni o'chirish", callback_data="manage_a")
    )
    return markup

# --- FOYDALANUVCHI REAKSIYALARI ---
@bot.message_handler(commands=['start'])
def welcome(message):
    uid = message.chat.id
    if uid == ADMIN_ID:
        bot.send_message(uid, "<b>👨‍💻 Admin Panelga xush kelibsiz!</b>", reply_markup=admin_keyboard())
        return

    unsubs = check_status(uid)
    if unsubs:
        bot.send_message(uid, "<b>👋 Salom! Botdan foydalanish uchun homiy kanallarga obuna bo'ling:</b>", 
                         reply_markup=sub_markup(unsubs))
    else:
        bot.send_message(uid, "🎬 <b>Tayyor! Kino kodini yuboring:</b>")

@bot.callback_query_handler(func=lambda call: call.data == "check_me")
def verify_btn(call):
    unsubs = check_status(call.from_user.id)
    if not unsubs:
        bot.edit_message_text("✅ Rahmat! Endi kino kodini yuborishingiz mumkin:", call.message.chat.id, call.message.message_id)
    else:
        bot.answer_callback_query(call.id, "❌ Hali hamma kanallarga obuna bo'lmadingiz!", show_alert=True)

@bot.message_handler(func=lambda m: m.chat.id != ADMIN_ID)
def movie_search(message):
    uid = message.chat.id
    unsubs = check_status(uid)
    if unsubs:
        bot.send_message(uid, "<b>⚠️ Yangi homiy kanallar aniqlandi!</b>\nDavom etish uchun a'zo bo'ling:", 
                         reply_markup=sub_markup(unsubs))
        return

    code = message.text.strip()
    conn = get_db()
    curr = conn.cursor()
    curr.execute("SELECT file_id, name, description, ad_text FROM movies WHERE code=?", (code,))
    res = curr.fetchone()
    conn.close()

    if res:
        f_id, name, desc, ad = res
        text = f"🎬 <b>Nomi:</b> {name}\n📝 <b>Tavsif:</b> {desc}"
        if ad: text += f"\n\n📢 {ad}"
        
        bot.send_video(uid, f_id, caption=text)
    else:
        bot.send_message(uid, "❌ Bunday kodli kino topilmadi.")

# --- ADMIN FUNKSIYALARI ---
@bot.callback_query_handler(func=lambda call: call.from_user.id == ADMIN_ID)
def admin_logic(call):
    if call.data == "add_m":
        msg = bot.send_message(ADMIN_ID, "🎬 Video yuboring va captionga <b>KODINI</b> yozing:")
        bot.register_next_step_handler(msg, m_step1)
    elif call.data == "add_c":
        msg = bot.send_message(ADMIN_ID, "📢 Kanal ID sini yozing (@kanal yoki -100...):")
        bot.register_next_step_handler(msg, c_step1)
    elif call.data == "manage_c":
        conn = get_db(); curr = conn.cursor(); curr.execute("SELECT id, name FROM channels")
        chans = curr.fetchall()
        if not chans: bot.answer_callback_query(call.id, "Kanallar yo'q"); return
        markup = types.InlineKeyboardMarkup()
        for i, n in chans: markup.add(types.InlineKeyboardButton(f"🗑 {n}", callback_data=f"delchan_{i}"))
        bot.edit_message_text("O'chirish uchun tanlang:", ADMIN_ID, call.message.message_id, reply_markup=markup)
    elif call.data.startswith("delchan_"):
        cid = call.data.split("_")[1]
        conn = get_db(); curr = conn.cursor(); curr.execute("DELETE FROM channels WHERE id=?", (cid,)); conn.commit(); conn.close()
        bot.answer_callback_query(call.id, "O'chirildi!")
        bot.send_message(ADMIN_ID, "Panel:", reply_markup=admin_keyboard())

# --- QADAMMA QADAM QO'SHISH ---
def m_step1(m):
    if not m.video or not m.caption: bot.send_message(ADMIN_ID, "❌ Xato! Video + Kod yuboring."); return
    d = {'f': m.video.file_id, 'c': m.caption.strip()}
    bot.register_next_step_handler(bot.send_message(ADMIN_ID, "Kino nomi:"), m_step2, d)

def m_step2(m, d):
    d['n'] = m.text
    bot.register_next_step_handler(bot.send_message(ADMIN_ID, "Tavsif:"), m_step3, d)

def m_step3(m, d):
    d['d'] = m.text
    bot.register_next_step_handler(bot.send_message(ADMIN_ID, "Reklama (/skip):"), m_fin, d)

def m_fin(m, d):
    ad = "" if m.text == "/skip" else m.text
    conn = get_db(); curr = conn.cursor()
    curr.execute("INSERT OR REPLACE INTO movies VALUES (?,?,?,?,?)", (d['c'], d['f'], d['n'], d['d'], ad))
    conn.commit(); conn.close()
    bot.send_message(ADMIN_ID, "✅ Saqlandi!", reply_markup=admin_keyboard())

def c_step1(m):
    cid = m.text
    bot.register_next_step_handler(bot.send_message(ADMIN_ID, "Ssilka (https://...):"), c_step2, cid)

def c_step2(m, cid):
    url = m.text
    bot.register_next_step_handler(bot.send_message(ADMIN_ID, "Kanal nomi:"), c_fin, cid, url)

def c_fin(m, cid, url):
    conn = get_db(); curr = conn.cursor()
    curr.execute("INSERT INTO channels (chat_id, url, name) VALUES (?,?,?)", (cid, url, m.text))
    conn.commit(); conn.close()
    bot.send_message(ADMIN_ID, "✅ Kanal qo'shildi!", reply_markup=admin_keyboard())

# --- ISHGA TUSHIRISH ---
if __name__ == "__main__":
    keep_alive() # Render uchun server
    bot.infinity_polling()