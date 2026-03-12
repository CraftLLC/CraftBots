# Імпорт бібліотек
try:
    import telebot
    from telebot import types
except ImportError:
    import os
    print("Встановлення pyTelegramBotAPI...")
    os.system("pip install pyTelegramBotAPI")
    import telebot
    from telebot import types
import sqlite3
import threading
import os
import sys
from datetime import datetime
import re
from dotenv import load_dotenv

load_dotenv()

# Токен бота
TOKEN = os.getenv("CRAFTMAIL_BOT_TOKEN")
bot = telebot.TeleBot(TOKEN)

# --- Функції для роботи з базою даних ---
def create_tables():
    """Створює всі необхідні таблиці в базі даних."""
    conn = sqlite3.connect('craftmail.db')
    c = conn.cursor()
    # Створення таблиць
    c.execute('''CREATE TABLE IF NOT EXISTS authorized_users (chat_id INTEGER PRIMARY KEY)''')
    c.execute('''CREATE TABLE IF NOT EXISTS work_users (chat_id INTEGER PRIMARY KEY)''')
    c.execute('''CREATE TABLE IF NOT EXISTS requests (id INTEGER PRIMARY KEY AUTOINCREMENT, sender_id INTEGER, message_id INTEGER, message_text TEXT, sender_name TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS feedbacks (id INTEGER PRIMARY KEY AUTOINCREMENT, sender_id INTEGER, message_id INTEGER, message_text TEXT, sender_name TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS notifications (id INTEGER PRIMARY KEY AUTOINCREMENT, sender_id INTEGER, message_id INTEGER, message_text TEXT, sender_name TEXT, media_type TEXT, media_file_id TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS mails (id INTEGER PRIMARY KEY AUTOINCREMENT, sender_id INTEGER, sender_name TEXT, recipient_id INTEGER, recipient_username TEXT, subject TEXT, message_text TEXT, sent_at TEXT, received_at TEXT)''')
    conn.commit()
    conn.close()

def add_data(table_name, data_tuple):
    """Універсальна функція для додавання даних в таблиці."""
    conn = sqlite3.connect('craftmail.db')
    c = conn.cursor()
    placeholders = ', '.join(['?'] * len(data_tuple))
    if table_name in ['authorized_users', 'work_users']:
        c.execute(f'INSERT OR IGNORE INTO {table_name} VALUES ({placeholders})', data_tuple)
    elif table_name == 'requests':
        c.execute(f'INSERT INTO {table_name} (sender_id, message_id, message_text, sender_name) VALUES ({placeholders})', data_tuple)
    elif table_name == 'feedbacks':
        c.execute(f'INSERT INTO {table_name} (sender_id, message_id, message_text, sender_name) VALUES ({placeholders})', data_tuple)
    elif table_name == 'notifications':
        c.execute(f'INSERT INTO {table_name} (sender_id, message_id, message_text, sender_name, media_type, media_file_id) VALUES ({placeholders})', data_tuple)
    elif table_name == 'mails':
        c.execute(f'INSERT INTO {table_name} (sender_id, sender_name, recipient_id, recipient_username, subject, message_text, sent_at, received_at) VALUES ({placeholders})', data_tuple)
    conn.commit()
    conn.close()

def get_users_from_table(table_name):
    """Отримує список ID користувачів з вказаної таблиці."""
    conn = sqlite3.connect('craftmail.db')
    c = conn.cursor()
    c.execute(f'SELECT chat_id FROM {table_name}')
    users = c.fetchall()
    conn.close()
    return {user[0] for user in users}

def get_mails_for_user(user_id):
    """Отримує всі отримані листи для заданого користувача."""
    conn = sqlite3.connect('craftmail.db')
    c = conn.cursor()
    c.execute('SELECT * FROM mails WHERE recipient_id = ? ORDER BY sent_at DESC', (user_id,))
    mails = c.fetchall()
    conn.close()
    return mails

# Створення таблиць у базі даних при старті
create_tables()
authorized_chat_ids = get_users_from_table('authorized_users')
work_chat_ids = get_users_from_table('work_users')

# Глобальний словник для зберігання стану надсилання листа
user_mail_states = {}

