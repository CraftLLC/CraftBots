import telebot
from telebot import types
from asteval import Interpreter
import sys
import tokenize
import io
import string
from decimal import Decimal, getcontext, setcontext, DefaultContext

# Для розв'язання рівнянь
try:
    import sympy
    from sympy import symbols, solve, sympify
    from sympy.parsing.sympy_parser import parse_expr
    SYMPY_AVAILABLE = True
except ImportError:
    SYMPY_AVAILABLE = False

sys.set_int_max_str_digits(9999)

import os
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("MATH_BOT_TOKEN")
bot = telebot.TeleBot(TOKEN)

ICON_URL = 'https://cdn2.iconfinder.com/data/icons/ios7-inspired-mac-icon-set/512/Calculator_512.png'

def wrap_decimals_and_pow(code):
    """
    Використовуємо tokenize для надійного знаходження чисел та заміни ^ на **.
    Це дозволяє уникнути перетворення великих чисел у float (inf) на етапі парсингу.
    """
    try:
        tokens = tokenize.generate_tokens(io.StringIO(code).readline)
        result = []
        for toknum, tokval, _, _, _ in tokens:
            if toknum == tokenize.NUMBER:
                # Обгортаємо число в Decimal як рядок
                result.append(f"Decimal('{tokval}')")
            elif toknum == tokenize.OP and tokval == "^":
                # Замінюємо ^ на **
                result.append("**")
            else:
                result.append(tokval)
        return "".join(result)
    except Exception:
        return code

# Математичні функції з високою точністю через mpmath
try:
    import mpmath
    mpmath.mp.dps = 150  # Встановлюємо точність 150 десяткових знаків
    
    # Wrapper-функції для конвертації Decimal <-> mpmath
    def mp_func(func):
        """Обгортає mpmath функцію для роботи з Decimal"""
        def wrapper(x):
            # Конвертуємо Decimal -> mpmath -> обчислюємо -> Decimal назад
            result = func(mpmath.mpf(str(x)))
            return Decimal(str(result))
        return wrapper
    
    # Тригонометричні функції
    sin = mp_func(mpmath.sin)
    cos = mp_func(mpmath.cos)
    tan = mp_func(mpmath.tan)
    asin = mp_func(mpmath.asin)
    acos = mp_func(mpmath.acos)
    atan = mp_func(mpmath.atan)
    
    # Гіперболічні функції
    sinh = mp_func(mpmath.sinh)
    cosh = mp_func(mpmath.cosh)
    tanh = mp_func(mpmath.tanh)
    
    # Експоненційні та логарифмічні функції
    exp = mp_func(mpmath.exp)
    log = mp_func(mpmath.log)
    log10 = mp_func(mpmath.log10)
    sqrt = mp_func(mpmath.sqrt)
    
    # Константи
    e = Decimal(str(mpmath.e))
    pi = Decimal(str(mpmath.pi))
    
    MATH_FUNCTIONS = {
        'Decimal': Decimal,
        'sin': sin, 'cos': cos, 'tan': tan,
        'asin': asin, 'acos': acos, 'atan': atan,
        'sinh': sinh, 'cosh': cosh, 'tanh': tanh,
        'exp': exp, 'log': log, 'log10': log10, 'sqrt': sqrt,
        'e': e, 'pi': pi
    }
    
except ImportError:
    # Якщо mpmath не встановлена, використовуємо базові можливості Decimal
    def sqrt_decimal(x):
        return x.sqrt()
    
    def exp_decimal(x):
        return x.exp()
    
    def ln_decimal(x):
        return x.ln()
    
    def log10_decimal(x):
        return x.log10()
    
    MATH_FUNCTIONS = {
        'Decimal': Decimal,
        'sqrt': sqrt_decimal,
        'exp': exp_decimal,
        'ln': ln_decimal,
        'log': ln_decimal,  # log за замовчуванням = натуральний логарифм
        'log10': log10_decimal
    }

# Додаємо Decimal та математичні функції у таблицю символів asteval
aeval = Interpreter(usersyms=MATH_FUNCTIONS)

# Виводимо статус доступних можливостей при запуску
print("=== SSSimpleMathBot Starting ===")
print(f"High-precision math functions: {'✓' if 'mpmath' in sys.modules else '✗ (install mpmath for sin, cos, etc.)'}")
print(f"Equation solving: {'✓' if SYMPY_AVAILABLE else '✗ (install sympy for x = ... equations)'}")
print(f"Available functions: {', '.join([k for k in MATH_FUNCTIONS.keys() if k != 'Decimal'])}")
print("=" * 32)


