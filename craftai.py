import telebot
from telegramify_markdown import markdownify
import requests
import json
import os
import datetime
import pytz
import base64
import io
import re
import qrcode
from PIL import Image
import sqlite3
import threading
import subprocess
import shlex
import time
import traceback
from typing import Dict, Any, Optional
import yaml

from dotenv import load_dotenv
load_dotenv()

# Конфігурація API
BOT_TOKEN = os.getenv("CRAFTAI_BOT_TOKEN")
GEMINI_API_KEY = os.getenv("CRAFTAI_GEMINI_API_KEY")
GEMINI_MODEL_NAME = os.getenv("CRAFTAI_GEMINI_MODEL_NAME", "gemini-3-flash-preview")
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL_NAME}:generateContent"
YOUTUBE_API_KEY = os.getenv("CRAFTAI_YOUTUBE_API_KEY")
YOUTUBE_CHANNEL_ID = os.getenv("CRAFTAI_YOUTUBE_CHANNEL_ID", "UCkVpHSWbRfn_nkh8xJh7aVA")
KNOWLEDGE_API_URL = os.getenv("CRAFTAI_KNOWLEDGE_API_URL")

# Конфігурація Telegram
DEV_CHAT_ID = int(os.getenv("CRAFTAI_DEV_CHAT_ID", "-1002729108854"))
TOPIC_ID_ISSUES = int(os.getenv("CRAFTAI_TOPIC_ID_ISSUES", "16"))
TOPIC_ID_FEEDBACK = int(os.getenv("CRAFTAI_TOPIC_ID_FEEDBACK", "15"))

# Загальні налаштування
DEFAULT_TIMEZONE = os.getenv("CRAFTAI_DEFAULT_TIMEZONE", 'Europe/Kyiv')
TEST_ISSUES_ALLOWED = os.getenv("CRAFTAI_TEST_ISSUES_ALLOWED", "False").lower() == "true"
ALLOWED_EXTENSIONS = {
    'py', 'js', 'html', 'css', 'php', 'sh', 'bat', 'vbs',
    'ps1', 'txt',
    'ini', 'xml', 'json', 'yaml', 'yml', 'md', 'log', 'csv', 'go', 'java',
    'c', 'cpp', 'h', 'hpp', 'cs', 'rb', 'pl', 'swift', 'kt', 'ts', 'jsx',
    'tsx', 'reg', 'toml', 'conf', 'config', 'env', 'htaccess', 'sql', 'dart',
    'vue', 'svelte', 'rs', 'jl', 'f90', 'for', 'cob', 'lua', 'r', 'groovy',
    'scala', 'clj', 'cljs', 'lisp', 'scm', 'sps', 'hx', 'nim', 'd', 'zig',
    'asm', 's', 'mk', 'make', 'dockerfile', 'npmrc', 'gitattributes',
    'gitignore', 'editorconfig', 'prettierrc', 'eslintrc', 'babelrc',
    'tsconfig', 'vite.config', 'webpack.config', 'jenkinsfile',
    'gitlab-ci.yml', 'travis.yml', 'azure-pipelines.yml',
    'circleci/config.yml', 'terraform', 'tf', 'psm1', 'psd1', 'ps1xml',
    'vmf', 'nut', 'gn', 'gni', 'mm', 'm', 'idl', 'tcl', 'exp', 'rc', 'def',
    'map'
}