# --- Допоміжні функції інтерфейсу ---
def main_menu_buttons(message, chat_id, text):
    """Формує та надсилає кнопки головного меню залежно від типу користувача."""
    if message.chat.type != "private": return

    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    if chat_id not in work_chat_ids:
        markup.add(types.KeyboardButton("📦Надіслати запит на замовлення📦"),
                   types.KeyboardButton("🔄Перезапустити бота🔄"),
                   types.KeyboardButton("❔Відгук❔"),
                   types.KeyboardButton("✉️Надіслати лист✉️"))
    else:
        markup.add(types.KeyboardButton("🔔Надіслати сповіщення🔔"),
                   types.KeyboardButton("🔄Перезапустити бота🔄"),
                   types.KeyboardButton("🔔Надіслати сповіщення одному користувачу🔔"),
                   types.KeyboardButton("✉️Надіслати лист✉️"))
    bot.send_message(chat_id, text, reply_markup=markup)

def send_cancel_markup(chat_id, text):
    """Надсилає повідомлення з кнопкою скасування."""
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton("✖️Скасувати✖️"))
    return bot.send_message(chat_id, text, reply_markup=markup)

def check_and_cancel_action(message, state_dict=None, success_message="Дію скасовано."):
    """Перевіряє чи потрібно скасувати дію та виконує скасування."""
    user_id = message.chat.id
    if message.text in ["✖️Скасувати✖️", "/cancel"]:
        if state_dict and user_id in state_dict:
            del state_dict[user_id]
        bot.clear_step_handler_by_chat_id(user_id)
        main_menu_buttons(message, user_id, success_message)
        return True
    return False

# --- Обробники команд ---
@bot.message_handler(commands=['start'])
def start(message):
    """Обробляє команду /start."""
    if message.chat.type != "private": return

    start_param = message.text.split(' ')[1] if len(message.text.split(' ')) > 1 else ''
    if start_param == "privacy":
        privacy(message)
        return

    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(types.InlineKeyboardButton("Відгуки", url="https://t.me/CraftMailFeedbacks"),
               types.InlineKeyboardButton("Контакти", url="https://t.me/CraftMailBot/Contacts"))
    main_menu_buttons(message, message.chat.id, "Привіт, це CraftMail. Бот не призначений для тих, хто просто запустив бота.")
    bot.send_message(message.chat.id, "Ось деякі потрібні посилання:", reply_markup=markup)

@bot.message_handler(commands=['help'])
def help_command(message):
    """Обробляє команду /help."""
    if message.chat.type != "private": return
    bot.send_message(message.chat.id, """**Допомога по CraftMail:**

Це CraftMail, бот для розваг під виглядом пошти (фізичної, як Нова Пошта).
Також бота не зможуть використовувати люди, яким не надано це право.

**Доступні можливості для звичайних користувачів:**
1.  **Надіслати запит на замовлення:** Користувач може надіслати запит на замовлення. Власники бота зможуть прийняти запит або відхилити його.
2.  **Надіслати відгук:** Користувачі можуть надіслати відгук про бота.
3.  **Перезапустити бота:** Перезапускає поточну сесію бота для користувача.
4.  **Надіслати лист:** Надсилати листи іншим користувачам бота.
5.  **Переглянути листи:** Переглядати отримані листи.
6.  **Скасувати будь-яку поточну дію** за допомогою команди /cancel або кнопки "✖️Скасувати✖️".

**Доступні можливості для адмінів (work_users):**
1.  **Надіслати сповіщення:** Надсилати загальні сповіщення всім авторизованим користувачам.
2.  **Надіслати сповіщення одному користувачу:** Надсилати приватні повідомлення за Telegram ID.
3.  **Перезапустити бота:** Перезапускає поточну сесію бота.
4.  **Надіслати лист:** Надсилати листи іншим користувачам бота.
5.  **Переглянути листи:** Переглядати отримані листи.
6.  **Скасувати будь-яку поточну дію** за допомогою команди /cancel або кнопки "✖️Скасувати✖️".
""", parse_mode="Markdown")

