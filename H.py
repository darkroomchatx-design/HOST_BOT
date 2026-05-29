# ============================================================
# H.py - TELEGRAM BOT FOR RAILWAY (COMPLETE FIXED VERSION)
# Owner: @TylerDurden21
# Version: OMEGA-RAILWAY-V1
# ============================================================

import telebot
import subprocess
import os
import zipfile
import tempfile
import shutil
from telebot import types
import time
from datetime import datetime, timedelta
import psutil
import sqlite3
import json
import logging
import threading
import re
import sys
import atexit
import requests
import signal

# ====================== RAILWAY FIXED CONFIGURATION ======================
# Railway uses ephemeral storage, so we use /tmp or app directory

# Get base directory (where the code is running)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Railway compatible storage paths (uses writable directories)
DATA_DIR = os.environ.get('RAILWAY_VOLUME_MOUNT_PATH', os.path.join(BASE_DIR, 'data'))
UPLOAD_BOTS_DIR = os.path.join(DATA_DIR, 'upload_bots')
IROTECH_DIR = os.path.join(DATA_DIR, 'inf')
DATABASE_PATH = os.path.join(IROTECH_DIR, 'bot_data.db')

# Create directories with proper permissions
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(UPLOAD_BOTS_DIR, exist_ok=True)
os.makedirs(IROTECH_DIR, exist_ok=True)

# ====================== ENVIRONMENT VARIABLES (RAILWAY SET) ======================
TOKEN = os.environ.get('8624380148:AAEkAX8ij3HRFivpUlNTCSgqV9dcGIBeFs0')
if not TOKEN:
    raise ValueError("❌ TELEGRAM_BOT_TOKEN environment variable is required!")

OWNER_ID = os.environ.get('8420590053')
if not OWNER_ID:
    raise ValueError("❌ OWNER_ID environment variable is required!")
OWNER_ID = int(OWNER_ID)

ADMIN_ID = os.environ.get('8420590053')
if ADMIN_ID:
    ADMIN_ID = int(ADMIN_ID)
else:
    ADMIN_ID = OWNER_ID

YOUR_USERNAME = os.environ.get('YOUR_USERNAME','@SegsyToxic')
UPDATE_CHANNEL = os.environ.get('UPDATE_CHANNEL', 'https://t.me/+p7-JZZTJlgdmOGE1')

# Optional API configuration
A4F_API_URL = os.environ.get('A4F_API_URL', "https://samuraiapi.in/v1/chat/completions")
A4F_API_KEY = os.environ.get('A4F_API_KEY', "sk-NK6SS9tpWghyFJwkZLoCis1sMaF6RwQ5WF09mUoKKR0VKCm7")
A4F_MODEL = os.environ.get('A4F_MODEL', "provider10-claude-sonnet-4-20250514(clinesp)")

BOT_START_TIME = datetime.now()

