import logging
import sqlite3
from datetime import date, datetime
import telebot
from telebot import types
import requests
from bs4 import BeautifulSoup
import time
import os

from dotenv import load_dotenv

load_dotenv()

# --- Налаштування логування та змінних ---
SUPERLOGGING = False
TOKEN = os.getenv("WORDLE_BOT_TOKEN")
# Список адміністраторів (Telegram User ID)
ADMIN_IDS = [int(id_str.strip()) for id_str in os.getenv("WORDLE_ADMIN_IDS", "5692636917").split(",") if id_str.strip()]

bot = telebot.TeleBot(TOKEN, parse_mode="HTML")

if SUPERLOGGING:
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
else:
    logging.basicConfig(level=logging.WARNING, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

logger = logging.getLogger(__name__)

# --- Тексти для різних мов ---
MESSAGES = {
    'uk': {
        'lang_name': "Українська",
        'start_message': "Привіт! Я — бот, який допомагає знайти відповідь на Wordle. Щоб дізнатися, як мною користуватися, надішліть команду /help.",
        'help_text': (
            "<b>Команди, які я розумію:</b>\n"
            "  •  <b>/wordle</b>: отримати сьогоднішню відповідь на Wordle.\n"
            "  •  <b>/history</b> dd.MM.yyyy: отримати відповідь на Wordle за конкретну дату.\n"
            "  •  <b>/settings</b>: відкрити налаштування бота.\n"
            "  •  <b>/start</b>: вітання.\n"
            "  •  <b>/help</b>: показати це повідомлення."
        ),
        'wordle_answer': "Сьогоднішня відповідь на <b>Wordle</b>: <b>{word}</b>",
        'history_answer': "Відповідь на <b>Wordle</b> за {date}: <b>{word}</b>",
        'history_not_found': "На жаль, у мене немає інформації про відповідь за {date}.",
        'invalid_format': "Неправильний формат команди. Використовуйте: <code>/history dd.MM.yyyy</code>",
        'error_fetching': "Не вдалося отримати слово. Спробуйте пізніше.",
        'not_found_index': "Не вдалося знайти слово. Можливо, структура сайту змінилася.",
        'db_exists': "Слово на {date} вже є в БД.",
        'settings_title': "Налаштування",
        'settings_lang_button': "Мова ({lang_name})",
        'settings_lang_menu': "Виберіть мову:",
        'lang_changed_to': "Мову бота змінено на <b>Українську</b>.",
        'invalid_answer_format': "Неправильний формат команди /answer. Використовуйте: <code>/answer wordle</code>",
        'fetch_started': "⏳ Оновлення даних Wordle...",
        'fetch_success': "✅ Дані успішно оновлено! Сьогоднішнє слово: <b>{word}</b>",
        'fetch_already_exists': "ℹ️ Дані вже актуальні. Слово на сьогодні: <b>{word}</b>",
        'access_denied': "❌ У вас немає доступу до цієї команди."
    },
    'en': {
        'lang_name': "English",
        'start_message': "Hello! I am a bot that helps you find the answer to Wordle. To learn how to use me, send the /help command.",
        'help_text': (
            "<b>Commands I understand:</b>\n"
            "  •  <b>/wordle</b>: get today's Wordle answer.\n"
            "  •  <b>/history</b> dd.MM.yyyy: get the Wordle answer for a specific date.\n"
            "  •  <b>/settings</b>: open bot settings.\n"
            "  •  <b>/start</b>: greeting.\n"
            "  •  <b>/help</b>: show this message."
        ),
        'wordle_answer': "Today's <b>Wordle</b> answer: <b>{word}</b>",
        'history_answer': "The <b>Wordle</b> answer for {date}: <b>{word}</b>",
        'history_not_found': "Unfortunately, I don't have information about the answer for {date}.",
        'invalid_format': "Invalid command format. Use: <code>/history dd.MM.yyyy</code>",
        'error_fetching': "Failed to get the word. Please try again later.",
        'not_found_index': "Failed to find the word. The website's structure might have changed.",
        'db_exists': "The word for {date} is already in the database.",
        'settings_title': "Settings",
        'settings_lang_button': "Language ({lang_name})",
        'settings_lang_menu': "Select language:",
        'lang_changed_to': "Bot language has been changed to <b>English</b>.",
        'invalid_answer_format': "Invalid /answer command format. Use: <code>/answer wordle</code>",
        'fetch_started': "⏳ Updating Wordle data...",
        'fetch_success': "✅ Data successfully updated! Today's word: <b>{word}</b>",
        'fetch_already_exists': "ℹ️ Data is already up to date. Today's word: <b>{word}</b>",
        'access_denied': "❌ You don't have access to this command."
    }
}

# --- Функції для роботи з БД ---
def init_db():
    """Створює таблиці у базі даних, якщо вони не існують."""
    with sqlite3.connect('wordle_history.db') as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS wordle_answers (
                id INTEGER PRIMARY KEY,
                word TEXT NOT NULL,
                date TEXT NOT NULL UNIQUE
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS user_settings (
                user_id INTEGER PRIMARY KEY,
                language TEXT DEFAULT 'en'
            )
        ''')
        conn.commit()

def get_user_language(user_id):
    """Отримує мову користувача з БД. Якщо користувача немає, створює запис."""
    with sqlite3.connect('wordle_history.db') as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT language FROM user_settings WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        if result:
            return result[0]
        else:
            cursor.execute("INSERT INTO user_settings (user_id) VALUES (?)", (user_id,))
            conn.commit()
            return 'en'

def set_user_language(user_id, lang):
    """Оновлює мову користувача в БД."""
    with sqlite3.connect('wordle_history.db') as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE user_settings SET language = ? WHERE user_id = ?", (lang, user_id))
        conn.commit()

def save_word(word, current_date):
    """Зберігає слово у базу даних."""
    with sqlite3.connect('wordle_history.db') as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO wordle_answers (word, date) VALUES (?, ?)", (word, current_date))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

def get_word_by_date(query_date):
    """Отримує слово за конкретною датою."""
    with sqlite3.connect('wordle_history.db') as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT word FROM wordle_answers WHERE date = ?", (query_date,))
        result = cursor.fetchone()
        return result[0] if result else None

# --- Отримання слова Wordle ---
def fetch_word(lang, force=False):
    """Отримання слова з сайту та його збереження."""
    url = "https://www.tomsguide.com/news/what-is-todays-wordle-answer"
    today_str = date.today().strftime("%d.%m.%Y")

    if not force and get_word_by_date(today_str):
        return get_word_by_date(today_str)

    try:
        response = requests.get(url)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        word_element = soup.find_all("strong")[6]
        
        word = word_element.text.strip().upper().replace(".", "")
        
        if force:
            with sqlite3.connect('wordle_history.db') as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM wordle_answers WHERE date = ?", (today_str,))
                conn.commit()
        
        save_word(word, today_str)
        return word
    except (requests.exceptions.RequestException, IndexError) as e:
        logger.error(f"Помилка при отриманні слова: {e}")
        if isinstance(e, requests.exceptions.RequestException):
            return MESSAGES[lang]['error_fetching']
        return MESSAGES[lang]['not_found_index']

# --- Внутрішні обробники ---
def handle_wordle_answer(message: types.Message):
    """Обробляє логіку Wordle для /wordle та /answer wordle."""
    lang = get_user_language(message.from_user.id)
    word = fetch_word(lang)
    bot.send_message(message.chat.id, MESSAGES[lang]['wordle_answer'].format(word=word))

# --- Обробка команд ---
@bot.message_handler(commands=['start'])
def command_start_handler(message: types.Message):
    lang = get_user_language(message.from_user.id)
    bot.send_message(message.chat.id, MESSAGES[lang]['start_message'])

@bot.message_handler(commands=['help'])
def command_help_handler(message: types.Message):
    lang = get_user_language(message.from_user.id)
    bot.send_message(message.chat.id, MESSAGES[lang]['help_text'])

@bot.message_handler(commands=['wordle'])
def command_wordle_only_handler(message: types.Message):
    parts = message.text.split()
    if len(parts) > 1 and parts[1].lower() == 'fetch':
        user_id = message.from_user.id
        lang = get_user_language(user_id)
        if user_id not in ADMIN_IDS:
            bot.send_message(message.chat.id, MESSAGES[lang]['access_denied'])
            return
        status_msg = bot.send_message(message.chat.id, MESSAGES[lang]['fetch_started'])
        word = fetch_word(lang, force=True)
        if word in [MESSAGES[lang]['error_fetching'], MESSAGES[lang]['not_found_index']]:
            bot.edit_message_text(chat_id=message.chat.id, message_id=status_msg.message_id, text=word)
        else:
            bot.edit_message_text(chat_id=message.chat.id, message_id=status_msg.message_id, text=MESSAGES[lang]['fetch_success'].format(word=word))
    else:
        handle_wordle_answer(message)

@bot.message_handler(commands=['answer'])
def command_answer_handler(message: types.Message):
    parts = message.text.split(maxsplit=2)
    lang = get_user_language(message.from_user.id)
    if len(parts) < 2 or parts[1].lower() == 'wordle':
        handle_wordle_answer(message)
    else:
        bot.send_message(message.chat.id, MESSAGES[lang]['invalid_answer_format'])

@bot.message_handler(commands=['history'])
def command_history_handler(message: types.Message):
    lang = get_user_language(message.from_user.id)
    try:
        query_date_str = message.text.split(maxsplit=1)[1]
        datetime.strptime(query_date_str, "%d.%m.%Y")
        word = get_word_by_date(query_date_str)
        if word:
            bot.send_message(message.chat.id, MESSAGES[lang]['history_answer'].format(date=query_date_str, word=word))
        else:
            bot.send_message(message.chat.id, MESSAGES[lang]['history_not_found'].format(date=query_date_str))
    except (IndexError, ValueError):
        bot.send_message(message.chat.id, MESSAGES[lang]['invalid_format'])
        
@bot.message_handler(commands=['settings'])
def settings_handler(message: types.Message):
    user_id = message.from_user.id
    lang = get_user_language(user_id)
    markup = types.InlineKeyboardMarkup()
    lang_button_text = MESSAGES[lang]['settings_lang_button'].format(lang_name=MESSAGES[lang]['lang_name'])
    lang_button = types.InlineKeyboardButton(text=lang_button_text, callback_data='open_lang_settings')
    markup.add(lang_button)
    bot.send_message(message.chat.id, MESSAGES[lang]['settings_title'], reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == 'open_lang_settings')
def open_lang_settings_handler(call: types.CallbackQuery):
    user_id = call.from_user.id
    current_lang = get_user_language(user_id)
    markup = types.InlineKeyboardMarkup()
    uk_button = types.InlineKeyboardButton(text="Українська", callback_data='set_lang_uk')
    en_button = types.InlineKeyboardButton(text="English", callback_data='set_lang_en')
    markup.add(uk_button, en_button)
    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=MESSAGES[current_lang]['settings_lang_menu'], reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('set_lang_'))
def set_lang_handler(call: types.CallbackQuery):
    user_id = call.from_user.id
    new_lang = call.data.split('_')[2]
    set_user_language(user_id, new_lang)
    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=MESSAGES[new_lang]['lang_changed_to'])
    time.sleep(1)
    lang = get_user_language(user_id)
    markup = types.InlineKeyboardMarkup()
    lang_button_text = MESSAGES[lang]['settings_lang_button'].format(lang_name=MESSAGES[lang]['lang_name'])
    lang_button = types.InlineKeyboardButton(text=lang_button_text, callback_data='open_lang_settings')
    markup.add(lang_button)
    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=MESSAGES[lang]['settings_title'], reply_markup=markup)

# --- Запуск бота ---
def main():
    init_db()
    try:
        bot.infinity_polling()
    except Exception as e:
        logger.critical(f"Критична помилка під час поллінгу: {e}", exc_info=True)

if __name__ == "__main__":
    main()