@bot.message_handler(commands=['privacy'])
def privacy(message):
    """Надсилає текст політики конфіденційності."""
    if message.chat.type != "private": return
    bot.send_message(message.chat.id, """**Політика конфіденційності бота CraftMail:**

**1. Вступ**
Ця Політика конфіденційності описує, як бот CraftMail (далі — "ми", "наш" або "бот") збирає, використовує та захищає інформацію, отриману від користувачів (далі — "ви" або "користувачі"). Використовуючи нашого бота, ви погоджуєтеся з умовами цієї Політики конфіденційності.

**2. Збір інформації**
Ми збираємо лише ту інформацію, яку ви надаєте безпосередньо через взаємодію з ботом, а саме:
* **Ідентифікатор чату (chat_id):** Для ідентифікації користувачів та надання відповідних послуг.
* **Ім'я користувача (username) / Повне ім'я (full_name):** Для персоналізації спілкування.
* **Текстові повідомлення:** Запити на замовлення та відгуки, які ви надсилаєте через бота.
* **Інформація про надсилання листів:** Дані про відправника, отримувача (ID/Username), тему та текст листа для функціоналу "Пошта".

**3. Використання інформації**
Зібрана інформація використовується для:
* Обробки ваших запитів на замовлення.
* Реагування на ваші відгуки та покращення роботи бота.
* Надсилання сповіщень та оновлень, якщо це необхідно.
* Надсилання та отримання листів між користувачами через функціонал "Пошта".

**4. Зберігання даних**
Ми зберігаємо ваші дані в локальній базі даних, яка захищена відповідно до стандартних практик безпеки. Ми не передаємо ваші дані третім особам без вашої явної згоди.

**5. Відгуки**
Користувачі можуть залишати відгуки лише через самого бота. Це дозволяє нам забезпечити автентичність та якість отриманих відгуків.

**6. Захист даних**
Ми вживаємо відповідних заходів для захисту ваших даних від несанкціонованого доступу, зміни, розголошення або знищення. Однак, слід пам'ятати, що жоден метод передачі даних через інтернет або метод електронного зберігання не є на 100% безпечним.

**7. Зміни до Політики конфіденційності**
Ми можемо періодично оновлювати цю Політику конфіденційності. Рекомендуємо регулярно переглядати цю сторінку для ознайомлення з можливими змінами. Продовження використання бота після внесення змін означає вашу згоду з оновленою Політикою конфіденційності.

**8. Контактна інформація**
Якщо у вас є запитання або пропозиції щодо цієї Політики конфіденційності, будь ласка, зв'яжіться з нами через бота або за допомогою контактної інформації, наданої в інтерфейсі бота.

Використовуючи бота CraftMail, ви підтверджуєте, що ознайомлені з цією Політикою конфіденційності та погоджуєтеся з її умовами.
""", parse_mode="Markdown")

@bot.message_handler(commands=['settings'])
def settings(message):
    """Обробляє команду /settings."""
    if message.chat.type != "private": return
    bot.send_message(message.chat.id, "У цьому боті немає налаштувань.")

@bot.message_handler(commands=['cancel'])
def cancel_current_action(message):
    """Загальний обробник команди /cancel для скасування поточної дії."""
    user_id = message.chat.id
    if user_id in user_mail_states:
        del user_mail_states[user_id]
        bot.clear_step_handler_by_chat_id(user_id)
        main_menu_buttons(message, user_id, "Надсилання листа скасовано.")
    elif bot.current_step_handlers.get(user_id):
        bot.clear_step_handler_by_chat_id(user_id)
        main_menu_buttons(message, user_id, "Поточну дію скасовано.")
    else:
        bot.send_message(user_id, "Немає активних дій для скасування.")
    main_menu_buttons(message, user_id, "Головне меню:")


# --- Функції адмін-панелі ---
@bot.message_handler(commands=['notification', 'nc'])
def notification(message):
    """Запускає процес надсилання сповіщення всім авторизованим користувачам (для адмінів)."""
    if message.chat.type != "private": return
    if message.chat.id in work_chat_ids:
        msg = send_cancel_markup(message.chat.id, "Надішліть текст або медіафайл сповіщення:")
        bot.register_next_step_handler(msg, send_notification_process)
    else:
        bot.send_message(message.chat.id, "Ти не маєш прав на надсилання сповіщення.")