def get_uptime():
    uptime = datetime.now() - BOT_START_TIME
    days = uptime.days
    hours, remainder = divmod(uptime.seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{days}d {hours}h {minutes}m {seconds}s"

FREE_USER_LIMIT = 2
SUBSCRIBED_USER_LIMIT = 15
ADMIN_LIMIT = 999
OWNER_LIMIT = float('inf')

bot = telebot.TeleBot(TOKEN, parse_mode=None)

bot_scripts = {}
user_subscriptions = {}
user_files = {}
active_users = set()
admin_ids = {ADMIN_ID, OWNER_ID}
bot_locked = False

# Logging setup for Railway
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# File approval status constants
FILE_STATUS_PENDING = "pending"
FILE_STATUS_APPROVED = "approved"
FILE_STATUS_REJECTED = "rejected"

COMMAND_BUTTONS_LAYOUT_USER_SPEC = [
    ["📢 Updates Channel", "⏱ Uptime"],
    ["📤 Upload File", "📂 Check Files"],
    ["⚡ Bot Speed", "📊 Statistics"],
    ["📞 Contact Owner", "🤖 MPX Ai"]
]

ADMIN_COMMAND_BUTTONS_LAYOUT_USER_SPEC = [
    ["📢 Updates Channel", "/ping"],
    ["📤 Upload File", "📂 Check Files"],
    ["⚡ Bot Speed", "📊 Statistics"],
    ["💳 Subscriptions", "📢 Broadcast"],
    ["🔒 Lock Bot", "🟢 Running All Code"],
    ["👑 Admin Panel", "📞 Contact Owner"],
    ["🤖 MPX Ai", "⏱ Uptime"],
]

# ====================== DATABASE FUNCTIONS ======================

def init_db():
    logger.info(f"Initializing database at: {DATABASE_PATH}")
    try:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS subscriptions
                     (user_id INTEGER PRIMARY KEY, expiry TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS user_files
                     (user_id INTEGER, file_name TEXT, file_type TEXT,
                      PRIMARY KEY (user_id, file_name))''')
        c.execute('''CREATE TABLE IF NOT EXISTS active_users
                     (user_id INTEGER PRIMARY KEY)''')
        c.execute('''CREATE TABLE IF NOT EXISTS admins
                     (user_id INTEGER PRIMARY KEY)''')
        c.execute('''CREATE TABLE IF NOT EXISTS file_approvals
                     (user_id INTEGER, file_name TEXT, status TEXT, 
                      reviewed_by INTEGER, review_time TEXT, file_type TEXT,
                      uploaded_time TEXT, message_id INTEGER,
                      PRIMARY KEY (user_id, file_name))''')
        c.execute('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (OWNER_ID,))
        if ADMIN_ID != OWNER_ID:
            c.execute('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (ADMIN_ID,))
        conn.commit()
        conn.close()
        logger.info("Database initialized successfully.")
    except Exception as e:
        logger.error(f"Database initialization error: {e}", exc_info=True)

def load_data():
    logger.info("Loading data from database...")
    try:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        c.execute('SELECT user_id, expiry FROM subscriptions')
        for user_id, expiry in c.fetchall():
            try:
                user_subscriptions[user_id] = {'expiry': datetime.fromisoformat(expiry)}
            except ValueError:
                logger.warning(f"Invalid expiry date format for user {user_id}: {expiry}")
        c.execute('SELECT user_id, file_name, file_type FROM user_files')
        for user_id, file_name, file_type in c.fetchall():
            if user_id not in user_files:
                user_files[user_id] = []
            user_files[user_id].append((file_name, file_type))
        c.execute('SELECT user_id FROM active_users')
        active_users.update(user_id for (user_id,) in c.fetchall())
        c.execute('SELECT user_id FROM admins')
        admin_ids.update(user_id for (user_id,) in c.fetchall())
        conn.close()
        logger.info(f"Data loaded: {len(active_users)} users, {len(user_subscriptions)} subscriptions")
    except Exception as e:
        logger.error(f"Error loading data: {e}", exc_info=True)

init_db()
load_data()

DB_LOCK = threading.Lock()

def save_file_approval(user_id, file_name, file_type, status=FILE_STATUS_PENDING, reviewed_by=None, message_id=None):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            uploaded_time = datetime.now().isoformat()
            review_time = datetime.now().isoformat() if reviewed_by else None
            c.execute('''INSERT OR REPLACE INTO file_approvals 
                        (user_id, file_name, file_type, status, reviewed_by, review_time, uploaded_time, message_id) 
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                     (user_id, file_name, file_type, status, reviewed_by, review_time, uploaded_time, message_id))
            conn.commit()
            logger.info(f"File approval saved: {user_id}/{file_name} -> {status}")
        except Exception as e:
            logger.error(f"Error saving file approval: {e}", exc_info=True)
        finally:
            conn.close()

def get_file_status(user_id, file_name):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('''SELECT status, reviewed_by, review_time, file_type 
                        FROM file_approvals WHERE user_id=? AND file_name=?''',
                     (user_id, file_name))
            result = c.fetchone()
            if result:
                return {'status': result[0], 'reviewed_by': result[1], 'review_time': result[2], 'file_type': result[3]}
            return {'status': FILE_STATUS_PENDING, 'file_type': 'unknown'}
        except Exception as e:
            logger.error(f"Error getting file status: {e}")
            return {'status': FILE_STATUS_PENDING, 'file_type': 'unknown'}
        finally:
            conn.close()

def update_file_status(user_id, file_name, status, admin_id):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            review_time = datetime.now().isoformat()
            c.execute('''UPDATE file_approvals 
                        SET status=?, reviewed_by=?, review_time=?
                        WHERE user_id=? AND file_name=?''',
                     (status, admin_id, review_time, user_id, file_name))
            conn.commit()
            logger.info(f"File status updated: {user_id}/{file_name} -> {status} by {admin_id}")
            return True
        except Exception as e:
            logger.error(f"Error updating file status: {e}")
            return False
        finally:
            conn.close()

def get_all_pending_files():
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('''SELECT user_id, file_name, file_type, uploaded_time 
                        FROM file_approvals WHERE status=? 
                        ORDER BY uploaded_time DESC''', (FILE_STATUS_PENDING,))
            return c.fetchall()
        except Exception as e:
            logger.error(f"Error getting pending files: {e}")
            return []
        finally:
            conn.close()

def get_pending_files_count():
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('SELECT COUNT(*) FROM file_approvals WHERE status=?', (FILE_STATUS_PENDING,))
            return c.fetchone()[0]
        except Exception as e:
            logger.error(f"Error getting pending files count: {e}")
            return 0
        finally:
            conn.close()

def send_file_for_approval(message, user_id, file_name, file_type):
    user = message.from_user
    file_info = (f"📄 **NEW FILE FOR APPROVAL**\n\n"
                 f"👤 **User:** {user.first_name}\n"
                 f"📛 **Username:** @{user.username or 'N/A'}\n"
                 f"🆔 **User ID:** `{user_id}`\n"
                 f"📁 **File:** `{file_name}`\n"
                 f"📊 **Type:** {file_type}\n"
                 f"🕐 **Time:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
                 f"**Choose action:**")
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(types.InlineKeyboardButton("✅ Approve", callback_data=f'approve_{user_id}_{file_name}'),
               types.InlineKeyboardButton("❌ Reject", callback_data=f'reject_{user_id}_{file_name}'))
    markup.add(types.InlineKeyboardButton("📋 View All Pending", callback_data='view_pending'))
    for admin_id in admin_ids:
        try:
            bot.forward_message(admin_id, message.chat.id, message.message_id)
            sent_msg = bot.send_message(admin_id, file_info, reply_markup=markup, parse_mode='Markdown')
            save_file_approval(user_id, file_name, file_type, FILE_STATUS_PENDING, None, sent_msg.message_id)
        except Exception as e:
            logger.error(f"Failed to send file for approval to admin {admin_id}: {e}")

def get_user_folder(user_id):
    user_folder = os.path.join(UPLOAD_BOTS_DIR, str(user_id))
    os.makedirs(user_folder, exist_ok=True)
    return user_folder

def get_user_file_limit(user_id):
    if user_id == OWNER_ID:
        return OWNER_LIMIT
    if user_id in admin_ids:
        return ADMIN_LIMIT
    if user_id in user_subscriptions and user_subscriptions[user_id]['expiry'] > datetime.now():
        return SUBSCRIBED_USER_LIMIT
    return FREE_USER_LIMIT

def get_user_file_count(user_id):
    return len(user_files.get(user_id, []))

def is_bot_running(script_owner_id, file_name):
    script_key = f"{script_owner_id}_{file_name}"
    script_info = bot_scripts.get(script_key)
    if script_info and script_info.get('process'):
        try:
            proc = psutil.Process(script_info['process'].pid)
            is_running = proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
            if not is_running:
                if 'log_file' in script_info and script_info['log_file'] and not script_info['log_file'].closed:
                    try:
                        script_info['log_file'].close()
                    except:
                        pass
                if script_key in bot_scripts:
                    del bot_scripts[script_key]
            return is_running
        except psutil.NoSuchProcess:
            if 'log_file' in script_info and script_info['log_file'] and not script_info['log_file'].closed:
                try:
                    script_info['log_file'].close()
                except:
                    pass
            if script_key in bot_scripts:
                del bot_scripts[script_key]
            return False
        except Exception as e:
            logger.error(f"Error checking process status for {script_key}: {e}")
            return False
    return False

def kill_process_tree(process_info):
    pid = None
    script_key = process_info.get('script_key', 'N/A')
    try:
        if 'log_file' in process_info and process_info['log_file'] and not process_info['log_file'].closed:
            try:
                process_info['log_file'].close()
            except:
                pass
        process = process_info.get('process')
        if process and hasattr(process, 'pid') and process.pid:
            pid = process.pid
            try:
                parent = psutil.Process(pid)
                children = parent.children(recursive=True)
                for child in children:
                    try:
                        child.terminate()
                    except:
                        try:
                            child.kill()
                        except:
                            pass
                try:
                    parent.terminate()
                except:
                    try:
                        parent.kill()
                    except:
                        pass
            except:
                pass
    except Exception as e:
        logger.error(f"Error killing process tree: {e}")

def save_user_file(user_id, file_name, file_type='py'):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('INSERT OR REPLACE INTO user_files (user_id, file_name, file_type) VALUES (?, ?, ?)',
                      (user_id, file_name, file_type))
            conn.commit()
            if user_id not in user_files:
                user_files[user_id] = []
            user_files[user_id] = [(fn, ft) for fn, ft in user_files[user_id] if fn != file_name]
            user_files[user_id].append((file_name, file_type))
        except Exception as e:
            logger.error(f"Error saving file: {e}")
        finally:
            conn.close()

def remove_user_file_db(user_id, file_name):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM user_files WHERE user_id = ? AND file_name = ?', (user_id, file_name))
            conn.commit()
            if user_id in user_files:
                user_files[user_id] = [f for f in user_files[user_id] if f[0] != file_name]
                if not user_files[user_id]:
                    del user_files[user_id]
        except Exception as e:
            logger.error(f"Error removing file: {e}")
        finally:
            conn.close()

def add_active_user(user_id):
    active_users.add(user_id)
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('INSERT OR IGNORE INTO active_users (user_id) VALUES (?)', (user_id,))
            conn.commit()
        except Exception as e:
            logger.error(f"Error adding active user: {e}")
        finally:
            conn.close()

def save_subscription(user_id, expiry):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            expiry_str = expiry.isoformat()
            c.execute('INSERT OR REPLACE INTO subscriptions (user_id, expiry) VALUES (?, ?)', (user_id, expiry_str))
            conn.commit()
            user_subscriptions[user_id] = {'expiry': expiry}
        except Exception as e:
            logger.error(f"Error saving subscription: {e}")
        finally:
            conn.close()

def remove_subscription_db(user_id):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM subscriptions WHERE user_id = ?', (user_id,))
            conn.commit()
            if user_id in user_subscriptions:
                del user_subscriptions[user_id]
        except Exception as e:
            logger.error(f"Error removing subscription: {e}")
        finally:
            conn.close()

def add_admin_db(admin_id):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (admin_id,))
            conn.commit()
            admin_ids.add(admin_id)
        except Exception as e:
            logger.error(f"Error adding admin: {e}")
        finally:
            conn.close()

def remove_admin_db(admin_id):
    if admin_id == OWNER_ID:
        return False
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM admins WHERE user_id = ?', (admin_id,))
            conn.commit()
            admin_ids.discard(admin_id)
            return True
        except Exception as e:
            logger.error(f"Error removing admin: {e}")
            return False
        finally:
            conn.close()

# ====================== UI FUNCTIONS ======================

def create_main_menu_inline(user_id):
    markup = types.InlineKeyboardMarkup(row_width=2)
    buttons = [
        types.InlineKeyboardButton('📢 Updates Channel', url=UPDATE_CHANNEL),
        types.InlineKeyboardButton('📤 Upload File', callback_data='upload'),
        types.InlineKeyboardButton('📂 Check Files', callback_data='check_files'),
        types.InlineKeyboardButton('⚡ Bot Speed', callback_data='speed'),
        types.InlineKeyboardButton('📊 Statistics', callback_data='stats'),
        types.InlineKeyboardButton('📞 Contact Owner', url=f'https://t.me/{YOUR_USERNAME.replace("@", "")}'),
        types.InlineKeyboardButton('🤖 MPX AI', callback_data='mpx_ai')
    ]
    if user_id in admin_ids:
        pending_count = get_pending_files_count()
        pending_text = f"📋 Pending Files ({pending_count})" if pending_count > 0 else "📋 Pending Files"
        admin_buttons = [
            types.InlineKeyboardButton(pending_text, callback_data='view_pending'),
            types.InlineKeyboardButton('💳 Subscriptions', callback_data='subscription'),
            types.InlineKeyboardButton('📢 Broadcast', callback_data='broadcast'),
            types.InlineKeyboardButton('🔒 Lock Bot' if not bot_locked else '🔓 Unlock Bot', callback_data='lock_bot' if not bot_locked else 'unlock_bot'),
            types.InlineKeyboardButton('👑 Admin Panel', callback_data='admin_panel'),
            types.InlineKeyboardButton('🟢 Run All User Scripts', callback_data='run_all_scripts')
        ]
        markup.add(buttons[0])
        markup.add(buttons[1], buttons[2])
        markup.add(buttons[3], admin_buttons[0])
        markup.add(buttons[4], admin_buttons[1])
        markup.add(admin_buttons[2], admin_buttons[4])
        markup.add(admin_buttons[3])
        markup.add(buttons[5], buttons[6])
    else:
        markup.add(buttons[0])
        markup.add(buttons[1], buttons[2])
        markup.add(buttons[3])
        markup.add(buttons[4])
        markup.add(buttons[5], buttons[6])
    markup.add(types.InlineKeyboardButton('⏱ Uptime', callback_data='uptime'))
    return markup

