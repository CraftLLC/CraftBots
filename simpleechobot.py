import telebot
import os
from dotenv import load_dotenv

load_dotenv()
BOT_TOKEN = os.getenv("ECHO_BOT_TOKEN")

bot = telebot.TeleBot(BOT_TOKEN)

@bot.message_handler(commands=['start'])

def start(message):

    bot.send_message(message.chat.id, "Send any text and I'll repeat it.")

@bot.message_handler(func=lambda message: True)

def echo_all(message):

    bot.send_message(message.chat.id, message.text)

bot.infinity_polling()