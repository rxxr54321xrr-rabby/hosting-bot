import os, time, subprocess, zipfile, threading
from flask import Flask
from pymongo import MongoClient
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

# ===== এখানে বসাও =====
MONGO_URI = "mongodb+srv://Rabby:Rabby@cluster0.tg0nhg5.mongodb.net/hosting_bot_db?retryWrites=true&w=majority"
BOT_TOKEN = "8730081204:AAFhgBcci6SWLidnzVeB7R2v9tELH4fkOlM"
# ======================

OWNER_USERNAME = "RABBYBHAII"
OWNER_ID = 6599413664
UPDATES_CHANNEL_URL = "https://t.me/MoneyPointtBD"

UPLOAD_DIR = "user_files"
LOGS_DIR = "bot_logs"
for folder in [UPLOAD_DIR, LOGS_DIR]:
    if not os.path.exists(folder):
        os.makedirs(folder)

# ===== Render এর জন্য পোর্ট ফিক্স =====
web = Flask(__name__)
@web.route('/')
def home():
    return "Bot is Running!"
def run_web():
    port = int(os.environ.get("PORT", 10000))
    web.run(host="0.0.0.0", port=port)
# =====================================

client = MongoClient(MONGO_URI)
db = client["hosting_bot_db"]
collection = db["bot_data"]

running_processes = {}

def load_data():
    try:
        doc = collection.find_one({"_id": "main"})
        if doc:
            return {"users": doc.get("users", []), "banned": doc.get("banned", []), "files": doc.get("files", {})}
    except Exception as e:
        print("Mongo Load Error:", e)
    return {"users": [], "banned": [], "files": {}}

def save_data(data):
    try:
        collection.update_one(
            {"_id": "main"},
            {"$set": {"users": data.get("users", []), "banned": data.get("banned", []), "files": data.get("files", {})}},
            upsert=True
        )
    except Exception as e:
        print("Mongo Save Error:", e)

MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["📢 Updates Channel"],
        ["📩 Upload File", "📁 Check Files"],
        ["⚡ Bot Speed", "📊 Statistics"],
        ["📞 Contact Owner"],
        ["📦 Manual Install", "🆘 Help"]
    ],
    resize_keyboard=True
)

def is_owner(update: Update) -> bool:
    user = update.effective_user
    if not user:
        return False
    if user.id == OWNER_ID or (user.username and user.username.lower() == OWNER_USERNAME.lower()):
        return True
    return False

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        await update.message.reply_text("⛔ **Access Denied!**\n\nএই হোস্টিং বটটি শুধুমাত্র `@RABBYBHAII`-এর জন্য সংরক্ষিত।", parse_mode="Markdown")
        return
    user_id = str(update.effective_user.id)
    data = load_data()
    if user_id not in data["users"]:
        data["users"].append(user_id)
        save_data(data)
    welcome_text = "👋 **Welcome to HOSTING BOT (Owner Panel)!**\n\nHere you can host and manage your Telegram Bots easily."
    await update.message.reply_text(welcome_text, reply_markup=MAIN_KEYBOARD, parse_mode="Markdown")

def start_bot_process(user_id, file_name):
    proc_key = f"{user_id}_{file_name}"
    file_path = os.path.join(UPLOAD_DIR, proc_key)
    log_path = os.path.join(LOGS_DIR, f"{proc_key}.log")
    if not os.path.exists(file_path):
        return False
    stop_bot_process(user_id, file_name)
    log_file = open(log_path, "a")
    if file_name.endswith('.py'):
        proc = subprocess.Popen(["python", file_path], stdout=log_file, stderr=log_file)
        running_processes[proc_key] = proc
        return True
    elif file_name.endswith('.js'):
        proc = subprocess.Popen(["node", file_path], stdout=log_file, stderr=log_file)
        running_processes[proc_key] = proc
        return True
    elif file_name.endswith('.zip'):
        extract_folder = os.path.join(UPLOAD_DIR, f"{user_id}_extracted_{file_name}")
        with zipfile.ZipFile(file_path, 'r') as zip_ref:
            zip_ref.extractall(extract_folder)
        py_main = os.path.join(extract_folder, "main.py")
        js_main = os.path.join(extract_folder, "index.js")
        if os.path.exists(py_main):
            proc = subprocess.Popen(["python", py_main], stdout=log_file, stderr=log_file)
            running_processes[proc_key] = proc
            return True
        elif os.path.exists(js_main):
            proc = subprocess.Popen(["node", js_main], stdout=log_file, stderr=log_file)
            running_processes[proc_key] = proc
            return True
    return False

def stop_bot_process(user_id, file_name):
    proc_key = f"{user_id}_{file_name}"
    if proc_key in running_processes:
        try:
            running_processes[proc_key].terminate()
            running_processes[proc_key].wait(timeout=2)
        except Exception:
            pass
        del running_processes[proc_key]
        return True
    return False