def create_reply_keyboard_main_menu(user_id):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    layout_to_use = ADMIN_COMMAND_BUTTONS_LAYOUT_USER_SPEC if user_id in admin_ids else COMMAND_BUTTONS_LAYOUT_USER_SPEC
    for row_buttons_text in layout_to_use:
        markup.add(*[types.KeyboardButton(text) for text in row_buttons_text])
    return markup

def create_control_buttons(script_owner_id, file_name, is_running=True):
    markup = types.InlineKeyboardMarkup(row_width=2)
    file_status = get_file_status(script_owner_id, file_name)
    status_text = "✅ Approved" if file_status['status'] == FILE_STATUS_APPROVED else "⏳ Pending" if file_status['status'] == FILE_STATUS_PENDING else "❌ Rejected"
    if is_running:
        markup.row(types.InlineKeyboardButton("🔴 Stop", callback_data=f'stop_{script_owner_id}_{file_name}'),
                   types.InlineKeyboardButton("🔄 Restart", callback_data=f'restart_{script_owner_id}_{file_name}'))
        markup.row(types.InlineKeyboardButton("🗑️ Delete", callback_data=f'delete_{script_owner_id}_{file_name}'),
                   types.InlineKeyboardButton("📜 Logs", callback_data=f'logs_{script_owner_id}_{file_name}'))
    else:
        markup.row(types.InlineKeyboardButton("🟢 Start", callback_data=f'start_{script_owner_id}_{file_name}'),
                   types.InlineKeyboardButton("🗑️ Delete", callback_data=f'delete_{script_owner_id}_{file_name}'))
        markup.row(types.InlineKeyboardButton("📜 View Logs", callback_data=f'logs_{script_owner_id}_{file_name}'))
    markup.add(types.InlineKeyboardButton(f"Status: {status_text}", callback_data=f'status_{script_owner_id}_{file_name}'))
    markup.add(types.InlineKeyboardButton("🔙 Back to Files", callback_data='check_files'))
    return markup

def create_admin_panel():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(types.InlineKeyboardButton('➕ Add Admin', callback_data='add_admin'),
               types.InlineKeyboardButton('➖ Remove Admin', callback_data='remove_admin'))
    markup.row(types.InlineKeyboardButton('📋 List Admins', callback_data='list_admins'),
               types.InlineKeyboardButton('📋 Pending Files', callback_data='view_pending'))
    markup.row(types.InlineKeyboardButton('🔙 Back to Main', callback_data='back_to_main'))
    return markup

def create_subscription_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(types.InlineKeyboardButton('➕ Add Subscription', callback_data='add_subscription'),
               types.InlineKeyboardButton('➖ Remove Subscription', callback_data='remove_subscription'))
    markup.row(types.InlineKeyboardButton('🔍 Check Subscription', callback_data='check_subscription'))
    markup.row(types.InlineKeyboardButton('🔙 Back to Main', callback_data='back_to_main'))
    return markup

# ====================== FILE HANDLERS ======================

def handle_zip_file(downloaded_file_content, file_name_zip, message):
    user_id = message.from_user.id
    user_folder = get_user_folder(user_id)
    temp_dir = None
    try:
        temp_dir = tempfile.mkdtemp(prefix=f"user_{user_id}_zip_")
        zip_path = os.path.join(temp_dir, file_name_zip)
        with open(zip_path, 'wb') as new_file:
            new_file.write(downloaded_file_content)
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            for member in zip_ref.infolist():
                member_path = os.path.abspath(os.path.join(temp_dir, member.filename))
                if not member_path.startswith(os.path.abspath(temp_dir)):
                    raise zipfile.BadZipFile(f"Zip has unsafe path: {member.filename}")
            zip_ref.extractall(temp_dir)
        extracted_items = os.listdir(temp_dir)
        py_files = [f for f in extracted_items if f.endswith('.py')]
        js_files = [f for f in extracted_items if f.endswith('.js')]
        req_file = 'requirements.txt' if 'requirements.txt' in extracted_items else None
        pkg_json = 'package.json' if 'package.json' in extracted_items else None
        if req_file:
            req_path = os.path.join(temp_dir, req_file)
            bot.reply_to(message, f"Installing Python deps from `{req_file}`...")
            try:
                subprocess.run([sys.executable, '-m', 'pip', 'install', '-r', req_path], capture_output=True, text=True, check=True, encoding='utf-8', errors='ignore')
                bot.reply_to(message, f"Python deps from `{req_file}` installed.")
            except Exception as e:
                bot.reply_to(message, f"Failed to install Python deps: {e}")
        if pkg_json:
            bot.reply_to(message, f"Installing Node deps from `{pkg_json}`...")
            try:
                subprocess.run(['npm', 'install'], capture_output=True, text=True, check=True, cwd=temp_dir, encoding='utf-8', errors='ignore')
                bot.reply_to(message, f"Node deps from `{pkg_json}` installed.")
            except Exception as e:
                bot.reply_to(message, f"Failed to install Node deps: {e}")
        main_script_name = None
        file_type = None
        preferred_py = ['main.py', 'bot.py', 'app.py']
        preferred_js = ['index.js', 'main.js', 'bot.js', 'app.js']
        for p in preferred_py:
            if p in py_files:
                main_script_name = p
                file_type = 'py'
                break
        if not main_script_name:
            for p in preferred_js:
                if p in js_files:
                    main_script_name = p
                    file_type = 'js'
                    break
        if not main_script_name:
            if py_files:
                main_script_name = py_files[0]
                file_type = 'py'
            elif js_files:
                main_script_name = js_files[0]
                file_type = 'js'
        if not main_script_name:
            bot.reply_to(message, "No `.py` or `.js` script found in archive!")
            return
        for item_name in os.listdir(temp_dir):
            src_path = os.path.join(temp_dir, item_name)
            dest_path = os.path.join(user_folder, item_name)
            if os.path.isdir(dest_path):
                shutil.rmtree(dest_path)
            elif os.path.exists(dest_path):
                os.remove(dest_path)
            shutil.move(src_path, dest_path)
        save_user_file(user_id, main_script_name, file_type)
        save_file_approval(user_id, main_script_name, file_type, FILE_STATUS_PENDING)
        send_file_for_approval(message, user_id, main_script_name, file_type)
        bot.reply_to(message, f"✅ Files extracted successfully!\n📁 Main script: `{main_script_name}`\n📋 Status: **PENDING APPROVAL**\n👮‍♂️ Admins have been notified.\nYou'll receive a notification when approved.", parse_mode='Markdown')
    except zipfile.BadZipFile as e:
        bot.reply_to(message, f"Error: Invalid/corrupted ZIP. {e}")
    except Exception as e:
        bot.reply_to(message, f"Error processing zip: {str(e)}")
    finally:
        if temp_dir and os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
            except:
                pass

def handle_js_file(file_path, script_owner_id, user_folder, file_name, message):
    try:
        save_user_file(script_owner_id, file_name, 'js')
        save_file_approval(script_owner_id, file_name, 'js', FILE_STATUS_PENDING)
        send_file_for_approval(message, script_owner_id, file_name, 'js')
        bot.reply_to(message, f"✅ JS file `{file_name}` uploaded successfully!\n📋 Status: **PENDING APPROVAL**\n👮‍♂️ Admins have been notified.\nYou'll receive a notification when approved.", parse_mode='Markdown')
    except Exception as e:
        bot.reply_to(message, f"Error processing JS file: {str(e)}")

def handle_py_file(file_path, script_owner_id, user_folder, file_name, message):
    try:
        save_user_file(script_owner_id, file_name, 'py')
        save_file_approval(script_owner_id, file_name, 'py', FILE_STATUS_PENDING)
        send_file_for_approval(message, script_owner_id, file_name, 'py')
        bot.reply_to(message, f"✅ Python file `{file_name}` uploaded successfully!\n📋 Status: **PENDING APPROVAL**\n👮‍♂️ Admins have been notified.\nYou'll receive a notification when approved.", parse_mode='Markdown')
    except Exception as e:
        bot.reply_to(message, f"Error processing Python file: {str(e)}")

def run_script(script_path, script_owner_id, user_folder, file_name, message_obj_for_reply, attempt=1):
    file_status = get_file_status(script_owner_id, file_name)
    if file_status['status'] != FILE_STATUS_APPROVED:
        bot.reply_to(message_obj_for_reply, f"❌ File `{file_name}` is not approved yet!\n📋 Status: **{file_status['status'].upper()}**\n⏳ Please wait for admin approval.", parse_mode='Markdown')
        return
    script_key = f"{script_owner_id}_{file_name}"
    try:
        if not os.path.exists(script_path):
            bot.reply_to(message_obj_for_reply, f"Error: Script '{file_name}' not found!")
            remove_user_file_db(script_owner_id, file_name)
            return
        log_file_path = os.path.join(user_folder, f"{os.path.splitext(file_name)[0]}.log")
        log_file = open(log_file_path, 'w', encoding='utf-8', errors='ignore')
        process = subprocess.Popen([sys.executable, script_path], cwd=user_folder, stdout=log_file, stderr=log_file, stdin=subprocess.PIPE, encoding='utf-8', errors='ignore')
        bot_scripts[script_key] = {'process': process, 'log_file': log_file, 'file_name': file_name, 'chat_id': message_obj_for_reply.chat.id, 'script_owner_id': script_owner_id, 'start_time': datetime.now(), 'user_folder': user_folder, 'type': 'py', 'script_key': script_key}
        bot.reply_to(message_obj_for_reply, f"Python script '{file_name}' started! (PID: {process.pid})")
    except Exception as e:
        bot.reply_to(message_obj_for_reply, f"Error starting script: {str(e)}")
        if script_key in bot_scripts:
            del bot_scripts[script_key]