def send_notification_process(message):
    """Процес надсилання сповіщення."""
    user_id = message.chat.id
    if check_and_cancel_action(message, success_message="Надсилання сповіщення скасовано."): return

    if user_id not in work_chat_ids:
        bot.send_message(user_id, "Ти не маєш прав на надсилання сповіщення.")
        main_menu_buttons(message, user_id, "Дія завершена:")
        return

    bot.send_message(user_id, "Сповіщення надіслано.")
    for chat_id in authorized_chat_ids:
        caption = message.caption or ""
        media_type = None
        media_file_id = None

        if message.photo:
            bot.send_photo(chat_id, message.photo[-1].file_id, caption=caption)
            media_type = 'photo'
            media_file_id = message.photo[-1].file_id
        elif message.video:
            bot.send_video(chat_id, message.video.file_id, caption=caption)
            media_type = 'video'
            media_file_id = message.video.file_id
        elif message.audio:
            bot.send_audio(chat_id, message.audio.file_id, caption=caption)
            media_type = 'audio'
            media_file_id = message.audio.file_id
        elif message.text:
            bot.send_message(chat_id, message.text)
            media_type = 'text'

        add_data('notifications', (user_id, message.message_id, message.text or caption, message.from_user.full_name, media_type, media_file_id))
    main_menu_buttons(message, user_id, "Дія завершена:")

@bot.message_handler(commands=['send'])
def send_message_to_user_command(message):
    """Запускає процес надсилання повідомлення одному користувачу (для адмінів)."""
    if message.chat.type != "private": return
    if message.chat.id in work_chat_ids:
        msg = send_cancel_markup(message.chat.id, "Введіть ID користувача, якому ви хочете надіслати повідомлення:")
        bot.register_next_step_handler(msg, process_user_id_for_send)
    else:
        bot.send_message(message.chat.id, "Ти не маєш прав на надсилання повідомлення.")

def process_user_id_for_send(message):
    """Обробляє введення ID користувача для надсилання приватного повідомлення."""
    user_id = message.chat.id
    if check_and_cancel_action(message, success_message="Надсилання повідомлення скасовано."): return

    try:
        target_user_id = int(message.text)
        msg = send_cancel_markup(user_id, "Введіть ваше повідомлення або надішліть медіафайл:")
        bot.register_next_step_handler(msg, lambda m: send_private_message_final(m, target_user_id))
    except ValueError:
        bot.send_message(user_id, "Будь ласка, введіть коректний ID користувача.")
        bot.register_next_step_handler(message, process_user_id_for_send)

def send_private_message_final(message, target_user_id):
    """Надсилає приватне повідомлення обраному користувачу."""
    user_id = message.chat.id
    if check_and_cancel_action(message, success_message="Надсилання повідомлення скасовано."): return
    
    try:
        if message.content_type == 'text':
            bot.send_message(target_user_id, message.text)
        elif message.photo:
            bot.send_photo(target_user_id, message.photo[-1].file_id, caption=message.caption)
        elif message.video:
            bot.send_video(target_user_id, message.video.file_id, caption=message.caption)
        elif message.document:
            bot.send_document(target_user_id, message.document.file_id, caption=message.caption)
        elif message.audio:
            bot.send_audio(target_user_id, message.audio.file_id, caption=message.caption)
        else:
            bot.send_message(user_id, "Невідомий тип медіафайлу.")
            return

        bot.send_message(user_id, "✅ Повідомлення успішно надіслано!")
    except telebot.apihelper.ApiException as e:
        error_msg = "❌ Виникла помилка при надсиланні повідомлення."
        if "chat not found" in str(e) or "user not found" in str(e):
            error_msg = "❌ Не вдалося знайти користувача з таким ID. Можливо, він не запускав цього бота."
        elif "bot was blocked by the user" in str(e):
            error_msg = "❌ Користувач заблокував бота, тому повідомлення не може бути доставлене."
        bot.send_message(user_id, error_msg)
    except Exception as e:
        bot.send_message(user_id, f"❌ Виникла невідома помилка: {e}")

    main_menu_buttons(message, user_id, "Дія завершена:")


