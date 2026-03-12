import telebot
from telebot import types
import random
import string

def generate_valid_key(length=16, max_repeats=3):
    key = []
    while len(key) < length:
        char = random.choice(string.ascii_uppercase + string.digits)
        if char.isdigit():
            value = int(char)
        else:
            value = ord(char) - ord('A') + 1
            
        if 7 <= value <= 16:
            if len(key) >= max_repeats and all(c == char for c in key[-max_repeats:]):
                continue  # Пропустити, якщо символ повторюється більше дозволеного
            key.append(char)
    return ''.join(key)

import os
from dotenv import load_dotenv

load_dotenv()
bot = telebot.TeleBot(os.getenv("KEYGEN_BOT_TOKEN"))

@bot.message_handler(commands=['start'])
def start(message):
    bot.send_message(message.chat.id, "Ваш ключ:")
    bot.send_message(message.chat.id, generate_valid_key())
    
@bot.inline_handler(lambda query: query.query.strip())
def inline(inline_query):
        key = generate_valid_key()
        r = types.InlineQueryResultArticle(
        id='1',
        title='Генерація ключа',
        description=key,
        input_message_content=types.InputTextMessageContent(
            message_text=f'Ваш ключ: {key}'
            ),
            thumbnail_url='https://cdn-icons-png.flaticon.com/512/1500/1500362.png'  # Додаємо іконку до результату
        )
        bot.answer_inline_query(inline_query.id, [r], cache_time=1)

bot.infinity_polling()