# Функції для роботи з базою даних SQLite
def init_db():
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            settings TEXT,
            is_new_user INTEGER DEFAULT 1
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            chat_id INTEGER PRIMARY KEY,
            user_id TEXT,
            name TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            message_id INTEGER PRIMARY KEY,
            chat_id INTEGER,
            role TEXT,
            parts TEXT,
            FOREIGN KEY (chat_id) REFERENCES chats(chat_id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS user_openapi_tools (
            id INTEGER PRIMARY KEY,
            user_id TEXT,
            spec_name TEXT,
            spec_content TEXT,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    """)
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = c.fetchone()
    conn.close()
    return user

def create_user(user_id, settings):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, settings) VALUES (?, ?)", (user_id, settings))
    conn.commit()
    conn.close()

def update_user_settings(user_id, settings):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("UPDATE users SET settings = ? WHERE user_id = ?", (settings, user_id))
    conn.commit()
    conn.close()

def get_chats_by_user(user_id, limit=10, offset=0):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("SELECT * FROM chats WHERE user_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?", (user_id, limit, offset))
    chats = c.fetchall()
    conn.close()
    return chats

def count_chats_by_user(user_id):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM chats WHERE user_id = ?", (user_id,))
    count = c.fetchone()[0]
    conn.close()
    return count

def create_chat(user_id, name):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("INSERT INTO chats (user_id, name) VALUES (?, ?)", (user_id, name))
    chat_id = c.lastrowid
    conn.commit()
    conn.close()
    return chat_id

def get_chat_messages(chat_id):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("SELECT role, parts FROM messages WHERE chat_id = ? ORDER BY message_id", (chat_id,))
    messages = c.fetchall()
    conn.close()
    return messages

def add_message_to_chat(chat_id, role, parts):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("INSERT INTO messages (chat_id, role, parts) VALUES (?, ?, ?)", (chat_id, role, parts))
    conn.commit()
    conn.close()

def update_chat_name(chat_id, new_name):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("UPDATE chats SET name = ? WHERE chat_id = ?", (new_name, chat_id))
    conn.commit()
    conn.close()

def delete_chat(chat_id):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("DELETE FROM messages WHERE chat_id = ?", (chat_id,))
    c.execute("DELETE FROM chats WHERE chat_id = ?", (chat_id,))
    conn.commit()
    conn.close()

def delete_all_chats(user_id):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("DELETE FROM messages WHERE chat_id IN (SELECT chat_id FROM chats WHERE user_id = ?)", (user_id,))
    c.execute("DELETE FROM chats WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def add_user_tool(user_id, spec_name, spec_content):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("INSERT INTO user_openapi_tools (user_id, spec_name, spec_content) VALUES (?, ?, ?)", (user_id, spec_name, spec_content))
    conn.commit()
    conn.close()

def get_user_tools(user_id):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("SELECT id, spec_name, spec_content FROM user_openapi_tools WHERE user_id = ?", (user_id,))
    tools = c.fetchall()
    conn.close()
    return tools

def delete_user_tool(tool_id):
    conn = sqlite3.connect('craftai.db')
    c = conn.cursor()
    c.execute("DELETE FROM user_openapi_tools WHERE id = ?", (tool_id,))
    conn.commit()
    conn.close()

GEMINI_TOOLS = [
    {
        "name": "open_urls",
        "description": "Відкрити та прочитати вміст веб-сторінок. Використовуй це, щоб отримати детальний вміст за посиланням.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "urls": {
                    "type": "ARRAY",
                    "description": "Список URL адрес",
                    "items": {"type": "STRING"}
                }
            },
            "required": ["urls"]
        }
    },
    {
        "name": "report_issue",
        "description": "Повідомити розробникам про проблему або баг.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "issue_text": {
                    "type": "STRING",
                    "description": "Опис проблеми"
                }
            },
            "required": ["issue_text"]
        }
    },
    {
        "name": "send_feedback",
        "description": "Надіслати відгук розробникам.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "feedback_text": {
                    "type": "STRING",
                    "description": "Текст відгуку"
                }
            },
            "required": ["feedback_text"]
        }
    },
    {
        "name": "gen_qr",
        "description": "Згенерувати QR-коди для тексту або посилань.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "data_list": {
                    "type": "ARRAY",
                    "description": "Список даних для кодування",
                    "items": {"type": "STRING"}
                }
            },
            "required": ["data_list"]
        }
    },
    {
        "name": "create_files",
        "description": "Створити текстові файли та надіслати їх користувачу.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "files": {
                    "type": "ARRAY",
                    "description": "Список файлів",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "name": {"type": "STRING", "description": "Ім'я файлу"},
                            "text_content": {"type": "STRING", "description": "Вміст файлу"}
                        },
                        "required": ["name"]
                    }
                }
            },
            "required": ["files"]
        }
    },
    {
        "name": "call_user_tool",
        "description": "Викликати сторонній інструмент користувача (OpenAPI). Використовуй це, якщо користувач надав специфікацію інструменту.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "tool_name": {"type": "STRING", "description": "Назва інструменту/операції зі специфікації"},
                "arguments": {"type": "STRING", "description": "Аргументи для виклику у форматі JSON рядка"}
            },
            "required": ["tool_name", "arguments"]
        }
    }
]

# Основний код бота
bot = telebot.TeleBot(BOT_TOKEN)
user_states = {}  # Словник для зберігання станів користувачів

main_markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
main_markup.add(telebot.types.KeyboardButton("Новий чат"), telebot.types.KeyboardButton("Чати"))
main_markup.add(telebot.types.KeyboardButton("Допомога"), telebot.types.KeyboardButton("Налаштування"))

settings_menu_markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
settings_menu_markup.add(telebot.types.KeyboardButton("Змінити часовий пояс"))
settings_menu_markup.add(telebot.types.KeyboardButton("Очистити чати"))
settings_menu_markup.add(telebot.types.KeyboardButton("Завантажити інструменти (OpenAPI)"))
settings_menu_markup.add(telebot.types.KeyboardButton("Мої інструменти"))
settings_menu_markup.add(telebot.types.KeyboardButton("Назад до головного меню"))

cancel_markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
cancel_markup.add(telebot.types.KeyboardButton("Скасувати"))

def get_yt_stats():
    channel_url = f"https://www.googleapis.com/youtube/v3/channels?part=statistics&id={YOUTUBE_CHANNEL_ID}&key={YOUTUBE_API_KEY}"
    channel_response = requests.get(channel_url)
    channel_data = channel_response.json()

    if "items" in channel_data:
        statistics = channel_data["items"][0]["statistics"]
        subscribers = statistics.get("subscriberCount", "N/A")
        total_views = statistics.get("viewCount", "N/A")
        video_count = statistics.get("videoCount", "N/A")
        full_statistics = {
            "subscriberCount": subscribers,
            "viewCount": total_views,
            "videoCount": video_count
        }
        return full_statistics
    else:
        return None

def yt_stats_forAI():
    try:
        statistics = get_yt_stats()
        if statistics:
            return f"""Here is our YouTube channel statistics:
Subscriber Count: {statistics["subscriberCount"]}
Total Views Count: {statistics["viewCount"]}
Video Count: {statistics["videoCount"]}"""
        else:
            return ""
    except Exception as e:
        print(f"Error getting YouTube stats for AI: {e}")
        return ""

def get_craftai_knowledge():
    if not KNOWLEDGE_API_URL:
        return ""
    try:
        response = requests.get(KNOWLEDGE_API_URL, timeout=10)
        response.raise_for_status()
        return response.text
    except Exception as e:
        print(f"Error fetching knowledge: {e}")
        return ""

def load_user_data(user_id):
    user_data = get_user(str(user_id))
    if not user_data:
        create_user(str(user_id), json.dumps({"timezone": DEFAULT_TIMEZONE}))
        user_data = get_user(str(user_id))
    settings = json.loads(user_data[1])
    return settings

def save_user_settings(user_id, settings):
    update_user_settings(str(user_id), json.dumps(settings))

def fetch_webpage_content(url):
    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        html_content = response.text
        max_content_length = 4000
        if len(html_content) > max_content_length:
            html_content = html_content[:max_content_length] + "...\n(Вміст сторінки обрізано)"
        return html_content
    except requests.exceptions.RequestException as e:
        print(f"Error fetching webpage content from {url}: {e}")
        return f"Не вдалося отримати вміст сторінки за посиланням: {url}.\nПомилка: {e}"
    except Exception as e:
        print(f"Unexpected error fetching webpage content from {url}: {e}")
        return f"Несподівана помилка при отриманні вмісту сторінки за посиланням: {url}."

def _send_response(chat_id, text, parse_mode=None, reply_markup=None):
    if parse_mode == "MarkdownV2":
        text = markdownify(text)

    bot.send_message(chat_id, text, parse_mode=parse_mode, reply_markup=reply_markup)

def _send_error_response(chat_id, error_message, reply_markup=None):
    bot.send_message(chat_id, error_message, reply_markup=reply_markup)

def set_new_timezone(message):
    user_id = str(message.from_user.id)
    new_timezone_str = message.text.strip()
    
    if new_timezone_str == "Скасувати":
        user_states.pop(user_id, None)
        _send_response(message.chat.id, "Дію скасовано.", reply_markup=settings_menu_markup)
        return

    settings = load_user_data(user_id)
    response_text = ""
    try:
        pytz.timezone(new_timezone_str)
        settings["timezone"] = new_timezone_str
        save_user_settings(user_id, settings)
        response_text = f"Часовий пояс успішно змінено на <b>{new_timezone_str}</b>."
    except pytz.UnknownTimeZoneError:
        response_text = "Невірний часовий пояс. Будь ласка, спробуйте ще раз з коректною назвою (наприклад, 'Europe/London' або 'America/New_York')."
    except Exception as e:
        response_text = "Виникла помилка при зміні часового поясу. Будь ласка, спробуйте ще раз."
        print(f"Error setting timezone for user {user_id}: {e}")
    
    user_states.pop(user_id, None)
    bot.send_message(message.chat.id, response_text, parse_mode="HTML", reply_markup=settings_menu_markup)

def set_bot_commands():
    commands = [
        telebot.types.BotCommand("start", "Почати спілкування з ботом"),
        telebot.types.BotCommand("cancel", "Скасувати поточну дію"),
        telebot.types.BotCommand("new_chat", "Створити новий чат"),
        telebot.types.BotCommand("chats", "Показати список чатів"),
        telebot.types.BotCommand("help", "Показати довідкове повідомлення"),
        telebot.types.BotCommand("settings", "Показати налаштування бота")
    ]
    bot.set_my_commands(commands, scope=telebot.types.BotCommandScopeAllPrivateChats())
    print("Команди бота встановлено для приватних чатів.")

def generate_qr_code_base64(data_list):
    qr_codes_base64 = []
    for data_item in data_list:
        try:
            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_L,
                box_size=10,
                border=4,
            )
            qr.add_data(data_item)
            qr.make(fit=True)

            img = qr.make_image(fill_color="black", back_color="white").convert('RGB')
            
            byte_arr = io.BytesIO()
            img.save(byte_arr, format='PNG')
            encoded_img = base64.b64encode(byte_arr.getvalue()).decode('utf-8')
            qr_codes_base64.append(encoded_img)
        except Exception as e:
            print(f"Error generating QR code for '{data_item}': {e}")
            qr_codes_base64.append(None)
    return qr_codes_base64

def create_and_send_files(chat_id, files_data):
    sent_files_info = []
    for file_item in files_data:
        file_name = file_item.get("name")
        file_content = file_item.get("text_content", "Пустий файл CraftAI. Оскільки Telegram не дозволяє надіслати пустий файл, це вміст який його заповнить.")

        if not file_name:
            sent_files_info.append(f"❌ Не вдалося створити файл: не вказано ім'я файлу.")
            continue

        try:
            with io.BytesIO(file_content.encode('utf-8')) as f:
                f.name = file_name
                bot.send_document(chat_id, f)
            sent_files_info.append(f"✅ Файл '{file_name}' успішно створено та надіслано.")
        except Exception as e:
            print(f"Error creating/sending file '{file_name}': {e}")
            sent_files_info.append(f"❌ Помилка при створенні/надсиланні файлу '{file_name}': {e}")
    return "\n".join(sent_files_info)


@bot.message_handler(commands=['start'])
def handle_start(message):
    user_id = str(message.from_user.id)
    settings = load_user_data(user_id)
    
    chats = get_chats_by_user(user_id)
    if not chats:
        chat_id = create_chat(user_id, "Новий чат")
        _send_response(message.chat.id, f"Вітаємо! Я CraftAI 3 Flash. Ваш новий чат створено.\nID чату: <b>{chat_id}</b>", parse_mode="HTML", reply_markup=main_markup)
        user_states[user_id] = {"current_chat_id": chat_id}
    else:
        _send_response(message.chat.id, "Вітаємо! Я CraftAI 3 Flash. Задавайте ваші питання, і я спробую на них відповісти!", reply_markup=main_markup)

@bot.message_handler(commands=['help'])
def handle_help(message):
    help_text = """
Я CraftAI 3 Flash, ваш помічник.
Я можу відповідати на різноманітні запитання.
Ось мої команди:
/start - Почати спілкування з ботом.
/new_chat - Створити новий чат.
/chats - Показати список ваших чатів.
/cancel - Скасувати поточну дію.
/help - Показати це довідкове повідомлення.
/settings - Показати налаштування бота.
Ви також можете надсилати мені фото, геолокацію та контакти.
"""
    _send_response(message.chat.id, help_text, parse_mode="HTML", reply_markup=main_markup)

@bot.message_handler(func=lambda message: message.text == "Допомога")
def handle_help_button(message):
    handle_help(message)

@bot.message_handler(commands=['clear'])
def handle_clear(message):
    _send_response(message.chat.id, "Використайте кнопку 'Очистити чати' в 'Налаштуваннях' або видаліть конкретний чат.", reply_markup=main_markup)

@bot.message_handler(func=lambda message: message.text == "Очистити історію")
def handle_clear_button(message):
    handle_clear(message)

@bot.message_handler(commands=['cancel'])
@bot.message_handler(func=lambda message: message.text == "Скасувати")
def handle_cancel(message):
    user_id = str(message.from_user.id)
    if user_id in user_states:
        del user_states[user_id]
        _send_response(message.chat.id, "Дію скасовано.", reply_markup=main_markup)
    else:
        _send_response(message.chat.id, "Немає активної дії для скасування.", reply_markup=main_markup)

@bot.message_handler(commands=['settings'])
def handle_settings(message):
    _send_response(message.chat.id, "Оберіть опцію налаштувань:", reply_markup=settings_menu_markup)

@bot.message_handler(func=lambda message: message.text == "Налаштування")
def handle_settings_button(message):
    handle_settings(message)

@bot.message_handler(func=lambda message: message.text == "Змінити часовий пояс")
def handle_change_timezone_button(message):
    user_id = str(message.from_user.id)
    settings = load_user_data(user_id)
    settings_text = f"Ваш поточний часовий пояс: <b>{settings['timezone']}</b>.\n" \
                    "Щоб змінити часовий пояс, надішліть мені назву нового часового поясу (наприклад, 'Europe/London' або 'America/New_York')." \
                    "Ви можете знайти список доступних часових поясів, наприклад, на Wikipedia."
    _send_response(message.chat.id, settings_text, parse_mode="HTML", reply_markup=cancel_markup)
    user_states[user_id] = "waiting_for_timezone"
    bot.register_next_step_handler(message, set_new_timezone)

@bot.message_handler(func=lambda message: message.text == "Очистити чати")
def handle_clear_all_chats(message):
    markup = telebot.types.InlineKeyboardMarkup()
    markup.add(telebot.types.InlineKeyboardButton("Так, очистити всі чати", callback_data="clear_all_chats_confirm"))
    markup.add(telebot.types.InlineKeyboardButton("Ні, залишити", callback_data="cancel_action"))
    _send_response(message.chat.id, "Ви впевнені, що хочете очистити всі чати? Цю дію неможливо скасувати.", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "clear_all_chats_confirm")
def handle_clear_all_chats_confirm(call):
    user_id = str(call.from_user.id)
    delete_all_chats(user_id)
    bot.answer_callback_query(call.id, "Всі ваші чати очищено.")
    bot.edit_message_text("Всі ваші чати очищено.", call.message.chat.id, call.message.message_id, reply_markup=None)
    handle_start(call.message)

@bot.message_handler(func=lambda message: message.text == "Новий чат")
@bot.message_handler(commands=['new_chat'])
def handle_new_chat(message):
    user_id = str(message.from_user.id)
    chat_id = create_chat(user_id, "Новий чат")
    _send_response(message.chat.id, f"Створено новий чат. ID: <b>{chat_id}</b>. Почніть спілкування, і я автоматично назву чат.", parse_mode="HTML", reply_markup=main_markup)
    user_states[user_id] = {"current_chat_id": chat_id}

@bot.message_handler(func=lambda message: message.text == "Чати")
@bot.message_handler(commands=['chats'])
def handle_chats(message):
    show_chats_page(message, 0)

def show_chats_page(message, page):
    user_id = str(message.from_user.id)
    chats_per_page = 10
    total_chats = count_chats_by_user(user_id)
    chats = get_chats_by_user(user_id, limit=chats_per_page, offset=page * chats_per_page)
    
    if not chats:
        _send_response(message.chat.id, "У вас ще немає чатів.", reply_markup=main_markup)
        return

    markup = telebot.types.InlineKeyboardMarkup()
    for chat in chats:
        chat_id, _, name, _ = chat
        markup.add(telebot.types.InlineKeyboardButton(name, callback_data=f"show_chat_options_{chat_id}"))

    pagination_buttons = []
    if page > 0:
        pagination_buttons.append(telebot.types.InlineKeyboardButton("<< Попередня", callback_data=f"chats_page_{page-1}"))
    if (page + 1) * chats_per_page < total_chats:
        pagination_buttons.append(telebot.types.InlineKeyboardButton("Наступна >>", callback_data=f"chats_page_{page+1}"))
    if pagination_buttons:
        markup.row(*pagination_buttons)
    
    _send_response(message.chat.id, f"Ваші чати (сторінка {page + 1}):", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("chats_page_"))
def handle_chats_pagination(call):
    page = int(call.data.split('_')[2])
    bot.delete_message(call.message.chat.id, call.message.message_id)
    show_chats_page(call.message, page)

@bot.callback_query_handler(func=lambda call: call.data.startswith("show_chat_options_"))
def handle_chat_options(call):
    chat_id = int(call.data.split('_')[3])
    markup = telebot.types.InlineKeyboardMarkup()
    markup.add(telebot.types.InlineKeyboardButton("Вибрати чат", callback_data=f"select_chat_{chat_id}"))
    markup.add(telebot.types.InlineKeyboardButton("Перейменувати", callback_data=f"rename_chat_{chat_id}"))
    markup.add(telebot.types.InlineKeyboardButton("Видалити", callback_data=f"delete_chat_confirm_{chat_id}"))
    markup.add(telebot.types.InlineKeyboardButton("Назад", callback_data="back_to_chats"))
    
    bot.edit_message_text(f"Оберіть дію для чату ID: {chat_id}", call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("select_chat_"))
def handle_select_chat(call):
    user_id = str(call.from_user.id)
    chat_id = int(call.data.split('_')[2])
    user_states[user_id] = {"current_chat_id": chat_id}
    bot.answer_callback_query(call.id, f"Вибрано чат ID: {chat_id}")
    bot.edit_message_text(f"Ви вибрали чат ID: <b>{chat_id}</b>. Тепер всі ваші повідомлення будуть надсилатися в нього.", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=main_markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("rename_chat_"))
def handle_rename_chat(call):
    user_id = str(call.from_user.id)
    chat_id = int(call.data.split('_')[2])
    user_states[user_id] = {"state": "waiting_for_new_chat_name", "chat_id": chat_id}
    bot.answer_callback_query(call.id, "Введіть нове ім'я для чату.")
    bot.edit_message_text(f"Введіть нове ім'я для чату ID: <b>{chat_id}</b>:", call.message.chat.id, call.message.message_id, parse_mode="HTML")
    bot.register_next_step_handler(call.message, process_new_chat_name)

def process_new_chat_name(message):
    user_id = str(message.from_user.id)
    if user_id in user_states and user_states[user_id].get("state") == "waiting_for_new_chat_name":
        chat_id = user_states[user_id]["chat_id"]
        new_name = message.text
        update_chat_name(chat_id, new_name)
        _send_response(message.chat.id, f"Ім'я чату ID: <b>{chat_id}</b> успішно змінено на '<b>{new_name}</b>'.", parse_mode="HTML", reply_markup=main_markup)
        del user_states[user_id]
    else:
        _send_response(message.chat.id, "Вибачте, сталася помилка. Спробуйте ще раз.", reply_markup=main_markup)
        
@bot.callback_query_handler(func=lambda call: call.data.startswith("delete_chat_confirm_"))
def handle_delete_chat_confirm(call):
    chat_id = int(call.data.split('_')[3])
    markup = telebot.types.InlineKeyboardMarkup()
    markup.add(telebot.types.InlineKeyboardButton("Так, видалити", callback_data=f"delete_chat_{chat_id}"))
    markup.add(telebot.types.InlineKeyboardButton("Ні, залишити", callback_data="cancel_action"))
    bot.edit_message_text(f"Ви впевнені, що хочете видалити чат ID: <b>{chat_id}</b>? Цю дію неможливо скасувати.", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("delete_chat_"))
def handle_delete_chat(call):
    user_id = str(call.from_user.id)
    chat_id = int(call.data.split('_')[2])
    delete_chat(chat_id)
    
    current_chat_id = user_states.get(user_id, {}).get("current_chat_id")
    if current_chat_id == chat_id:
        user_states[user_id].pop("current_chat_id", None)
    
    bot.answer_callback_query(call.id, f"Чат ID: {chat_id} видалено.")
    bot.edit_message_text(f"Чат ID: <b>{chat_id}</b> успішно видалено.", call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=main_markup)

@bot.callback_query_handler(func=lambda call: call.data == "back_to_chats")
@bot.callback_query_handler(func=lambda call: call.data == "cancel_action")
def handle_cancel_callback(call):
    bot.delete_message(call.message.chat.id, call.message.message_id)
    show_chats_page(call.message, 0)
    bot.answer_callback_query(call.id, "Дію скасовано.")

@bot.message_handler(func=lambda message: message.text == "Назад до головного меню")
def handle_back_to_main_menu(message):
    _send_response(message.chat.id, "Повернення до головного меню.", reply_markup=main_markup)


@bot.message_handler(func=lambda message: message.text == "Завантажити інструменти (OpenAPI)")
def handle_upload_tools_button(message):
    _send_response(message.chat.id, "Будь ласка, надішліть файл специфікації OpenAPI (JSON або YAML).", reply_markup=cancel_markup)
    user_id = str(message.from_user.id)
    user_states[user_id] = "waiting_for_openapi_file"

@bot.message_handler(content_types=['document'], func=lambda message: str(message.from_user.id) in user_states and user_states[str(message.from_user.id)] == "waiting_for_openapi_file")
def handle_openapi_file_upload(message):
    user_id = str(message.from_user.id)
    file_name = message.document.file_name
    file_info = bot.get_file(message.document.file_id)
    downloaded_file = bot.download_file(file_info.file_path)
    content = downloaded_file.decode('utf-8', errors='ignore')

    try:
        spec = None
        if file_name.endswith('.json'):
            spec = json.loads(content)
        elif file_name.endswith('.yaml') or file_name.endswith('.yml'):
            try:
                spec = yaml.safe_load(content)
            except Exception:
                pass
        
        if spec and ('openapi' in spec or 'swagger' in spec):
             add_user_tool(user_id, file_name, content)
             _send_response(message.chat.id, f"Інструменти з файлу '{file_name}' успішно додано!", reply_markup=main_markup)
        else:
             _send_response(message.chat.id, "Файл не виглядає як валідна специфікація OpenAPI.", reply_markup=main_markup)

    except Exception as e:
        print(f"Error processing OpenAPI file: {e}")
        _send_response(message.chat.id, "Помилка при обробці файлу.", reply_markup=main_markup)
    
    if user_id in user_states:
        del user_states[user_id]

@bot.message_handler(func=lambda message: message.text == "Мої інструменти")
def handle_my_tools(message):
    show_user_tools_page(message, 0)

def show_user_tools_page(message, page):
    user_id = str(message.from_user.id)
    tools_per_page = 10
    all_tools = get_user_tools(user_id)
    total_tools = len(all_tools)
    
    start_idx = page * tools_per_page
    end_idx = start_idx + tools_per_page
    tools = all_tools[start_idx:end_idx]
    
    if not tools:
        _send_response(message.chat.id, "У вас ще немає завантажених інструментів.", reply_markup=settings_menu_markup)
        return

    markup = telebot.types.InlineKeyboardMarkup()
    for tool in tools:
        tool_id, spec_name, _ = tool
        markup.add(telebot.types.InlineKeyboardButton(spec_name, callback_data=f"show_tool_options_{tool_id}"))

    pagination_buttons = []
    if page > 0:
        pagination_buttons.append(telebot.types.InlineKeyboardButton("<< Попередня", callback_data=f"tools_page_{page-1}"))
    if end_idx < total_tools:
        pagination_buttons.append(telebot.types.InlineKeyboardButton("Наступна >>", callback_data=f"tools_page_{page+1}"))
    if pagination_buttons:
        markup.row(*pagination_buttons)
    
    _send_response(message.chat.id, f"Ваші інструменти (сторінка {page + 1}):", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("tools_page_"))
def handle_user_tools_pagination(call):
    page = int(call.data.split('_')[2])
    bot.delete_message(call.message.chat.id, call.message.message_id)
    show_user_tools_page(call.message, page)

@bot.callback_query_handler(func=lambda call: call.data.startswith("show_tool_options_"))
def handle_tool_options(call):
    tool_id = int(call.data.split('_')[3])
    markup = telebot.types.InlineKeyboardMarkup()
    markup.add(telebot.types.InlineKeyboardButton("Видалити", callback_data=f"delete_tool_confirm_{tool_id}"))
    markup.add(telebot.types.InlineKeyboardButton("Назад", callback_data="back_to_tools"))
    
    bot.edit_message_text(f"Оберіть дію для інструменту ID: {tool_id}", call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("delete_tool_confirm_"))
def handle_delete_tool_confirm(call):
    tool_id = int(call.data.split('_')[3])
    markup = telebot.types.InlineKeyboardMarkup()
    markup.add(telebot.types.InlineKeyboardButton("Так, видалити", callback_data=f"delete_tool_{tool_id}"))
    markup.add(telebot.types.InlineKeyboardButton("Ні, залишити", callback_data="back_to_tools"))
    bot.edit_message_text(f"Ви впевнені, що хочете видалити цей інструмент? Цю дію неможливо скасувати.", call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("delete_tool_"))
def handle_delete_tool(call):
    tool_id = int(call.data.split('_')[2])
    delete_user_tool(tool_id)
    bot.answer_callback_query(call.id, "Інструмент видалено.")
    bot.edit_message_text("Інструмент успішно видалено.", call.message.chat.id, call.message.message_id, reply_markup=None)
    show_user_tools_page(call.message, 0)

@bot.callback_query_handler(func=lambda call: call.data == "back_to_tools")
def handle_back_to_tools(call):
    bot.delete_message(call.message.chat.id, call.message.message_id)
    show_user_tools_page(call.message, 0)


def execute_openapi_req(spec, operation_name, arguments_json):
    try:
        arguments = json.loads(arguments_json)
    except json.JSONDecodeError:
        return f"Error: Arguments must be valid JSON. Received: {arguments_json}"

    target_path = None
    target_method = None
    operation_spec = None
    
    paths = spec.get('paths', {})
    for path, methods in paths.items():
        for method, op in methods.items():
            if method.lower() not in ['get', 'post', 'put', 'delete', 'patch']:
                continue
            if op.get('operationId') == operation_name:
                target_path = path
                target_method = method.lower()
                operation_spec = op
                break
        if target_path:
            break
    
    if not target_path:
        return f"Error: Operation '{operation_name}' not found in OpenAPI spec."

    base_url = "/"
    if 'servers' in spec and spec['servers']:
        best_server = spec['servers'][0]
        base_url = best_server.get('url', "/")
    
    # If base_url is still just a path, or not absolute, try Swagger 2.0 attributes
    if not base_url.startswith('http'):
        host = spec.get('host')
        base_path = spec.get('basePath', '')
        schemes = spec.get('schemes', ['https'])
        scheme = schemes[0] if schemes else 'https'
        
        if host:
             base_url = f"{scheme}://{host}{base_path}"
        elif base_url == "/" and base_path:
             # Fallback if only basePath is present, though we still need a host...
             # But if we have a relative URL in servers, we technically can't execute without a host.
             # However, some specs might assume a host. For now, we rely on 'host' field.
             pass

    if not base_url.startswith('http'):
        return f"Error: Base URL must be absolute (starting with http/https). Found: {base_url}. Please ensure the OpenAPI spec includes 'servers' (OpenAPI 3) or 'host' (Swagger 2) information."

    final_path = target_path
    query_params = {}
    headers = {}
    path_keys = set()
    
    parameters_def = operation_spec.get('parameters', [])
    
    for param in parameters_def:
        p_name = param.get('name')
        p_in = param.get('in')
        if p_name in arguments:
            if p_in == 'path':
                final_path = final_path.replace(f"{{{p_name}}}", str(arguments[p_name]))
                path_keys.add(p_name)
            elif p_in == 'query':
                query_params[p_name] = arguments[p_name]
            elif p_in == 'header':
                headers[p_name] = str(arguments[p_name])
    
    for arg_name, arg_val in arguments.items():
        if f"{{{arg_name}}}" in final_path:
             final_path = final_path.replace(f"{{{arg_name}}}", str(arg_val))
             path_keys.add(arg_name)

    body_data = {k: v for k, v in arguments.items() 
                 if k not in query_params and k not in headers and k not in path_keys}
    
    if not body_data and target_method in ['get', 'delete']:
        body_data = None
        
    full_url = base_url.rstrip('/') + '/' + final_path.lstrip('/')
    
    try:
        response = requests.request(
            method=target_method,
            url=full_url,
            params=query_params,
            headers=headers,
            json=body_data,
            timeout=15
        )
        return f"Status: {response.status_code}\nResponse: {response.text[:2000]}"
    except Exception as e:
        return f"Error executing request: {str(e)}"

def handle_tool_call(func_name, args, message, user_id, current_chat_id):
    if func_name == 'open_urls':
        urls = args.get('urls', [])
        if not urls:
            return "Error: No URLs provided."
        content_res = ""
        for url in urls:
            c = fetch_webpage_content(url)
            content_res += f"\n\n--- Content of {url} ---\n{c[:3000]}\n" 
        return content_res

    elif func_name == 'report_issue':
        text = args.get('issue_text')
        if text:
            try:
                bot.send_message(DEV_CHAT_ID, f"Report from {user_id}: {text}", message_thread_id=TOPIC_ID_ISSUES)
                return "Success: Issue reported to developers."
            except Exception as e:
                return f"Error: Failed to report issue: {e}"
        return "Error: No issue text provided."

    elif func_name == 'send_feedback':
        text = args.get('feedback_text')
        if text:
            try:
                bot.send_message(DEV_CHAT_ID, f"Feedback from {user_id}: {text}", message_thread_id=TOPIC_ID_FEEDBACK)
                return "Success: Feedback sent to developers."
            except Exception as e:
                return f"Error: Failed to send feedback: {e}"
        return "Error: No feedback text provided."
    
    elif func_name == 'gen_qr':
        data_list = args.get('data_list', [])
        if data_list:
            try:
                files = generate_qr_code_base64(data_list)
                media_group = []
                for i, base64_qr in enumerate(files):
                    if base64_qr:
                        photo_bytes = base64.b64decode(base64_qr)
                        bio = io.BytesIO(photo_bytes)
                        bio.name = f'qr_code_{i}.png'
                        media_group.append(telebot.types.InputMediaPhoto(bio, caption=f"QR: {data_list[i]}"))
                
                if media_group:
                    bot.send_media_group(message.chat.id, media_group)
                    return f"Success: {len(media_group)} QR codes generated and sent to user."
                return "Error: Failed to generate QR codes."
            except Exception as e:
                return f"Error: {e}"
        return "Error: No data provided for QR code."

    elif func_name == 'create_files':
        files = args.get('files', [])
        if files:
            try:
                info = create_and_send_files(message.chat.id, files) 
                return f"Success: Files processed and sent to user. Info: {info}"
            except Exception as e:
                return f"Error: {e}"
        return "Error: No files provided."

    elif func_name == 'call_user_tool':
        t_name = args.get('tool_name')
        t_args = args.get('arguments')
        
        user_tools = get_user_tools(user_id)
        if not user_tools:
            return "Error: User has no uploaded tools."
        
        found_tool = False
        tool_res = ""
        for tool in user_tools:
            try:
                spec_content_str = tool[2]
                if tool[1].endswith('.json'):
                    spec = json.loads(spec_content_str)
                else:
                    spec = yaml.safe_load(spec_content_str)
                
                result = execute_openapi_req(spec, t_name, t_args)
                if "not found in OpenAPI spec" not in result:
                    found_tool = True
                    tool_res = result
                    break 
            except Exception as e:
                print(f"Error checking tool {tool[1]}: {e}")
        
        if not found_tool:
            return f"Error: Operation '{t_name}' not found in any of your uploaded OpenAPI tools."
        return tool_res

    return "Error: Unknown tool."

@bot.message_handler(func=lambda message: True, content_types=['text', 'photo', 'video', 'audio', 'document', 'location', 'contact'])
def message_handler(message):
    user_id = str(message.from_user.id)
    
    if message.chat.type in ['group', 'supergroup']:
        me = bot.get_me()
        bot_username = f"@{me.username}"

        if message.content_type == 'text':
            if message.text.startswith(bot_username):
                message.text = message.text[len(bot_username):].strip()
                if not message.text:
                    _send_response(message.chat.id, "Чим я можу вам допомогти?", reply_markup=main_markup)
                    return
            elif not message.text.startswith('/'):
                return
            elif message.text.startswith('/') and bot_username not in message.text and '@' in message.text:
                return
    
    if user_id in user_states and "state" in user_states[user_id]:
        if user_states[user_id].get("state") == "waiting_for_new_chat_name":
            return
    
    if user_states.get(user_id) == "waiting_for_openapi_file":
         return

    settings = load_user_data(user_id)
    
    user_chats = get_chats_by_user(user_id)
    
    if not user_chats:
        chat_id = create_chat(user_id, "Новий чат")
        user_states[user_id] = {"current_chat_id": chat_id}
    elif user_id not in user_states or "current_chat_id" not in user_states[user_id]:
        last_chat = user_chats[0]
        user_states[user_id] = {"current_chat_id": last_chat[0]}

    current_chat_id = user_states[user_id]["current_chat_id"]
    
    dialog_context = []
    messages = get_chat_messages(current_chat_id)
    if messages:
        for role, parts in messages:
            try:
                dialog_context.append({"role": role, "parts": json.loads(parts)})
            except json.JSONDecodeError:
                pass

    user_full_name = message.from_user.full_name
    user_username = message.from_user.username if message.from_user.username else "Не вказано"
    user_telegram_id = message.from_user.id
    
    bot.send_chat_action(message.chat.id, 'typing')

    current_user_message_parts = []
    
    try:
        if message.content_type == 'text':
            user_input = message.text
            if user_input.lower() == "скасувати" or user_input.lower() == "/cancel":
                handle_cancel(message)
                return
            current_user_message_parts.append({"text": user_input})
        elif message.content_type == 'photo':
            bot.send_chat_action(message.chat.id, 'upload_photo')
            file_id = message.photo[-1].file_id
            file_info = bot.get_file(file_id)
            downloaded_file = bot.download_file(file_info.file_path)

            base64_image = base64.b64encode(downloaded_file).decode('utf-8')
            caption_text = message.caption if message.caption else "Користувач надіслав зображення."
            current_user_message_parts.append({"text": caption_text})
            current_user_message_parts.append({"inlineData": {"mimeType": "image/jpeg", "data": base64_image}})
        elif message.content_type == 'video':
            _send_response(message.chat.id, "Дякую за відео! На жаль, я не можу безпосередньо аналізувати відеофайли.", reply_markup=main_markup)
            add_message_to_chat(current_chat_id, "user", json.dumps([{"text": "Користувач надіслав відео."}]))
            return
        elif message.content_type == 'audio':
            _send_response(message.chat.id, "Дякую за аудіо! На жаль, я не можу безпосередньо обробляти аудіовміст.", reply_markup=main_markup)
            add_message_to_chat(current_chat_id, "user", json.dumps([{"text": "Користувач надіслав аудіо."}]))
            return
        elif message.content_type == 'document':
            file_name = message.document.file_name
            file_extension = file_name.split('.')[-1].lower()

            if file_extension in ALLOWED_EXTENSIONS:
                try:
                    file_info = bot.get_file(message.document.file_id)
                    downloaded_file = bot.download_file(file_info.file_path)
                    file_content = downloaded_file.decode('utf-8', errors='ignore')

                    caption_text = message.caption if message.caption else f"Користувач надіслав файл '{file_name}'."
                    current_user_message_parts.append({"text": f"{caption_text}\n\nВміст файлу '{file_name}':\n\n<pre>{file_content}</pre>"})
                    
                    _send_response(message.chat.id, f"Дякую, я отримав файл '{file_name}' і передав його вміст для аналізу. Чекайте на відповідь...", reply_markup=main_markup)
                    
                except Exception as e:
                    print(f"Error processing document: {e}")
                    _send_response(message.chat.id, "Помилка при обробці файлу.", reply_markup=main_markup)
                    return
            else:
                _send_response(message.chat.id, "Я не можу обробляти файли з таким розширенням.", reply_markup=main_markup)
                return
        elif message.content_type == 'location':
            lat = message.location.latitude
            lon = message.location.longitude
            current_user_message_parts.append({"text": f"Користувач надіслав геолокацію: {lat}, {lon}."})
            _send_response(message.chat.id, f"Отримано геолокацію.", reply_markup=main_markup)
        elif message.content_type == 'contact':
            phone = message.contact.phone_number
            first_name = message.contact.first_name
            current_user_message_parts.append({"text": f"Користувач надіслав контакт: {first_name}, {phone}."})
            _send_response(message.chat.id, f"Отримано контакт.", reply_markup=main_markup)
        else:
            _send_response(message.chat.id, "Я не можу це обробити.", reply_markup=main_markup)
            return

        if not current_user_message_parts:
            return

        add_message_to_chat(current_chat_id, "user", json.dumps(current_user_message_parts))
        dialog_context.append({"role": "user", "parts": current_user_message_parts})
        
        user_tools = get_user_tools(user_id)
        user_tools_info = ""
        if user_tools:
            user_tools_info = "\nДоступні ваші OpenAPI інструменти (використовуйте call_user_tool для них):\n"
            for t in user_tools:
                user_tools_info += f"- {t[1]}\n"

        system_instruction_text = f"""
Ти - ШІ помічник під назвою CraftAI (модель "CraftAI 3 Flash").
Твоє головне завдання - надавати корисну та точну інформацію на запити користувачів.
Завжди звертайся до користувача, використовуючи його ім'я, якщо воно доступне.
Твоя природна мова - українська.

Поточний час (у часовому поясі користувача {settings['timezone']}): {datetime.datetime.now(pytz.timezone(settings['timezone'])).strftime("%Y-%m-%d %H:%M:%S %Z%z")}.

У тебе є доступ до наступних інструментів:
- open_urls: для читання вмісту веб-сторінок.
- report_issue: повідомити про проблему.
- send_feedback: надіслати відгук.
- gen_qr: згенерувати QR-код.
- create_files: створити файли.
- call_user_tool: викликати ваші OpenAPI інструменти.
{user_tools_info}

Війди в роль і використовуй ці інструменти, коли це необхідно.

ВАЖЛИВО: Для форматування відповідей використовуй MarkdownV2 (Telegram).

{get_craftai_knowledge()}

Користувач: {user_full_name} (@{user_username}, ID: {user_telegram_id})
"""
        headers = {'Content-Type': 'application/json'}
        tools_payload = [{"function_declarations": GEMINI_TOOLS}] if GEMINI_TOOLS else []

        iteration = 0
        max_iterations = 6
        final_message_to_user = ""

        while iteration < max_iterations:
            iteration += 1
            data = {
                "system_instruction": {"parts": [{"text": system_instruction_text}]},
                "contents": dialog_context[-12:], 
                "tools": tools_payload
            }

            response = requests.post(GEMINI_API_URL, headers=headers, params={'key': GEMINI_API_KEY}, data=json.dumps(data), timeout=30)
            response.raise_for_status()
            result = response.json()

            candidates = result.get('candidates', [])
            if not candidates:
                break
            
            content = candidates[0].get('content', {})
            parts = content.get('parts', [])
            if not parts:
                break
            
            # Save model parts
            add_message_to_chat(current_chat_id, "model", json.dumps(parts))
            dialog_context.append({"role": "model", "parts": parts})
            
            has_function_calls = False
            tool_responses_parts = []
            
            for part in parts:
                if 'text' in part:
                    final_message_to_user += part['text']
                
                if 'functionCall' in part:
                    has_function_calls = True
                    fc = part['functionCall']
                    f_name = fc.get('name')
                    f_args = fc.get('args', {})
                    
                    print(f"DEBUG: Executing tool {f_name} for user {user_id}")
                    f_res = handle_tool_call(f_name, f_args, message, user_id, current_chat_id)
                    
                    tool_responses_parts.append({
                        "functionResponse": {
                            "name": f_name,
                            "response": { "name": f_name, "content": f_res }
                        }
                    })
            
            if has_function_calls:
                add_message_to_chat(current_chat_id, "function", json.dumps(tool_responses_parts))
                dialog_context.append({"role": "function", "parts": tool_responses_parts})
                bot.send_chat_action(message.chat.id, 'typing')
            else:
                break

        if not final_message_to_user:
             final_message_to_user = "..."

        _send_response(message.chat.id, final_message_to_user, parse_mode="MarkdownV2", reply_markup=main_markup)

    except requests.exceptions.RequestException as e:
        print(f"Network error: {e}")
        _send_error_response(message.chat.id, "Вибачте, проблема з мережею.", reply_markup=main_markup)

    except Exception as e:
        print(f"Error: {e}")
        _send_error_response(message.chat.id, "Вибачте, сталася помилка.", reply_markup=main_markup)

if __name__ == '__main__':
    init_db()
    set_bot_commands()
    bot.infinity_polling()