# --- Функції поштової системи ---
@bot.message_handler(commands=['mail'])
def mail_menu(message):
    """Обробляє команду /mail, показує меню пошти."""
    if message.chat.type != "private": return

    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(types.InlineKeyboardButton("Переглянути листи", callback_data="view_mails"),
               types.InlineKeyboardButton("Надіслати лист", callback_data="send_mail"))
    bot.send_message(message.chat.id, "Оберіть дію:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "view_mails")
def view_mails_callback(call):
    """Обробляє натискання кнопки "Переглянути листи"."""
    bot.answer_callback_query(call.id)
    view_mails(call.message)

def view_mails(message):
    """Надсилає користувачу список його отриманих листів."""
    mails = get_mails_for_user(message.chat.id)
    if not mails:
        bot.send_message(message.chat.id, "У вас немає отриманих листів.")
        return

    bot.send_message(message.chat.id, "**Ваші отримані листи:**", parse_mode="Markdown")
    for mail in mails:
        sent_at_dt = datetime.strptime(mail[7], '%Y-%m-%d %H:%M:%S')
        received_at_dt = datetime.strptime(mail[8], '%Y-%m-%d %H:%M:%S')

        mail_text = (f"✉️ **Вам надіслали лист!** ✉️\n"
                     f"**Від:** {mail[2]}\n" # sender_name
                     f"**Тема:** {mail[5]}\n" # subject
                     f"**Повідомлення:**\n{mail[6]}\n\n" # message_text
                     f"**Надіслано в:** {sent_at_dt.strftime('%d.%m.%Y %H:%M:%S')}\n"
                     f"**Отримано в:** {received_at_dt.strftime('%d.%m.%Y %H:%M:%S')}\n"
                     f"**_CraftMail — пошта, листи._**")
        bot.send_message(message.chat.id, mail_text, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == "send_mail")
def send_mail_callback(call):
    """Обробляє натискання кнопки "Надіслати лист"."""
    bot.answer_callback_query(call.id)
    start_send_mail(call.message)

def start_send_mail(message):
    """Запускає послідовність кроків для надсилання нового листа."""
    user_id = message.chat.id
    user_mail_states[user_id] = {'step': 'awaiting_sender_name'}
    
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton("Використати повне ім'я Telegram"),
               types.KeyboardButton("✖️Скасувати✖️"))
    msg = bot.send_message(user_id, "Введіть ім'я та прізвище відправника, або натисніть кнопку, щоб використати ваше повне ім'я Telegram:", reply_markup=markup)
    bot.register_next_step_handler(msg, process_sender_name)

def process_sender_name(message):
    """Обробляє введення імені відправника листа."""
    user_id = message.chat.id
    if check_and_cancel_action(message, user_mail_states, "Надсилання листа скасовано."): return
    if user_id not in user_mail_states or user_mail_states[user_id]['step'] != 'awaiting_sender_name':
        bot.send_message(user_id, "Вибачте, сталася помилка. Будь ласка, спробуйте знову, використовуючи команду /mail.")
        return # Без реєстрації next_step, бо стан невірний

    sender_name = message.text
    if sender_name == "Використати повне ім'я Telegram":
        sender_name = message.from_user.full_name or message.from_user.first_name

    user_mail_states[user_id]['sender_name'] = sender_name
    user_mail_states[user_id]['step'] = 'awaiting_recipient'

    msg = send_cancel_markup(user_id, "Введіть Telegram ID, Username або надішліть контакт отримувача:")
    bot.register_next_step_handler(msg, process_recipient_info)

def process_recipient_info(message):
    """Обробляє введення інформації про отримувача листа."""
    user_id = message.chat.id
    if check_and_cancel_action(message, user_mail_states, "Надсилання листа скасовано."): return
    if user_id not in user_mail_states or user_mail_states[user_id]['step'] != 'awaiting_recipient':
        bot.send_message(user_id, "Вибачте, сталася помилка. Будь ласка, спробуйте знову, використовуючи команду /mail.")
        return

    recipient_info = None
    if message.contact:
        recipient_info = message.contact.user_id
        if not recipient_info:
            send_cancel_markup(user_id, "На жаль, я не зміг отримати Telegram ID з цього контакту. Будь ласка, спробуйте ввести ID або Username вручну, або надішліть інший контакт.")
            bot.register_next_step_handler(message, process_recipient_info)
            return
    elif message.text:
        text = message.text.strip()
        if text.isdigit():
            recipient_info = int(text)
        elif text.startswith('@') and len(text) > 1:
            recipient_info = text
        else:
            send_cancel_markup(user_id, "Будь ласка, введіть коректний Telegram ID (число), Username (починається з @) або надішліть контакт.")
            bot.register_next_step_handler(message, process_recipient_info)
            return
    else:
        send_cancel_markup(user_id, "Будь ласка, введіть коректний Telegram ID, Username або надішліть контакт.")
        bot.register_next_step_handler(message, process_recipient_info)
        return

    user_mail_states[user_id]['recipient_info'] = recipient_info
    user_mail_states[user_id]['step'] = 'awaiting_subject'

    msg = send_cancel_markup(user_id, "Введіть тему листа:")
    bot.register_next_step_handler(msg, process_mail_subject)