def run_js_script(script_path, script_owner_id, user_folder, file_name, message_obj_for_reply, attempt=1):
    file_status = get_file_status(script_owner_id, file_name)
    if file_status['status'] != FILE_STATUS_APPROVED:
        bot.reply_to(message_obj_for_reply, f"❌ File `{file_name}` is not approved yet!\n📋 Status: **{file_status['status'].upper()}**\n⏳ Please wait for admin approval.", parse_mode='Markdown')
        return
    script_key = f"{script_owner_id}_{file_name}"
    try:
        if not os.path.exists(script_path):
            bot.reply_to(message_obj_for_reply, f"Error: Script '{file_name}' not found!")
            remove_user_file_db(script_owner_id, file_name)
            return
        log_file_path = os.path.join(user_folder, f"{os.path.splitext(file_name)[0]}.log")
        log_file = open(log_file_path, 'w', encoding='utf-8', errors='ignore')
        process = subprocess.Popen(['node', script_path], cwd=user_folder, stdout=log_file, stderr=log_file, stdin=subprocess.PIPE, encoding='utf-8', errors='ignore')
        bot_scripts[script_key] = {'process': process, 'log_file': log_file, 'file_name': file_name, 'chat_id': message_obj_for_reply.chat.id, 'script_owner_id': script_owner_id, 'start_time': datetime.now(), 'user_folder': user_folder, 'type': 'js', 'script_key': script_key}
        bot.reply_to(message_obj_for_reply, f"JS script '{file_name}' started! (PID: {process.pid})")
    except Exception as e:
        bot.reply_to(message_obj_for_reply, f"Error starting script: {str(e)}")
        if script_key in bot_scripts:
            del bot_scripts[script_key]

# ====================== LOGIC FUNCTIONS ======================

def _logic_send_welcome(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    user_name = message.from_user.first_name
    user_username = message.from_user.username
    if bot_locked and user_id not in admin_ids:
        bot.send_message(chat_id, "Bot locked by admin. Try later.")
        return
    photo_file_id = None
    try:
        user_profile_photos = bot.get_user_profile_photos(user_id, limit=1)
        if user_profile_photos.photos:
            photo_file_id = user_profile_photos.photos[0][-1].file_id
    except:
        pass
    if user_id not in active_users:
        add_active_user(user_id)
        try:
            bot.send_message(OWNER_ID, f"New user!\nName: {user_name}\nUser: @{user_username or 'N/A'}\nID: `{user_id}`", parse_mode='Markdown')
            if photo_file_id:
                bot.send_photo(OWNER_ID, photo_file_id, caption=f"Pic of new user {user_id}")
        except:
            pass
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
    if user_id == OWNER_ID:
        user_status = "Owner"
    elif user_id in admin_ids:
        user_status = "Admin"
    elif user_id in user_subscriptions:
        expiry_date = user_subscriptions[user_id].get('expiry')
        if expiry_date and expiry_date > datetime.now():
            user_status = "Premium"
            days_left = (expiry_date - datetime.now()).days
            expiry_info = f"\nSubscription expires in: {days_left} days"
        else:
            user_status = "Free User (Expired Sub)"
            remove_subscription_db(user_id)
    else:
        user_status = "Free User"
    welcome_msg_text = (f"Welcome, {user_name}!\n\nYour User ID: `{user_id}`\nUsername: `@{user_username or 'Not set'}`\nYour Status: {user_status}\nFiles Uploaded: {current_files} / {limit_str}\n\n✅ **IMPORTANT:** All files require admin approval.\n📋 Files will be reviewed before running.\n\nHost & run Python (`.py`) or JS (`.js`) scripts.\nUpload single scripts or `.zip` archives.\n\nUse buttons or type commands.")
    main_reply_markup = create_reply_keyboard_main_menu(user_id)
    try:
        if photo_file_id:
            bot.send_photo(chat_id, photo_file_id)
        bot.send_message(chat_id, welcome_msg_text, reply_markup=main_reply_markup, parse_mode='Markdown')
    except Exception as e:
        bot.send_message(chat_id, welcome_msg_text, reply_markup=main_reply_markup, parse_mode='Markdown')

def _logic_updates_channel(message):
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton('📢 Updates Channel', url=UPDATE_CHANNEL))
    bot.reply_to(message, "Visit our Updates Channel:", reply_markup=markup)

def _logic_upload_file(message):
    user_id = message.from_user.id
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "Bot locked by admin, cannot accept files.")
        return
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    if current_files >= file_limit:
        limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
        bot.reply_to(message, f"File limit ({current_files}/{limit_str}) reached. Delete files first.")
        return
    bot.reply_to(message, "Send your Python (`.py`), JS (`.js`), or ZIP (`.zip`) file.\n\n⚠️ **Note:** All files require admin approval before running.")

def _logic_check_files(message):
    user_id = message.from_user.id
    user_files_list = user_files.get(user_id, [])
    if not user_files_list:
        bot.reply_to(message, "Your files:\n\n(No files uploaded yet)")
        return
    response = "📁 **Your Files:**\n\n"
    markup = types.InlineKeyboardMarkup(row_width=1)
    for file_name, file_type in sorted(user_files_list):
        is_running = is_bot_running(user_id, file_name)
        file_status = get_file_status(user_id, file_name)
        status_icon = "🟢" if is_running else "⚪"
        approval_icon = "✅" if file_status['status'] == FILE_STATUS_APPROVED else "⏳" if file_status['status'] == FILE_STATUS_PENDING else "❌"
        btn_text = f"{approval_icon} {file_name} ({file_type}) - {status_icon}"
        markup.add(types.InlineKeyboardButton(btn_text, callback_data=f'file_{user_id}_{file_name}'))
        approval_text = "Approved" if file_status['status'] == FILE_STATUS_APPROVED else "Pending" if file_status['status'] == FILE_STATUS_PENDING else "Rejected"
        response += f"{approval_icon} `{file_name}` - {approval_text}\n"
    bot.reply_to(message, response, reply_markup=markup, parse_mode='Markdown')

def _logic_view_pending(message):
    user_id = message.from_user.id
    if user_id not in admin_ids:
        bot.reply_to(message, "Admin permissions required.")
        return
    pending_files = get_all_pending_files()
    if not pending_files:
        bot.reply_to(message, "✅ No pending files for approval.")
        return
    response = "📋 **Pending Files for Approval:**\n\n"
    markup = types.InlineKeyboardMarkup(row_width=1)
    for idx, (user_id_file, file_name, file_type, uploaded_time) in enumerate(pending_files[:20], 1):
        btn_text = f"{idx}. 👤 {user_id_file} | 📁 {file_name} | {file_type}"
        response += f"{idx}. `{file_name}` (User: {user_id_file}, Type: {file_type})\n"
        callback_data = f'review_{user_id_file}_{file_name}'
        markup.add(types.InlineKeyboardButton(btn_text, callback_data=callback_data))
    if len(pending_files) > 20:
        response += f"\n... and {len(pending_files) - 20} more files."
    markup.add(types.InlineKeyboardButton("🔄 Refresh", callback_data='view_pending'))
    markup.add(types.InlineKeyboardButton("🔙 Back to Main", callback_data='back_to_main'))
    bot.reply_to(message, response, reply_markup=markup, parse_mode='Markdown')

def _logic_bot_speed(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    start_time_ping = time.time()
    wait_msg = bot.reply_to(message, "Testing speed...")
    try:
        bot.send_chat_action(chat_id, 'typing')
        response_time = round((time.time() - start_time_ping) * 1000, 2)
        status = "Unlocked" if not bot_locked else "Locked"
        if user_id == OWNER_ID:
            user_level = "Owner"
        elif user_id in admin_ids:
            user_level = "Admin"
        elif user_id in user_subscriptions and user_subscriptions[user_id].get('expiry', datetime.min) > datetime.now():
            user_level = "Premium"
        else:
            user_level = "Free User"
        speed_msg = f"Bot Speed & Status:\n\nAPI Response Time: {response_time} ms\nBot Status: {status}\nYour Level: {user_level}"
        if user_id in admin_ids:
            pending_count = get_pending_files_count()
            speed_msg += f"\n📋 Pending Files: {pending_count}"
        bot.edit_message_text(speed_msg, chat_id, wait_msg.message_id)
    except Exception as e:
        bot.edit_message_text("Error during speed test.", chat_id, wait_msg.message_id)

def _logic_contact_owner(message):
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton('📞 Contact Owner', url=f'https://t.me/{YOUR_USERNAME.replace("@", "")}'))
    bot.reply_to(message, "Click to contact Owner:", reply_markup=markup)

