import os
import sqlite3
import telebot
from telebot import types
from dotenv import load_dotenv

load_dotenv()

# Ініціалізація бота з вашим токеном
TOKEN = os.getenv("CRAFTLLC_BOT_TOKEN")
bot = telebot.TeleBot(TOKEN)

# Функція для перевірки валідності ключа
def is_valid_key(key):
    if len(key) != 16:
        return False
    for char in key:
        if char.isdigit():
            value = int(char)
        elif char.isalpha():
            value = ord(char.lower()) - ord('a') + 1
        else:
            return False
        if not (7 <= value <= 16):
            return False
    return True

# Функція для отримання або створення балансу користувача
def get_user_balance(user_id):
    conn = sqlite3.connect('craftllc.db')
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0)''')
    cursor.execute('SELECT balance FROM users WHERE user_id = ?', (user_id,))
    result = cursor.fetchone()
    if result is None:
        cursor.execute('INSERT INTO users (user_id, balance) VALUES (?, 0)', (user_id,))
        conn.commit()
        balance = 0
    else:
        balance = result[0]
    conn.close()
    return balance

# Функція для оновлення балансу користувача
def update_user_balance(user_id, amount):
    conn = sqlite3.connect('craftllc.db')
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET balance = balance + ? WHERE user_id = ?', (amount, user_id))
    conn.commit()
    conn.close()

# Функція для генерації головного меню з кнопкою "Баланс"
def main_menu():
    markup = types.InlineKeyboardMarkup()
    balance_button = types.InlineKeyboardButton('Баланс', callback_data='balance')
    markup.add(balance_button)
    return markup

# Функція для генерації меню балансу з кнопкою "Поповнити баланс"
def balance_menu():
    markup = types.InlineKeyboardMarkup()
    add_balance_button = types.InlineKeyboardButton('Поповнити баланс', callback_data='add_balance')
    markup.add(add_balance_button)
    return markup

# Обробник команди /start
@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.send_message(message.chat.id, "Вітаємо! Оберіть опцію:", reply_markup=main_menu())

@bot.message_handler(commands=['cancel'])
def cancel(message):
    bot.send_message(message.chat.id, "Немає чого скасовувати. Ви все одно нічого не робили...")

# Обробник натискань на кнопки
@bot.callback_query_handler(func=lambda call: True)
def callback_inline(call):
    user_id = call.from_user.id
    if call.data == 'balance':
        balance = get_user_balance(user_id)
        bot.send_message(call.message.chat.id, f'Ваш баланс: {balance} тікетів.', reply_markup=balance_menu())
    elif call.data == 'add_balance':
        msg = bot.send_message(call.message.chat.id, 'Введіть 16-значний ключ для поповнення балансу (його можна отримати в боті @CraftKeygenBot):')
        bot.register_next_step_handler(msg, process_key)

# Обробка введеного ключа
def process_key(message):
    user_id = message.from_user.id
    key = message.text.strip()
    if is_valid_key(key):
        update_user_balance(user_id, 50)
        balance = get_user_balance(user_id)
        bot.send_message(message.chat.id, f'Ключ вірний. Ваш новий баланс: {balance} тікетів.', reply_markup=balance_menu())
    elif message.text == "/cancel":
        bot.send_message(message.chat.id, "Скасовано!")
    else:
        msg = bot.send_message(message.chat.id, 'Ключ невірний. Спробуйте ще раз:')
        bot.register_next_step_handler(msg, process_key)

# Запуск бота
bot.infinity_polling()