def process_mail_subject(message):
    """Обробляє введення теми листа."""
    user_id = message.chat.id
    if check_and_cancel_action(message, user_mail_states, "Надсилання листа скасовано."): return
    if user_id not in user_mail_states or user_mail_states[user_id]['step'] != 'awaiting_subject':
        bot.send_message(user_id, "Вибачте, сталася помилка. Будь ласка, спробуйте знову, використовуючи команду /mail.")
        return

    user_mail_states[user_id]['subject'] = message.text
    user_mail_states[user_id]['step'] = 'awaiting_message_text'

    msg = send_cancel_markup(user_id, "Введіть текст повідомлення:")
    bot.register_next_step_handler(msg, process_mail_message_text)

def process_mail_message_text(message):
    """Обробляє введення тексту повідомлення та надсилає лист."""
    user_id = message.chat.id
    if check_and_cancel_action(message, user_mail_states, "Надсилання листа скасовано."): return
    if user_id not in user_mail_states or user_mail_states[user_id]['step'] != 'awaiting_message_text':
        bot.send_message(user_id, "Вибачте, сталася помилка. Будь ласка, спробуйте знову, використовуючи команду /mail.")
        return

    mail_data = user_mail_states.pop(user_id) # Очищаємо стан, отримуючи дані
    
    sender_id = user_id
    sender_name = mail_data['sender_name']
    recipient_info = mail_data['recipient_info']
    subject = mail_data['subject']
    message_text = message.text
    
    sent_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    received_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    recipient_chat_id = None
    recipient_username = None

    if isinstance(recipient_info, int):
        recipient_chat_id = recipient_info
        try:
            chat_member = bot.get_chat_member(recipient_chat_id, recipient_chat_id)
            recipient_username = "@" + chat_member.user.username if chat_member.user.username else f"ID:{recipient_chat_id}"
        except telebot.apihelper.ApiException:
            recipient_username = f"ID:{recipient_chat_id}"
    elif isinstance(recipient_info, str) and recipient_info.startswith('@'):
        recipient_username = recipient_info
        bot.send_message(user_id, f"**Важливо:** Надсилання листів за Username можливе лише, якщо користувач вже спілкувався з ботом і бот має його Telegram ID. Якщо лист не прийде, спробуйте використати Telegram ID отримувача.", parse_mode="Markdown")

    try:
        mail_text_for_recipient = (f"✉️ **Вам надіслали лист!** ✉️\n"
                                  f"**Від:** {sender_name}\n"
                                  f"**Тема:** {subject}\n"
                                  f"**Повідомлення:**\n{message_text}\n\n"
                                  f"**Надіслано в:** {datetime.strptime(sent_at, '%Y-%m-%d %H:%M:%S').strftime('%d.%m.%Y %H:%M:%S')}\n"
                                  f"**Отримано в:** {datetime.strptime(received_at, '%Y-%m-%d %H:%M:%S').strftime('%d.%m.%Y %H:%M:%S')}\n"
                                  f"**_CraftMail — пошта, листи._**")

        if recipient_chat_id:
            bot.send_message(recipient_chat_id, mail_text_for_recipient, parse_mode="Markdown")
            add_data('mails', (sender_id, sender_name, recipient_chat_id, recipient_username, subject, message_text, sent_at, received_at))
            bot.send_message(user_id, "✅ Лист успішно надіслано!")
        elif recipient_username:
            bot.send_message(user_id, f"❌ Не вдалося надіслати лист користувачу {recipient_username}. Бот не може надіслати повідомлення за юзернеймом без прямої взаємодії з користувачем (йому потрібно спочатку написати боту).")
        else:
            bot.send_message(user_id, "❌ Не вдалося визначити отримувача листа. Будь ласка, перевірте надані дані.")
    except telebot.apihelper.ApiException as e:
        error_msg = "❌ Виникла помилка при надсиланні листа."
        if "chat not found" in str(e) or "user not found" in str(e):
            error_msg = "❌ Не вдалося знайти користувача з таким ID/Username. Можливо, він не запускав цього бота або ввів невірні дані."
        elif "bot was blocked by the user" in str(e):
            error_msg = "❌ Користувач заблокував бота, тому лист не може бути доставлений."
        bot.send_message(user_id, error_msg)
    except Exception as e:
        bot.send_message(user_id, f"❌ Виникла невідома помилка при надсиланні листа: {e}")

    main_menu_buttons(message, user_id, "Головне меню:")