def _logic_uptime(message):
    uptime_str = get_uptime()
    bot.reply_to(message, f"Bot Uptime: `{uptime_str}`", parse_mode='Markdown')

def _logic_subscriptions_panel(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "Admin permissions required.")
        return
    bot.reply_to(message, "Subscription Management\nUse inline buttons from /start or admin command menu.", reply_markup=create_subscription_menu())

def _logic_statistics(message):
    user_id = message.from_user.id
    total_users = len(active_users)
    total_files_records = sum(len(files) for files in user_files.values())
    running_bots_count = 0
    user_running_bots = 0
    for script_key_iter, script_info_iter in list(bot_scripts.items()):
        s_owner_id, _ = script_key_iter.split('_', 1)
        if is_bot_running(int(s_owner_id), script_info_iter['file_name']):
            running_bots_count += 1
            if int(s_owner_id) == user_id:
                user_running_bots += 1
    stats_msg_base = f"Bot Statistics:\n\nTotal Users: {total_users}\nTotal File Records: {total_files_records}\nTotal Active Bots: {running_bots_count}\n"
    if user_id in admin_ids:
        pending_count = get_pending_files_count()
        approved_count = sum(1 for uid in user_files for fn, _ in user_files[uid] if get_file_status(uid, fn)['status'] == FILE_STATUS_APPROVED)
        stats_msg_admin = f"Bot Status: {'Locked' if bot_locked else 'Unlocked'}\nYour Running Bots: {user_running_bots}\n📊 **Approval Stats:**\n   ✅ Approved Files: {approved_count}\n   ⏳ Pending Files: {pending_count}"
        stats_msg = stats_msg_base + stats_msg_admin
    else:
        stats_msg = stats_msg_base + f"Your Running Bots: {user_running_bots}"
    bot.reply_to(message, stats_msg)

def _logic_broadcast_init(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "Admin permissions required.")
        return
    msg = bot.reply_to(message, "Send message to broadcast to all active users.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_broadcast_message)

def _logic_toggle_lock_bot(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "Admin permissions required.")
        return
    global bot_locked
    bot_locked = not bot_locked
    status = "locked" if bot_locked else "unlocked"
    bot.reply_to(message, f"Bot has been {status}.")

def _logic_admin_panel(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "Admin permissions required.")
        return
    bot.reply_to(message, "Admin Panel\nManage admins. Use inline buttons from /start or admin menu.", reply_markup=create_admin_panel())

def _logic_run_all_scripts(message_or_call):
    if isinstance(message_or_call, telebot.types.Message):
        admin_user_id = message_or_call.from_user.id
        admin_chat_id = message_or_call.chat.id
        reply_func = lambda text, **kwargs: bot.reply_to(message_or_call, text, **kwargs)
        admin_message_obj_for_script_runner = message_or_call
    elif isinstance(message_or_call, telebot.types.CallbackQuery):
        admin_user_id = message_or_call.from_user.id
        admin_chat_id = message_or_call.message.chat.id
        bot.answer_callback_query(message_or_call.id)
        reply_func = lambda text, **kwargs: bot.send_message(admin_chat_id, text, **kwargs)
        admin_message_obj_for_script_runner = message_or_call.message
    else:
        return
    if admin_user_id not in admin_ids:
        reply_func("Admin permissions required.")
        return
    reply_func("Starting process to run all user scripts. This may take a while...")
    started_count = 0
    attempted_users = 0
    skipped_files = 0
    error_files_details = []
    all_user_files_snapshot = dict(user_files)
    for target_user_id, files_for_user in all_user_files_snapshot.items():
        if not files_for_user:
            continue
        attempted_users += 1
        user_folder = get_user_folder(target_user_id)
        for file_name, file_type in files_for_user:
            file_status = get_file_status(target_user_id, file_name)
            if file_status['status'] != FILE_STATUS_APPROVED:
                error_files_details.append(f"`{file_name}` (User {target_user_id}) - Not approved")
                skipped_files += 1
                continue
            if not is_bot_running(target_user_id, file_name):
                file_path = os.path.join(user_folder, file_name)
                if os.path.exists(file_path):
                    try:
                        if file_type == 'py':
                            threading.Thread(target=run_script, args=(file_path, target_user_id, user_folder, file_name, admin_message_obj_for_script_runner)).start()
                            started_count += 1
                        elif file_type == 'js':
                            threading.Thread(target=run_js_script, args=(file_path, target_user_id, user_folder, file_name, admin_message_obj_for_script_runner)).start()
                            started_count += 1
                        else:
                            error_files_details.append(f"`{file_name}` (User {target_user_id}) - Unknown type")
                            skipped_files += 1
                        time.sleep(0.7)
                    except Exception as e:
                        error_files_details.append(f"`{file_name}` (User {target_user_id}) - Start error")
                        skipped_files += 1
                else:
                    error_files_details.append(f"`{file_name}` (User {target_user_id}) - File not found")
                    skipped_files += 1
    summary_msg = f"All Users' Scripts - Processing Complete:\n\nAttempted to start: {started_count} scripts.\nUsers processed: {attempted_users}.\n"
    if skipped_files > 0:
        summary_msg += f"Skipped/Error files: {skipped_files}\n"
        if error_files_details:
            summary_msg += "Details (first 5):\n" + "\n".join([f"  - {err}" for err in error_files_details[:5]])
            if len(error_files_details) > 5:
                summary_msg += "\n  ... and more (check logs)."
    reply_func(summary_msg, parse_mode='Markdown')

# ====================== CALLBACK HANDLERS ======================

def handle_approve_callback(call):
    try:
        admin_id = call.from_user.id
        if admin_id not in admin_ids:
            bot.answer_callback_query(call.id, "Admin permissions required.", show_alert=True)
            return
        _, user_id_str, file_name = call.data.split('_', 2)
        user_id = int(user_id_str)
        if update_file_status(user_id, file_name, FILE_STATUS_APPROVED, admin_id):
            try:
                bot.send_message(user_id, f"✅ **File Approved!**\n\n📁 File: `{file_name}`\n👮‍♂️ Approved by: Admin\n⏰ Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\nYou can now run this file using /checkfiles", parse_mode='Markdown')
            except:
                pass
            bot.answer_callback_query(call.id, f"✅ File approved!")
    except Exception as e:
        bot.answer_callback_query(call.id, "Error processing approval.", show_alert=True)

def handle_reject_callback(call):
    try:
        admin_id = call.from_user.id
        if admin_id not in admin_ids:
            bot.answer_callback_query(call.id, "Admin permissions required.", show_alert=True)
            return
        _, user_id_str, file_name = call.data.split('_', 2)
        user_id = int(user_id_str)
        if update_file_status(user_id, file_name, FILE_STATUS_REJECTED, admin_id):
            try:
                bot.send_message(user_id, f"❌ **File Rejected!**\n\n📁 File: `{file_name}`\n👮‍♂️ Rejected by: Admin\n⏰ Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\nReason: File rejected by admin. Please upload a valid file.", parse_mode='Markdown')
            except:
                pass
            bot.answer_callback_query(call.id, f"❌ File rejected!")
    except Exception as e:
        bot.answer_callback_query(call.id, "Error processing rejection.", show_alert=True)

def handle_review_callback(call):
    try:
        admin_id = call.from_user.id
        if admin_id not in admin_ids:
            bot.answer_callback_query(call.id, "Admin permissions required.", show_alert=True)
            return
        _, user_id_str, file_name = call.data.split('_', 2)
        user_id = int(user_id_str)
        file_status = get_file_status(user_id, file_name)
        review_text = f"📋 **File Review**\n\n👤 **User ID:** `{user_id}`\n📁 **File:** `{file_name}`\n📊 **Type:** {file_status.get('file_type', 'unknown')}\n📋 **Status:** {file_status['status'].upper()}\n\n**Choose action:**"
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(types.InlineKeyboardButton("✅ Approve", callback_data=f'approve_{user_id}_{file_name}'),
                   types.InlineKeyboardButton("❌ Reject", callback_data=f'reject_{user_id}_{file_name}'))
        markup.add(types.InlineKeyboardButton("🔙 Back to Pending", callback_data='view_pending'))
        bot.answer_callback_query(call.id)
        bot.edit_message_text(review_text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode='Markdown')
    except Exception as e:
        bot.answer_callback_query(call.id, "Error loading file review.", show_alert=True)

def upload_callback(call):
    user_id = call.from_user.id
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    if current_files >= file_limit:
        limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
        bot.answer_callback_query(call.id, f"File limit ({current_files}/{limit_str}) reached.", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, "Send your Python (`.py`), JS (`.js`), or ZIP (`.zip`) file.\n\n⚠️ **Note:** All files require admin approval before running.")

def check_files_callback(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    user_files_list = user_files.get(user_id, [])
    if not user_files_list:
        bot.answer_callback_query(call.id, "No files uploaded.", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    response = "📁 **Your Files:**\n\n"
    markup = types.InlineKeyboardMarkup(row_width=1)
    for file_name, file_type in sorted(user_files_list):
        is_running = is_bot_running(user_id, file_name)
        file_status = get_file_status(user_id, file_name)
        status_icon = "🟢" if is_running else "⚪"
        approval_icon = "✅" if file_status['status'] == FILE_STATUS_APPROVED else "⏳" if file_status['status'] == FILE_STATUS_PENDING else "❌"
        btn_text = f"{approval_icon} {file_name} ({file_type}) - {status_icon}"
        markup.add(types.InlineKeyboardButton(btn_text, callback_data=f'file_{user_id}_{file_name}'))
        approval_text = "Approved" if file_status['status'] == FILE_STATUS_APPROVED else "Pending" if file_status['status'] == FILE_STATUS_PENDING else "Rejected"
        response += f"{approval_icon} `{file_name}` - {approval_text}\n"
    markup.add(types.InlineKeyboardButton("Back to Main", callback_data='back_to_main'))
    bot.edit_message_text(response, chat_id, call.message.message_id, reply_markup=markup, parse_mode='Markdown')

def file_control_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "You can only manage your own files.", show_alert=True)
            check_files_callback(call)
            return
        user_files_list = user_files.get(script_owner_id, [])
        if not any(f[0] == file_name for f in user_files_list):
            bot.answer_callback_query(call.id, "File not found.", show_alert=True)
            check_files_callback(call)
            return
        bot.answer_callback_query(call.id)
        is_running = is_bot_running(script_owner_id, file_name)
        file_type = next((f[1] for f in user_files_list if f[0] == file_name), '?')
        bot.edit_message_text(f"📋 **File Controls**\n\n📁 File: `{file_name}`\n📊 Type: {file_type}\n👤 User: `{script_owner_id}`\n🔄 Status: {'Running' if is_running else 'Stopped'}\n", call.message.chat.id, call.message.message_id, reply_markup=create_control_buttons(script_owner_id, file_name, is_running), parse_mode='Markdown')
    except Exception as e:
        bot.answer_callback_query(call.id, "An error occurred.", show_alert=True)

def start_bot_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "Permission denied.", show_alert=True)
            return
        user_files_list = user_files.get(script_owner_id, [])
        file_info = next((f for f in user_files_list if f[0] == file_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "File not found.", show_alert=True)
            return
        file_type = file_info[1]
        user_folder = get_user_folder(script_owner_id)
        file_path = os.path.join(user_folder, file_name)
        if not os.path.exists(file_path):
            bot.answer_callback_query(call.id, f"Error: File missing! Re-upload.", show_alert=True)
            remove_user_file_db(script_owner_id, file_name)
            return
        file_status = get_file_status(script_owner_id, file_name)
        if file_status['status'] != FILE_STATUS_APPROVED:
            bot.answer_callback_query(call.id, f"File not approved yet! Status: {file_status['status']}", show_alert=True)
            return
        if is_bot_running(script_owner_id, file_name):
            bot.answer_callback_query(call.id, f"Script already running.", show_alert=True)
            return
        bot.answer_callback_query(call.id, f"Attempting to start {file_name}...")
        if file_type == 'py':
            threading.Thread(target=run_script, args=(file_path, script_owner_id, user_folder, file_name, call.message)).start()
        elif file_type == 'js':
            threading.Thread(target=run_js_script, args=(file_path, script_owner_id, user_folder, file_name, call.message)).start()
        time.sleep(1)
        is_now_running = is_bot_running(script_owner_id, file_name)
        bot.edit_message_text(f"Controls for: `{file_name}`\nStatus: {'Running' if is_now_running else 'Starting...'}", chat_id_for_reply, call.message.message_id, reply_markup=create_control_buttons(script_owner_id, file_name, is_now_running), parse_mode='Markdown')
    except Exception as e:
        bot.answer_callback_query(call.id, "Error starting script.", show_alert=True)

def stop_bot_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "Permission denied.", show_alert=True)
            return
        if not is_bot_running(script_owner_id, file_name):
            bot.answer_callback_query(call.id, f"Script already stopped.", show_alert=True)
            return
        script_key = f"{script_owner_id}_{file_name}"
        process_info = bot_scripts.get(script_key)
        if process_info:
            kill_process_tree(process_info)
            if script_key in bot_scripts:
                del bot_scripts[script_key]
        bot.answer_callback_query(call.id, f"Stopping {file_name}...")
        bot.edit_message_text(f"Controls for: `{file_name}`\nStatus: Stopped", chat_id_for_reply, call.message.message_id, reply_markup=create_control_buttons(script_owner_id, file_name, False), parse_mode='Markdown')
    except Exception as e:
        bot.answer_callback_query(call.id, "Error stopping script.", show_alert=True)

def restart_bot_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "Permission denied.", show_alert=True)
            return
        bot.answer_callback_query(call.id, f"Restarting {file_name}...")
        if is_bot_running(script_owner_id, file_name):
            script_key = f"{script_owner_id}_{file_name}"
            process_info = bot_scripts.get(script_key)
            if process_info:
                kill_process_tree(process_info)
                if script_key in bot_scripts:
                    del bot_scripts[script_key]
            time.sleep(1)
        start_bot_callback(call)
    except Exception as e:
        bot.answer_callback_query(call.id, "Error restarting.", show_alert=True)

