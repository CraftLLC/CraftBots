import telebot
import re

import os
from dotenv import load_dotenv

load_dotenv()
# Замініть 'YOUR_BOT_TOKEN' на токен вашого бота в .env (ANTITIKTOK_BOT_TOKEN)
BOT_TOKEN = os.getenv("ANTITIKTOK_BOT_TOKEN")
bot = telebot.TeleBot(BOT_TOKEN)

# Регулярний вираз для пошуку будь-яких посилань на tiktok.com з урахуванням субдоменів
tiktok_regex = re.compile(r'(?:https?:\/\/)?(?:[\w-]+\.)*tiktok\.com')

blocked_message = "вибачте, посилання на TikTok заборонені в цій групі. Якщо ви забажаєте, то можете без проблем надсилати посилання YouTube Shorts."

def is_admin(chat_id, user_id):
    """Перевіряє, чи є користувач адміністратором у чаті."""
    try:
        chat_member = bot.get_chat_member(chat_id, user_id)
        return chat_member.status in ['administrator', 'creator']
    except telebot.apihelper.ApiTelegramException as e:
        print(f"Помилка при отриманні інформації про учасника чату: {e}")
        return False

@bot.message_handler(func=lambda message: message.chat.type in ['group', 'supergroup'] and re.search(tiktok_regex, message.text or ''))
def block_tiktok_links(message):
    """Блокує повідомлення, що містять посилання на tiktok.com або будь-який його субдомен, якщо відправник не є адміністратором."""
    if not is_admin(message.chat.id, message.from_user.id):
        try:
            bot.delete_message(message.chat.id, message.message_id)
            bot.send_message(message.chat.id, f"{message.from_user.first_name}, {blocked_message}")
        except telebot.apihelper.ApiTelegramException as e:
            print(f"Помилка при видаленні повідомлення: {e}")
            # Можливо, бот не має прав адміністратора для видалення повідомлень

if __name__ == '__main__':
    print("Бот запущено...")
    bot.infinity_polling()