# --- Основний обробник текстових повідомлень ---
@bot.message_handler(func=lambda message: True)
def menu(message):
    """Основний обробник текстових повідомлень, що керує діями бота."""
    if message.chat.type != "private": return
    if message.text in ["✖️Скасувати✖️", "/cancel"]:
        cancel_current_action(message)
        return

    action_map = {
        "📦Надіслати запит на замовлення📦": (handle_request_init, message.chat.id in authorized_chat_ids, "Ти не маєш прав на надсилання запиту."),
        "❔Відгук❔": (handle_feedback_init, True, None),
        "🔔Надіслати сповіщення🔔": (notification, message.chat.id in work_chat_ids, "Ти не маєш прав на надсилання сповіщення."),
        "🔔Надіслати сповіщення одному користувачу🔔": (send_message_to_user_command, message.chat.id in work_chat_ids, "Ти не маєш прав на надсилання повідомлення."),
        "✉️Надіслати лист✉️": (start_send_mail, True, None),
        "🔄Перезапустити бота🔄": (lambda msg: (bot.send_message(msg.chat.id, "Бот перезапущено."), start(msg)), True, None)
    }

    action, has_permission, no_permission_msg = action_map.get(message.text, (None, False, None))

    if action:
        if has_permission:
            if callable(action):
                if action == start_send_mail: # start_send_mail очікує message об'єкт
                    action(message)
                elif action == notification or action == send_message_to_user_command: # ці функції очікують message об'єкт
                    action(message)
                else: # інші ініціатори кроків
                    action(message)
            else: # якщо це кортеж (функція, текст)
                action[0](message, action[1])
        else:
            bot.send_message(message.chat.id, no_permission_msg)
    else:
        bot.send_message(message.chat.id, "Ти щось хотів(-ла)?")

# Ініціатори кроків для кнопок, щоб уникнути повторення
def handle_request_init(message):
    msg = send_cancel_markup(message.chat.id, "Надішліть запит у текстовому форматі:")
    bot.register_next_step_handler(msg, handle_request)

def handle_feedback_init(message):
    msg = send_cancel_markup(message.chat.id, "Введіть текст вашого відгуку:")
    bot.register_next_step_handler(msg, handle_feedback)


def handle_request(message):
    """Обробляє введення запиту на замовлення."""
    user_id = message.chat.id
    if check_and_cancel_action(message, success_message="Надсилання запиту скасовано."): return
    if user_id not in authorized_chat_ids:
        bot.send_message(user_id, "Ти не маєш прав на надсилання запиту.")
        main_menu_buttons(message, user_id, "Головне меню:")
        return

    add_data('requests', (user_id, message.message_id, message.text, message.from_user.full_name))
    bot.send_message(user_id, "✅ Ваш запит прийнято.")
    main_menu_buttons(message, user_id, "Головне меню:")

def handle_feedback(message):
    """Обробляє введення відгуку."""
    user_id = message.chat.id
    if check_and_cancel_action(message, success_message="Надсилання відгуку скасовано."): return

    add_data('feedbacks', (user_id, message.message_id, message.text, message.from_user.full_name))
    bot.send_message(user_id, "✅ Ваш відгук прийнято.")
    main_menu_buttons(message, user_id, "Головне меню:")

if __name__ == "__main__":
    bot.infinity_polling()