def delete_bot_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "Permission denied.", show_alert=True)
            return
        bot.answer_callback_query(call.id, f"Deleting {file_name}...")
        if is_bot_running(script_owner_id, file_name):
            script_key = f"{script_owner_id}_{file_name}"
            process_info = bot_scripts.get(script_key)
            if process_info:
                kill_process_tree(process_info)
                if script_key in bot_scripts:
                    del bot_scripts[script_key]
            time.sleep(0.5)
        user_folder = get_user_folder(script_owner_id)
        file_path = os.path.join(user_folder, file_name)
        log_path = os.path.join(user_folder, f"{os.path.splitext(file_name)[0]}.log")
        if os.path.exists(file_path):
            os.remove(file_path)
        if os.path.exists(log_path):
            os.remove(log_path)
        remove_user_file_db(script_owner_id, file_name)
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM file_approvals WHERE user_id=? AND file_name=?', (script_owner_id, file_name))
            conn.commit()
        except:
            pass
        finally:
            conn.close()
        bot.edit_message_text(f"File `{file_name}` deleted!", chat_id_for_reply, call.message.message_id, parse_mode='Markdown')
    except Exception as e:
        bot.answer_callback_query(call.id, "Error deleting.", show_alert=True)

def logs_bot_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "Permission denied.", show_alert=True)
            return
        user_folder = get_user_folder(script_owner_id)
        log_path = os.path.join(user_folder, f"{os.path.splitext(file_name)[0]}.log")
        if not os.path.exists(log_path):
            bot.answer_callback_query(call.id, f"No logs found.", show_alert=True)
            return
        bot.answer_callback_query(call.id)
        with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
            log_content = f.read()[-3000:]
        if not log_content.strip():
            log_content = "(Log is empty)"
        bot.send_message(chat_id_for_reply, f"Logs for `{file_name}`:\n```\n{log_content}\n```", parse_mode='Markdown')
    except Exception as e:
        bot.send_message(call.message.chat.id, f"Error reading log: {e}")