@bot.inline_handler(lambda query: query.query.strip() != "")
def query_text(inline_query):
    try:
        input_text = inline_query.query.replace(" ", "").replace(",", ".")

        # Дозволяємо літери (для функцій: sin, cos, log, sqrt, pi, e тощо), цифри, оператори
        valid_expression_chars = set(string.digits + string.ascii_letters + "+-*/%()^,. =")
        if not set(input_text).issubset(valid_expression_chars):
            r = types.InlineQueryResultArticle(
                id='2',
                title='Illegal characters',
                description='The expression contains illegal characters.',
                input_message_content=types.InputTextMessageContent(
                    message_text=f'{input_text} = Invalid characters'
                ),
                thumbnail_url=ICON_URL
            )
            bot.answer_inline_query(inline_query.id, [r], cache_time=1)
            return

        try:
            # Перевіряємо, чи це рівняння (містить '=')
            if '=' in input_text and SYMPY_AVAILABLE:
                try:
                    # Розділяємо на ліву та праву частини
                    left, right = input_text.split('=')
                    
                    # Замінюємо ^ на **
                    left = left.replace('^', '**')
                    right = right.replace('^', '**')
                    
                    # Створюємо символьну змінну x
                    x = symbols('x')
                    
                    # Парсимо обидві частини
                    left_expr = parse_expr(left, local_dict={'x': x})
                    right_expr = parse_expr(right, local_dict={'x': x})
                    
                    # Розв'язуємо рівняння left - right = 0
                    equation = left_expr - right_expr
                    solutions = solve(equation, x)
                    
                    if not solutions:
                        formatted_result = 'No solution'
                    elif len(solutions) == 1:
                        # Конвертуємо рішення в Decimal з високою точністю
                        sol = solutions[0]
                        if sol.is_number:
                            sol_decimal = Decimal(str(float(sol)))
                            sol_decimal = round(sol_decimal, 100)
                            if isinstance(sol_decimal, Decimal):
                                formatted_result = format(sol_decimal.normalize(), 'f')
                            else:
                                formatted_result = str(sol_decimal)
                            formatted_result = f'x = {formatted_result}'
                        else:
                            formatted_result = f'x = {sol}'
                    else:
                        # Кілька розв'язків
                        formatted_result = 'x = ' + ', '.join(str(s) for s in solutions)
                    
                    display_text = f'{input_text} → {formatted_result}'
                    
                    r = types.InlineQueryResultArticle(
                        id='1',
                        title='Equation Solution',
                        description=display_text,
                        input_message_content=types.InputTextMessageContent(
                            message_text=display_text
                        ),
                        thumbnail_url=ICON_URL
                    )
                    bot.answer_inline_query(inline_query.id, [r], cache_time=1)
                    return
                    
                except Exception as e:
                    # Якщо не вдалося розв'язати як рівняння, переходимо до звичайних обчислень
                    print(f"Equation solving error: {e}")
                    pass
            
            # Звичайні обчислення (не рівняння)
            # Встановлюємо точність всередині обробника, бо decimal context є потокозалежним.
            ctx = getcontext()
            ctx.prec = 150
            # Очищуємо всі пастки (traps), щоб уникнути InvalidOperation при діленні на кшталт 1/3
            for trap in ctx.traps:
                ctx.traps[trap] = False
            
            # Обгортаємо числа і замінюємо оператори до того, як Python спробує їх розпарсити
            wrapped_input = wrap_decimals_and_pow(input_text)
            
            result = aeval.eval(wrapped_input)
            
            formatted_result = ''
            
            if aeval.error:
                formatted_result = 'Error'
                aeval.error = None
            elif result is None:
                formatted_result = 'Error'
            elif isinstance(result, (int, float, Decimal)):
                # Округлюємо до 100 знаків після коми, як просив користувач
                result = round(result, 100)
                
                if isinstance(result, Decimal):
                    # normalize() прибирає зайві нулі в кінці, format(..., 'f') запобігає експоненційному запису
                    formatted_result = format(result.normalize(), 'f')
                else:
                    if result == int(result):
                        formatted_result = str(int(result))
                    else:
                        formatted_result = str(result)
            else:
                formatted_result = str(result)
            
            display_text = f'{input_text} = {formatted_result}'
            
            r = types.InlineQueryResultArticle(
                id='1',
                title='Result',
                description=display_text,
                input_message_content=types.InputTextMessageContent(
                    message_text=display_text
                ),
                thumbnail_url=ICON_URL
            )
            bot.answer_inline_query(inline_query.id, [r], cache_time=1)

        except Exception as e:
            error_name = type(e).__name__
            formatted_result = error_name
            display_text = f'{input_text} = {formatted_result}'
            
            print(f"Evaluation exception: {e}")
            
            r = types.InlineQueryResultArticle(
                id='3',
                title='Evaluation Error',
                description=display_text,
                input_message_content=types.InputTextMessageContent(
                    message_text=display_text
                ),
                thumbnail_url=ICON_URL
            )
            bot.answer_inline_query(inline_query.id, [r], cache_time=1)

    except Exception as e:
        print(f"General error in inline_handler: {e}")

bot.infinity_polling()