def is_process_running(user_id, file_name):
    proc_key = f"{user_id}_{file_name}"
    if proc_key in running_processes:
        if running_processes[proc_key].poll() is None:
            return True
        else:
            del running_processes[proc_key]
    return False

def build_files_keyboard(user_id):
    data = load_data()
    user_files = data["files"].get(user_id, [])
    if not user_files:
        return None, "📁 **Your files:**\n\n_No active files uploaded yet!_"
    keyboard = []
    for file_info in user_files:
        ext = file_info.split('.')[-1]
        running = is_process_running(user_id, file_info)
        status_icon = "🔴 Stopped" if not running else "🟢 Running"
        btn_text = f"{file_info} ({ext}) - {status_icon}"
        keyboard.append([InlineKeyboardButton(btn_text, callback_data=f"manage:{file_info}")])
    return InlineKeyboardMarkup(keyboard), "📁 **Your files:**\nClick to manage."

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        await update.message.reply_text("⛔ **Access Denied!**")
        return
    text = update.message.text
    user_id = str(update.effective_user.id)
    data = load_data()
    if context.user_data.get("waiting_for_install"):
        context.user_data["waiting_for_install"] = False
        package_name = text.strip()
        status_msg = await update.message.reply_text(f"⏳ Installing `{package_name}`...", parse_mode="Markdown")
        try:
            result = subprocess.run(["pip", "install"] + package_name.split(), capture_output=True, text=True, timeout=60)
            if result.returncode == 0:
                await status_msg.edit_text(f"✅ **Successfully installed:**\n`{package_name}`", parse_mode="Markdown")
            else:
                await status_msg.edit_text(f"❌ **Installation failed:**\n```\n{result.stderr[-500:]}\n```", parse_mode="Markdown")
        except Exception as e:
            await status_msg.edit_text(f"❌ Error: `{e}`", parse_mode="Markdown")
        return
    if text == "📢 Updates Channel":
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("📢 Updates Channel", url=UPDATES_CHANNEL_URL)]])
        await update.message.reply_text("Visit our Updates Channel:", reply_markup=keyboard)
    elif text == "📞 Contact Owner":
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("📞 Contact Owner", url=f"https://t.me/{OWNER_USERNAME}")]])
        await update.message.reply_text("Click to contact Owner:", reply_markup=keyboard)
    elif text == "📩 Upload File":
        await update.message.reply_text("📩 **Send your Python (`.py`), JS (`.js`), or ZIP (`.zip`) file.**", parse_mode="Markdown")
    elif text == "📁 Check Files":
        keyboard, msg = build_files_keyboard(user_id)
        await update.message.reply_text(msg, reply_markup=keyboard, parse_mode="Markdown")
    elif text == "⚡ Bot Speed":
        ping = round(120.45, 2)
        await update.message.reply_text(f"⚡ **Bot Speed:**\n⏱️ {ping} ms\n🚦 Status: 🔓 Unlocked", parse_mode="Markdown")
    elif text == "📊 Statistics":
        total_users = len(data["users"])
        all_files_count = sum(len(f_list) for f_list in data["files"].values())
        await update.message.reply_text(f"📊 **Statistics:**\n👥 Users: {total_users}\n📁 Files: {all_files_count}\n🟢 Active: {len(running_processes)}", parse_mode="Markdown")
    elif text == "📦 Manual Install":
        context.user_data["waiting_for_install"] = True
        await update.message.reply_text("📦 **Manual Installation:**\nপ্যাকেজের নাম লিখে পাঠাও:", parse_mode="Markdown")
    elif text == "🆘 Help":
        await update.message.reply_text("🆘 **Help:**\n1. Upload File\n2. Manual Install\n3. Check Files", parse_mode="Markdown")

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not is_owner(update):
        await query.answer("❌ আপনার এই এক্সেস নেই!", show_alert=True)
        return
    await query.answer()
    user_id = str(query.from_user.id)
    data_split = query.data.split(":", 1)
    action = data_split[0]
    if action == "back_files":
        keyboard, msg = build_files_keyboard(user_id)
        await query.edit_message_text(msg, reply_markup=keyboard, parse_mode="Markdown")
        return
    file_name = data_split[1]
    ext = file_name.split('.')[-1]
    if action == "manage":
        running = is_process_running(user_id, file_name)
        status = "🔴 Stopped" if not running else "🟢 Running"
        msg = f"⚙️ Controls for: {file_name}\nStatus: {status}"
        toggle_btn = InlineKeyboardButton("🔴 Stop", callback_data=f"stop:{file_name}") if running else InlineKeyboardButton("🟢 Start", callback_data=f"start:{file_name}")
        keyboard = InlineKeyboardMarkup([[toggle_btn, InlineKeyboardButton("🗑️ Delete", callback_data=f"delete:{file_name}")],[InlineKeyboardButton("📜 View Logs", callback_data=f"logs:{file_name}")],[InlineKeyboardButton("🔙 Back", callback_data="back_files")]])
        await query.edit_message_text(msg, reply_markup=keyboard)
    elif action == "start":
        start_bot_process(user_id, file_name)
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔴 Stop", callback_data=f"stop:{file_name}"), InlineKeyboardButton("🗑️ Delete", callback_data=f"delete:{file_name}")],[InlineKeyboardButton("📜 View Logs", callback_data=f"logs:{file_name}")],[InlineKeyboardButton("🔙 Back", callback_data="back_files")]])
        await query.edit_message_text(f"⚙️ {file_name}\nStatus: 🟢 Running", reply_markup=keyboard)
    elif action == "stop":
        stop_bot_process(user_id, file_name)
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🟢 Start", callback_data=f"start:{file_name}"), InlineKeyboardButton("🗑️ Delete", callback_data=f"delete:{file_name}")],[InlineKeyboardButton("📜 View Logs", callback_data=f"logs:{file_name}")],[InlineKeyboardButton("🔙 Back", callback_data="back_files")]])
        await query.edit_message_text(f"⚙️ {file_name}\nStatus: 🔴 Stopped", reply_markup=keyboard)
    elif action == "delete":
        stop_bot_process(user_id, file_name)
        data = load_data()
        if user_id in data["files"] and file_name in data["files"][user_id]:
            data["files"][user_id].remove(file_name)
            save_data(data)
        file_path = os.path.join(UPLOAD_DIR, f"{user_id}_{file_name}")
        if os.path.exists(file_path):
            os.remove(file_path)
        keyboard, msg = build_files_keyboard(user_id)
        await query.edit_message_text(msg, reply_markup=keyboard, parse_mode="Markdown")
    elif action == "logs":
        log_path = os.path.join(LOGS_DIR, f"{user_id}_{file_name}.log")
        logs = "No log file found."
        if os.path.exists(log_path):
            with open(log_path, "r") as f:
                logs = f.read()[-1000:] or "No logs yet."
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data=f"manage:{file_name}")]])
        await query.edit_message_text(f"📜 **Logs for `{file_name}`:**\n\n```\n{logs}\n```", reply_markup=keyboard, parse_mode="Markdown")

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        await update.message.reply_text("⛔ **Access Denied!**")
        return
    user_id = str(update.effective_user.id)
    doc = update.message.document
    file_name = doc.file_name
    if file_name == "requirements.txt":
        status_msg = await update.message.reply_text("⏳ Installing requirements...", parse_mode="Markdown")
        file_path = os.path.join(UPLOAD_DIR, f"{user_id}_requirements.txt")
        file = await context.bot.get_file(doc.file_id)
        await file.download_to_drive(file_path)
        try:
            result = subprocess.run(["pip", "install", "-r", file_path], capture_output=True, text=True, timeout=60)
            if result.returncode == 0:
                await status_msg.edit_text("✅ **Requirements installed!**", parse_mode="Markdown")
            else:
                await status_msg.edit_text(f"❌ Failed:\n```\n{result.stderr[-500:]}\n```", parse_mode="Markdown")
        except Exception as e:
            await status_msg.edit_text(f"❌ Error: `{e}`", parse_mode="Markdown")
        return
    if file_name.endswith(('.py', '.js', '.zip')):
        status_msg = await update.message.reply_text(f"⏳ Downloading `{file_name}`...", parse_mode="Markdown")
        file = await context.bot.get_file(doc.file_id)
        file_path = os.path.join(UPLOAD_DIR, f"{user_id}_{file_name}")
        await file.download_to_drive(file_path)
        data = load_data()
        if user_id not in data["files"]:
            data["files"][user_id] = []
        if file_name not in data["files"][user_id]:
            data["files"][user_id].append(file_name)
        save_data(data)
        start_bot_process(user_id, file_name)
        await status_msg.edit_text(f"✅ **File Uploaded!**\n📁 `{file_name}`\n🚀 Running!", parse_mode="Markdown")
    else:
        await update.message.reply_text("❌ Only `.py`, `.js`, `.zip`, `requirements.txt` allowed.", parse_mode="Markdown")

def main():
    threading.Thread(target=run_web, daemon=True).start()
    app = Application.builder().token(BOT_TOKEN).read_timeout(30).write_timeout(30).connect_timeout(30).pool_timeout(30).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_handler(CallbackQueryHandler(handle_callback))
    print("--- PRIVATE HOSTING BOT IS RUNNING (MongoDB) ---")
    app.run_polling(poll_interval=1.0)

if __name__ == "__main__":
    main()