def speed_callback(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    start_cb_ping_time = time.time()
    try:
        bot.send_chat_action(chat_id, 'typing')
        response_time = round((time.time() - start_cb_ping_time) * 1000, 2)
        status = "Unlocked" if not bot_locked else "Locked"
        if user_id == OWNER_ID:
            user_level = "Owner"
        elif user_id in admin_ids:
            user_level = "Admin"
        elif user_id in user_subscriptions and user_subscriptions[user_id].get('expiry', datetime.min) > datetime.now():
            user_level = "Premium"
        else:
            user_level = "Free User"
        speed_msg = f"Bot Speed & Status:\n\nAPI Response Time: {response_time} ms\nBot Status: {status}\nYour Level: {user_level}"
        if user_id in admin_ids:
            pending_count = get_pending_files_count()
            speed_msg += f"\n📋 Pending Files: {pending_count}"
        bot.answer_callback_query(call.id)
        bot.edit_message_text(speed_msg, chat_id, call.message.message_id, reply_markup=create_main_menu_inline(user_id))
    except Exception as e:
        bot.answer_callback_query(call.id, "Error in speed test.", show_alert=True)

def back_to_main_callback(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
    if user_id == OWNER_ID:
        user_status = "Owner"
    elif user_id in admin_ids:
        user_status = "Admin"
    elif user_id in user_subscriptions:
        expiry_date = user_subscriptions[user_id].get('expiry')
        if expiry_date and expiry_date > datetime.now():
            user_status = "Premium"
            days_left = (expiry_date - datetime.now()).days
            expiry_info = f"\nSubscription expires in: {days_left} days"
        else:
            user_status = "Free User (Expired Sub)"
    else:
        user_status = "Free User"
    admin_info = ""
    if user_id in admin_ids:
        pending_count = get_pending_files_count()
        if pending_count > 0:
            admin_info = f"\n📋 Pending Files: {pending_count}"
    main_menu_text = f"Welcome back, {call.from_user.first_name}!\n\nID: `{user_id}`\nStatus: {user_status}{admin_info}\nFiles: {current_files} / {limit_str}\n\nUse buttons or type commands."
    bot.answer_callback_query(call.id)
    bot.edit_message_text(main_menu_text, chat_id, call.message.message_id, reply_markup=create_main_menu_inline(user_id), parse_mode='Markdown')

def subscription_management_callback(call):
    bot.answer_callback_query(call.id)
    bot.edit_message_text("Subscription Management\nSelect action:", call.message.chat.id, call.message.message_id, reply_markup=create_subscription_menu())

def stats_callback(call):
    bot.answer_callback_query(call.id)
    _logic_statistics(call.message)

def lock_bot_callback(call):
    global bot_locked
    bot_locked = True
    bot.answer_callback_query(call.id, "Bot locked.")

def unlock_bot_callback(call):
    global bot_locked
    bot_locked = False
    bot.answer_callback_query(call.id, "Bot unlocked.")

def run_all_scripts_callback(call):
    _logic_run_all_scripts(call)

def broadcast_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "Send message to broadcast.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_broadcast_message)

def process_broadcast_message(message):
    user_id = message.from_user.id
    if user_id not in admin_ids:
        bot.reply_to(message, "Not authorized.")
        return
    if message.text and message.text.lower() == '/cancel':
        bot.reply_to(message, "Broadcast cancelled.")
        return
    broadcast_text = message.text
    if not broadcast_text:
        bot.reply_to(message, "Cannot broadcast empty message.")
        return
    markup = types.InlineKeyboardMarkup()
    markup.row(types.InlineKeyboardButton("Confirm & Send", callback_data=f"confirm_broadcast_{message.message_id}"),
               types.InlineKeyboardButton("Cancel", callback_data="cancel_broadcast"))
    bot.reply_to(message, f"Confirm Broadcast:\n\n```\n{broadcast_text[:500]}\n```\nTo **{len(active_users)}** users. Sure?", reply_markup=markup, parse_mode='Markdown')

def handle_confirm_broadcast(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    if user_id not in admin_ids:
        bot.answer_callback_query(call.id, "Admin only.", show_alert=True)
        return
    original_message = call.message.reply_to_message
    if not original_message or not original_message.text:
        bot.answer_callback_query(call.id, "No message to broadcast.")
        return
    broadcast_text = original_message.text
    bot.answer_callback_query(call.id, "Starting broadcast...")
    bot.edit_message_text(f"Broadcasting to {len(active_users)} users...", chat_id, call.message.message_id, reply_markup=None)
    thread = threading.Thread(target=execute_broadcast, args=(broadcast_text, chat_id))
    thread.start()

def handle_cancel_broadcast(call):
    bot.answer_callback_query(call.id, "Broadcast cancelled.")
    bot.delete_message(call.message.chat.id, call.message.message_id)

def execute_broadcast(broadcast_text, admin_chat_id):
    sent_count = 0
    failed_count = 0
    for user_id_bc in list(active_users):
        try:
            bot.send_message(user_id_bc, broadcast_text, parse_mode='Markdown')
            sent_count += 1
        except:
            failed_count += 1
        time.sleep(0.1)
    result_msg = f"Broadcast Complete!\n\nSent: {sent_count}\nFailed: {failed_count}\nTargets: {len(active_users)}"
    bot.send_message(admin_chat_id, result_msg)

def admin_panel_callback(call):
    bot.answer_callback_query(call.id)
    bot.edit_message_text("Admin Panel\nManage admins.", call.message.chat.id, call.message.message_id, reply_markup=create_admin_panel())

def add_admin_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "Enter User ID to promote to Admin.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_add_admin_id)

def process_add_admin_id(message):
    if message.from_user.id != OWNER_ID:
        bot.reply_to(message, "Owner only.")
        return
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "Admin promotion cancelled.")
        return
    try:
        new_admin_id = int(message.text.strip())
        if new_admin_id <= 0:
            raise ValueError
        if new_admin_id == OWNER_ID:
            bot.reply_to(message, "Owner is already Owner.")
            return
        if new_admin_id in admin_ids:
            bot.reply_to(message, f"User `{new_admin_id}` already Admin.")
            return
        add_admin_db(new_admin_id)
        bot.reply_to(message, f"User `{new_admin_id}` promoted to Admin.")
    except:
        bot.reply_to(message, "Invalid ID. Send numerical ID.")

def remove_admin_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "Enter User ID of Admin to remove.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_remove_admin_id)

def process_remove_admin_id(message):
    if message.from_user.id != OWNER_ID:
        bot.reply_to(message, "Owner only.")
        return
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "Admin removal cancelled.")
        return
    try:
        admin_id_remove = int(message.text.strip())
        if admin_id_remove <= 0:
            raise ValueError
        if admin_id_remove == OWNER_ID:
            bot.reply_to(message, "Owner cannot remove self.")
            return
        if admin_id_remove not in admin_ids:
            bot.reply_to(message, f"User `{admin_id_remove}` not Admin.")
            return
        if remove_admin_db(admin_id_remove):
            bot.reply_to(message, f"Admin `{admin_id_remove}` removed.")
        else:
            bot.reply_to(message, f"Failed to remove admin.")
    except:
        bot.reply_to(message, "Invalid ID.")

def list_admins_callback(call):
    bot.answer_callback_query(call.id)
    admin_list_str = "\n".join(f"- `{aid}` {'(Owner)' if aid == OWNER_ID else ''}" for aid in sorted(list(admin_ids)))
    if not admin_list_str:
        admin_list_str = "(No Owner/Admins configured!)"
    bot.edit_message_text(f"Current Admins:\n\n{admin_list_str}", call.message.chat.id, call.message.message_id, reply_markup=create_admin_panel(), parse_mode='Markdown')

def add_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "Enter User ID & days (e.g., `12345678 30`).\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_add_subscription_details)

def process_add_subscription_details(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "Not authorized.")
        return
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "Sub add cancelled.")
        return
    try:
        parts = message.text.split()
        if len(parts) != 2:
            raise ValueError
        sub_user_id = int(parts[0].strip())
        days = int(parts[1].strip())
        if sub_user_id <= 0 or days <= 0:
            raise ValueError
        current_expiry = user_subscriptions.get(sub_user_id, {}).get('expiry')
        start_date_new_sub = datetime.now()
        if current_expiry and current_expiry > start_date_new_sub:
            start_date_new_sub = current_expiry
        new_expiry = start_date_new_sub + timedelta(days=days)
        save_subscription(sub_user_id, new_expiry)
        bot.reply_to(message, f"Sub for `{sub_user_id}` by {days} days.\nNew expiry: {new_expiry:%Y-%m-%d}")
    except:
        bot.reply_to(message, "Invalid format. Use: ID days")

def remove_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "Enter User ID to remove sub.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_remove_subscription_id)

def process_remove_subscription_id(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "Not authorized.")
        return
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "Sub removal cancelled.")
        return
    try:
        sub_user_id_remove = int(message.text.strip())
        if sub_user_id_remove <= 0:
            raise ValueError
        if sub_user_id_remove not in user_subscriptions:
            bot.reply_to(message, f"User `{sub_user_id_remove}` no active sub.")
            return
        remove_subscription_db(sub_user_id_remove)
        bot.reply_to(message, f"Sub for `{sub_user_id_remove}` removed.")
    except:
        bot.reply_to(message, "Invalid ID.")

def check_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "Enter User ID to check sub.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_check_subscription_id)

def process_check_subscription_id(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "Not authorized.")
        return
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "Sub check cancelled.")
        return
    try:
        sub_user_id_check = int(message.text.strip())
        if sub_user_id_check <= 0:
            raise ValueError
        if sub_user_id_check in user_subscriptions:
            expiry_dt = user_subscriptions[sub_user_id_check].get('expiry')
            if expiry_dt and expiry_dt > datetime.now():
                days_left = (expiry_dt - datetime.now()).days
                bot.reply_to(message, f"User `{sub_user_id_check}` active sub.\nExpires in: {days_left} days")
            else:
                bot.reply_to(message, f"User `{sub_user_id_check}` no active sub or expired.")
                remove_subscription_db(sub_user_id_check)
        else:
            bot.reply_to(message, f"User `{sub_user_id_check}` no active sub.")
    except:
        bot.reply_to(message, "Invalid ID.")

