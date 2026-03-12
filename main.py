import multiprocessing
import time
import subprocess
import os
import sys
import psutil

# Подія для перезапуску
def get_restart_event():
    return multiprocessing.Event()

def limit_cpu_usage(percentage=90):
    """Обмежує використання CPU для поточного процесу (Windows/Linux)"""
    try:
        p = psutil.Process(os.getpid())
        # Встановлюємо низький пріоритет (Idleness), щоб система віддавала ресурси іншим задачам
        if sys.platform == 'win32':
            p.nice(psutil.IDLE_PRIORITY_CLASS)
        else:
            p.nice(19) 
    except Exception as e:
        print(f"Не вдалося встановити обмеження CPU: {e}")

def run_script_in_process(script_name, restart_event):
    print(f"Запускаю {script_name}...")
    limit_cpu_usage(90)
    process = None
    try:
        # Використовуємо -u для небуферизованого виводу
        process = subprocess.Popen([sys.executable, "-u", script_name], stdout=sys.stdout, stderr=sys.stderr)
        process.wait()

        if process.returncode != 0:
            print(f"Помилка виконання {script_name}. Код: {process.returncode}")
            restart_event.set()

    except FileNotFoundError:
        print(f"Помилка: Скрипт '{script_name}' не знайдено.")
        restart_event.set()
    except Exception as e:
        print(f"Непередбачена помилка {script_name}: {e}")
        restart_event.set()
    finally:
        if process and process.poll() is None:
            print(f"Завершую subprocess для {script_name}...")
            process.terminate()
            try:
                process.wait(timeout=3)  # Чекаємо 3 секунди на коректне завершення
            except subprocess.TimeoutExpired:
                print(f"Subprocess {script_name} не завершився, вбиваю примусово...")
                process.kill()  # Якщо не завершився - вбиваємо
                process.wait()  # Очікуємо остаточного завершення
        print(f"Процес для {script_name} завершено.")

def main_manager():
    scripts = [
        "craftmail.py", "simpleechobot.py", "sssimplemathbot.py", 
        "craftkeygen.py", "wordleanswerbot.py", "craftllc.py", 
        "antitiktok.py", "craftai.py",
    ]

    while True:
        processes = []
        restart_event = multiprocessing.Event()

        print("\n--- Запуск усіх процесів ---")
        for script in scripts:
            # Створюємо окремий процес для кожного скрипта
            p = multiprocessing.Process(target=run_script_in_process, args=(script, restart_event))
            processes.append(p)
            p.start()

        # Чекаємо завершення або сигналу про помилку
        while any(p.is_alive() for p in processes):
            if restart_event.is_set():
                print("\nВиявлено помилку. Зупиняю всі процеси для перезапуску...")
                for p in processes:
                    if p.is_alive():
                        print(f"Завершую процес {p.name}...")
                        p.terminate()
                        p.join(timeout=5)  # Чекаємо 5 секунд
                        if p.is_alive():
                            print(f"Процес {p.name} не завершився, вбиваю...")
                            p.kill()  # Якщо не завершився - вбиваємо
                            p.join()
                break
            time.sleep(10)

        # Переконуємося, що всі процеси точно завершені перед перезапуском
        print("Очікую завершення всіх процесів...")
        for p in processes:
            if p.is_alive():
                p.join(timeout=3)
                if p.is_alive():
                    p.kill()
                    p.join()

        if restart_event.is_set():
            print("Перезапуск через 5 секунд...")
            time.sleep(5)
        else:
            print("Усі процеси завершились успішно.")
            break

if __name__ == "__main__":
    # Потрібно для коректної роботи multiprocessing на Windows
    multiprocessing.freeze_support()
    main_manager()