def handle_mpx_command(message):
    user_id = message.from_user.id
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "Bot is currently locked. Try again later.")
        return
    if not message.text or len(message.text.split()) < 2:
        bot.reply_to(message, "Please provide a query after /mpx command.\nExample: `/mpx What is AI?`", parse_mode='Markdown')
        return
    query = message.text.split(' ', 1)[1]
    bot.send_chat_action(message.chat.id, 'typing')
    if not A4F_API_KEY:
        bot.reply_to(message, "API key not configured. Please contact owner.")
        return
    try:
        headers = {"Authorization": f"Bearer {A4F_API_KEY}", "Content-Type": "application/json"}
        payload = {"model": A4F_MODEL, "messages": [{"role": "user", "content": query}], "temperature": 0.7}
        response = requests.post(A4F_API_URL, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        result = response.json()
        answer = result.get('choices', [{}])[0].get('message', {}).get('content', 'No response from API')
        if len(answer) > 4000:
            for x in range(0, len(answer), 4000):
                bot.reply_to(message, answer[x:x+4000])
        else:
            bot.reply_to(message, answer)
    except Exception as e:
        bot.reply_to(message, f"Error: {str(e)[:200]}")

def ping(message):
    start_ping_time = time.time()
    msg = bot.reply_to(message, "Pong!")
    latency = round((time.time() - start_ping_time) * 1000, 2)
    uptime_str = get_uptime()
    bot.edit_message_text(f"Pong!\nLatency: {latency} ms\nUptime: {uptime_str}", message.chat.id, msg.message_id)

# ====================== MESSAGE HANDLERS ======================

@bot.message_handler(commands=['start', 'help'])
def command_send_welcome(message):
    _logic_send_welcome(message)

@bot.message_handler(commands=['mpx'])
def command_mpx(message):
    handle_mpx_command(message)

@bot.message_handler(commands=['pending'])
def command_pending(message):
    _logic_view_pending(message)

@bot.message_handler(commands=['status'])
def command_status(message):
    _logic_statistics(message)

@bot.message_handler(commands=['uptime'])
def command_uptime_handler(message):
    _logic_uptime(message)

@bot.message_handler(commands=['ping'])
def command_ping(message):
    ping(message)

BUTTON_TEXT_TO_LOGIC = {
    "📢 Updates Channel": _logic_updates_channel,
    "📤 Upload File": _logic_upload_file,
    "📂 Check Files": _logic_check_files,
    "⚡ Bot Speed": _logic_bot_speed,
    "📞 Contact Owner": _logic_contact_owner,
    "📊 Statistics": _logic_statistics,
    "⏱ Uptime": _logic_uptime,
    "💳 Subscriptions": _logic_subscriptions_panel,
    "📢 Broadcast": _logic_broadcast_init,
    "🔒 Lock Bot": _logic_toggle_lock_bot,
    "🟢 Running All Code": _logic_run_all_scripts,
    "👑 Admin Panel": _logic_admin_panel,
    "🤖 MPX AI": lambda m: handle_mpx_command(m)
}

@bot.message_handler(func=lambda message: message.text in BUTTON_TEXT_TO_LOGIC)
def handle_button_text(message):
    logic_func = BUTTON_TEXT_TO_LOGIC.get(message.text)
    if logic_func:
        logic_func(message)

@bot.message_handler(content_types=['document'])
def handle_file_upload_doc(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    doc = message.document
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "Bot locked, cannot accept files.")
        return
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    if current_files >= file_limit:
        limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
        bot.reply_to(message, f"File limit ({current_files}/{limit_str}) reached.")
        return
    file_name = doc.file_name
    if not file_name:
        bot.reply_to(message, "No file name.")
        return
    file_ext = os.path.splitext(file_name)[1].lower()
    if file_ext not in ['.py', '.js', '.zip']:
        bot.reply_to(message, "Unsupported type! Only `.py`, `.js`, `.zip` allowed.")
        return
    max_file_size = 20 * 1024 * 1024
    if doc.file_size > max_file_size:
        bot.reply_to(message, f"File too large (Max: 20 MB).")
        return
    try:
        download_wait_msg = bot.reply_to(message, f"Downloading `{file_name}`...")
        file_info_tg_doc = bot.get_file(doc.file_id)
        downloaded_file_content = bot.download_file(file_info_tg_doc.file_path)
        bot.edit_message_text(f"Downloaded `{file_name}`. Processing...", chat_id, download_wait_msg.message_id)
        user_folder = get_user_folder(user_id)
        if file_ext == '.zip':
            handle_zip_file(downloaded_file_content, file_name, message)
        else:
            file_path = os.path.join(user_folder, file_name)
            with open(file_path, 'wb') as f:
                f.write(downloaded_file_content)
            if file_ext == '.js':
                handle_js_file(file_path, user_id, user_folder, file_name, message)
            elif file_ext == '.py':
                handle_py_file(file_path, user_id, user_folder, file_name, message)
    except Exception as e:
        bot.reply_to(message, f"Error: {str(e)[:200]}")

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    data = call.data
    if bot_locked and call.from_user.id not in admin_ids and data not in ['back_to_main', 'speed', 'stats', 'mpx_ai', 'uptime']:
        bot.answer_callback_query(call.id, "Bot locked by admin.", show_alert=True)
        return
    if data == 'upload':
        upload_callback(call)
    elif data == 'check_files':
        check_files_callback(call)
    elif data.startswith('file_'):
        file_control_callback(call)
    elif data.startswith('start_'):
        start_bot_callback(call)
    elif data.startswith('stop_'):
        stop_bot_callback(call)
    elif data.startswith('restart_'):
        restart_bot_callback(call)
    elif data.startswith('delete_'):
        delete_bot_callback(call)
    elif data.startswith('logs_'):
        logs_bot_callback(call)
    elif data == 'speed':
        speed_callback(call)
    elif data == 'back_to_main':
        back_to_main_callback(call)
    elif data == 'subscription':
        subscription_management_callback(call)
    elif data == 'stats':
        stats_callback(call)
    elif data == 'lock_bot':
        lock_bot_callback(call)
    elif data == 'unlock_bot':
        unlock_bot_callback(call)
    elif data == 'run_all_scripts':
        run_all_scripts_callback(call)
    elif data == 'broadcast':
        broadcast_init_callback(call)
    elif data == 'admin_panel':
        admin_panel_callback(call)
    elif data == 'add_admin':
        add_admin_init_callback(call)
    elif data == 'remove_admin':
        remove_admin_init_callback(call)
    elif data == 'list_admins':
        list_admins_callback(call)
    elif data == 'add_subscription':
        add_subscription_init_callback(call)
    elif data == 'remove_subscription':
        remove_subscription_init_callback(call)
    elif data == 'check_subscription':
        check_subscription_init_callback(call)
    elif data == 'mpx_ai':
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, "Please send your query using the /mpx command followed by your question.\nExample: `/mpx What is AI?`", parse_mode='Markdown')
    elif data == 'uptime':
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, f"Bot Uptime: `{get_uptime()}`", parse_mode='Markdown')
    elif data.startswith('approve_'):
        handle_approve_callback(call)
    elif data.startswith('reject_'):
        handle_reject_callback(call)
    elif data.startswith('review_'):
        handle_review_callback(call)
    elif data == 'view_pending':
        if call.from_user.id in admin_ids:
            _logic_view_pending(call.message)
            bot.answer_callback_query(call.id)
        else:
            bot.answer_callback_query(call.id, "Admin permissions required.", show_alert=True)
    elif data.startswith('confirm_broadcast_'):
        handle_confirm_broadcast(call)
    elif data == 'cancel_broadcast':
        handle_cancel_broadcast(call)
    else:
        bot.answer_callback_query(call.id, "Unknown action.")

def cleanup():
    logger.warning("Shutdown. Cleaning up processes...")
    script_keys_to_stop = list(bot_scripts.keys())
    for key in script_keys_to_stop:
        if key in bot_scripts:
            kill_process_tree(bot_scripts[key])
    logger.warning("Cleanup finished.")

atexit.register(cleanup)
signal.signal(signal.SIGTERM, lambda sig, frame: cleanup())
signal.signal(signal.SIGINT, lambda sig, frame: cleanup())

# ====================== RAILWAY MAIN ======================
if __name__ == '__main__':
    logger.info("=" * 50)
    logger.info("Bot Starting Up on Railway...")
    logger.info(f"Python: {sys.version.split()[0]}")
    logger.info(f"Base Dir: {BASE_DIR}")
    logger.info(f"Data Dir: {DATA_DIR}")
    logger.info(f"Owner ID: {OWNER_ID}")
    logger.info(f"Admins: {admin_ids}")
    logger.info(f"Start Time: {BOT_START_TIME}")
    logger.info("=" * 50)
    logger.info("Starting bot polling...")
    
    # Simple polling for Railway
    while True:
        try:
            bot.infinity_polling(timeout=60, long_polling_timeout=30)
        except Exception as e:
            logger.error(f"Polling error: {e}")
            time.sleep(5)