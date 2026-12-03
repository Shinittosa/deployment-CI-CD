import os 
from dotenv import load_dotenv
import aiogram
from aiogram.filters import CommandStart
from aiogram.types import Message
from aiogram import F
from aiogram.filters import Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
import re
import paramiko
import shlex
import psycopg
from collections import deque
from pathlib import Path
import logging



load_dotenv()
TOKEN = os.getenv("TOKEN") # будет содержать токен бота
bot = aiogram.Bot(token=TOKEN)
async def main():
    await dp.start_polling(bot)

logging.basicConfig(
    filename=Path(__file__).with_name("bot.log"),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    encoding="utf-8"
)
logging.info("Бот запущен")

RM_HOST = os.getenv("RM_HOST") # будет содержать удаленный хост, который будем мониторить
RM_PORT = os.getenv("RM_PORT") # будет содержать порт удаленного хоста, к которому будем подключаться
RM_USER = os.getenv("RM_USER") # будет содержать пользователя удаленного хоста
RM_PASSWORD = os.getenv("RM_PASSWORD") #будет содержать пароль пользователя удаленного хоста
DB_USER = os.getenv("DB_USER") # будет содержать пользователя базы данных удаленного хоста
DB_PASSWORD = os.getenv("DB_PASSWORD") # будет содержать пароль пользователя базы данных удаленного хоста
DB_HOST = os.getenv("DB_HOST") #будет содержать хост(ip аддрес ВМ), в котором будет работать база данных
DB_PORT =os.getenv("DB_PORT") # будет содержать порт, на котором работает база данных
DB_DATABASE = os.getenv("DB_DATABASE") #  будет содержать имя базы данных
REPL_LOG_PATH = Path(os.getenv("REPL_LOG_PATH", "/var/log/pg-replica/postgresql.log"))
print("RM_HOST:", RM_HOST)
print("RM_PORT:", RM_PORT)
print("RM_USER:", repr(RM_USER))
print("RM_PASSWORD задан:", bool(RM_PASSWORD))
dp = aiogram.Dispatcher()
class BotStates(StatesGroup):
    waiting_for_find_phone_number = State()
    waiting_for_find_email = State()
    waiting_for_verify_password = State()
    waiting_for_apt_action = State ()
    waiting_for_package = State ()
    waiting_for_save_confirmation = State()

def connect_ssh():
    ssh = paramiko.SSHClient() 
# берем известные ключи из hosts
    ssh.load_system_host_keys()
# загружаем политики запрещающие подключения  к неизвестным серверам
    ssh.set_missing_host_key_policy(paramiko.RejectPolicy())
    ssh.connect(
        hostname=RM_HOST,
        port=int(RM_PORT),
        username=RM_USER,
        password=RM_PASSWORD,
        timeout=10
    )
    return ssh
print("DB_HOST:", DB_HOST)
print("DB_PORT:", DB_PORT)
print("DB_USER:", repr(DB_USER))
print("DB_PASSWORD задан:", bool(DB_PASSWORD))
#start
@dp.message(CommandStart())
async def start(message: Message):
    await message.answer("Привет!")
# phone
@dp.message(Command("find_phone_number"))
async def search(message: Message, state: FSMContext):
    await message.answer("Пришлите текст")
    await state.set_state(BotStates.waiting_for_find_phone_number)

def connect_db():
    return psycopg.connect(
        host=DB_HOST,
        port=int(DB_PORT),
        dbname=DB_DATABASE,
        user=DB_USER,
        password=DB_PASSWORD
    )

def save_phone(number):
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO phones (phone) VALUES (%s) ON CONFLICT (phone) DO NOTHING",
        (number,)
    )
    conn.commit()
    cursor.close()
    conn.close()

@dp.message(BotStates.waiting_for_find_phone_number, F.text)
async def search_text_number(message: Message, state: FSMContext):
    text = message.text
# регулярки с помощью re 
    pattern = r"(?<!\d)(?:8|\+7)(?:\d{10}|\(\d{3}\)\d{7}| \d{3} \d{3} \d{2} \d{2}| \(\d{3}\) \d{3} \d{2} \d{2}|-\d{3}-\d{3}-\d{2}-\d{2})(?!\d)" # здесь перечислены все типы номеров   
    numbers = re.findall(pattern, text)
    if numbers:        
        await message.answer("\n".join(numbers))
        await state.update_data(found_values=numbers, data_type="phone")
        await state.set_state(BotStates.waiting_for_save_confirmation)
        await message.answer("Записать найденные номера в БД? (да/нет)")
    else : 
        await message.answer('Ничего не найдено')
        await state.clear()



# email
def save_email(email):
    conn = connect_db()
    cursor = conn.cursor()
   # cursor.execute("SET TRANSACTION READ ONLY")  # временно для теста
    cursor.execute(
        "INSERT INTO emails (email) VALUES (%s) ON CONFLICT (email) DO NOTHING",
        (email,)
    )
    conn.commit()
    cursor.close()
    conn.close()

@dp.message(Command("find_email"))
async def search(message: Message, state: FSMContext):
    await message.answer("Пришлите текст")
    await state.set_state(BotStates.waiting_for_find_email)

@dp.message(BotStates.waiting_for_find_email, F.text)
async def search_text_email(message: Message, state: FSMContext):
    text = message.text
    pattern = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}" # здесь большниство шаблонов email
    email = re.findall(pattern, text)
    if email:        
        await message.answer("\n".join(email))
        await state.update_data(found_values=email, data_type="email")
        await state.set_state(BotStates.waiting_for_save_confirmation)
        await message.answer("Записать найденные email в БД? (да/нет)")
    else:
        await message.answer("Ничего не найдено")
        await state.clear()




@dp.message(BotStates.waiting_for_save_confirmation, F.text)
async def save_confirmation(message: Message, state: FSMContext):
    answer = message.text.lower().strip()

    if answer == "да":
        data = await state.get_data()
        values = data["found_values"]
        data_type = data["data_type"]
        try:
            if data_type == "phone":
                for number in values:
                    await asyncio.to_thread(save_phone, number)
            elif data_type == "email":
                for email in values:
                    await asyncio.to_thread(save_email, email)
            await message.answer("Запись в БД завершена успешно")
        except psycopg.Error:
            logging.exception("Ошибка записи в БД")
            await message.answer("Ошибка! Не удалось записать данные в БД")
        finally:
            await state.clear()



#password
@dp.message(Command("verify_password"))
async def search(message: Message, state: FSMContext):
    await message.answer("Пришлите пароль")
    await state.set_state(BotStates.waiting_for_verify_password)

@dp.message(BotStates.waiting_for_verify_password, F.text)
async def search_text_password(message: Message, state: FSMContext):
    text = message.text
    simvols = '!@#$%^&*()'
    if len(text) > 7 and any(c.isupper() for c in text) and  any(c.islower() for c in text) and any('0' <= c <= '9' for c in text) and any(c in simvols for c in text):
            await message.answer('Пароль сложный')
    else : await message.answer('Пароль простой')
    await state.clear()

# подлкючение

# /get_uptime
def get_uptime():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("uptime")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_uptime"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_uptime)
    await message.answer(result)
#/get_release
def get_release():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("cat /etc/os-release")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_release"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_release)
    await message.answer(result)

# /get_uname
def get_uname():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("uname")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_uname"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_uname)
    await message.answer(result)

# /get_df
def get_df():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("df")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_df"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_df)
    await message.answer(result)
#/get_free
def get_free():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("free")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_free"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_free)
    await message.answer(result)
#//get_mpstat
def get_mpstat():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("mpstat")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_mpstat"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_mpstat)
    await message.answer(result)
#/get_w
def get_w():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("w")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_w"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_w)
    await message.answer(result)
#auth
def get_auths():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("cat /var/log/auth.log | grep 'Accepted' | tail -n 10")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_auths"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_auths)
    await message.answer(result)
#critical
def get_critical():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("journalctl -p crit -n 5")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_critical"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_critical)
    await message.answer(result)
#ps
def get_ps():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("ps")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_ps"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_ps)
    await message.answer(result)
#ss
def get_ss():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("ss -tulpan")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_ss"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_ss)
    for i in range(0, len(result), 4000):
        await message.answer(result[i:i+4000])
#apt list
#
def get_apt_list():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("apt list")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result 
@dp.message(Command("get_apt_list"))
async def apt_list(message: Message, state: FSMContext):
    await message.answer("1 - все пакеты\n2 - найти пакет")
    await state.set_state(BotStates.waiting_for_apt_action)

@dp.message(BotStates.waiting_for_apt_action)
async def apt_action(message: Message, state: FSMContext):
    if message.text == "1":
        result = await asyncio.to_thread(get_apt_list)
        for i in range(0, len(result), 4000):
            await message.answer(result[i:i+4000])
        await state.clear()
    elif message.text == "2":
        await message.answer("Введите название пакета")
        await state.set_state(BotStates.waiting_for_package)

    else:
        await message.answer("Введите 1 или 2")

def get_apt_list_grep(x):
    ssh = connect_ssh()
    command = f"apt list 2>/dev/null | grep -F -- {shlex.quote(x)}"
    stdin, stdout, stderr = ssh.exec_command(command)
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result 
@dp.message(BotStates.waiting_for_package)
async def package_search(message: Message, state: FSMContext):
    x = message.text
    result = await asyncio.to_thread(get_apt_list_grep,x)
    await message.answer(result)
    await state.clear()

#services

def get_services():
    ssh = connect_ssh()
    stdin, stdout, stderr = ssh.exec_command("systemctl list-units --type=service --state=running")
    result = stdout.read().decode("utf-8")
    ssh.close()
    return result

@dp.message(Command("get_services"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_services)
    for i in range(0, len(result), 4000):
        await message.answer(result[i:i+4000])


#/get_repl_logs
def get_repl_logs():
    replication_events = re.compile(
        r"START_REPLICATION|started streaming WAL|replication terminated|"
        r"could not receive data|ready to accept|shutdown request|"
        r"database system is shut down",
        re.IGNORECASE,
    )
    try:
        with REPL_LOG_PATH.open(encoding="utf-8", errors="replace") as log:
            lines = deque(
                (line.rstrip() for line in log if replication_events.search(line)),
                maxlen=40,
            )
    except FileNotFoundError:
        return "Файл логов репликации пока недоступен."
    except PermissionError:
        return "У бота нет доступа к файлу логов репликации."

    return "\n".join(lines) if lines else "В логе пока нет событий репликации."

@dp.message(Command("get_repl_logs"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_repl_logs)
    for i in range(0, len(result), 4000):
        await message.answer(result[i:i+4000])

# get_emails

def read_db_rows(query, empty_message):
    with connect_db() as conn:
        rows = conn.execute(query).fetchall()

    if not rows:
        return empty_message

    return "\n".join(" | ".join(str(value) for value in row) for row in rows)


def get_emails():
    return read_db_rows("SELECT * FROM emails", "Таблица emails пока пустая.")

@dp.message(Command("get_emails"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_emails)
    for i in range(0, len(result), 4000):
        await message.answer(result[i:i+4000])

# get_phone_numbers

def get_phone_numbers():
    return read_db_rows("SELECT * FROM phones", "Таблица phones пока пустая.")

@dp.message(Command("get_phone_numbers"))
async def uptime_handler(message: Message):
    result = await asyncio.to_thread(get_phone_numbers)
    for i in range(0, len(result), 4000):
        await message.answer(result[i:i+4000])
import asyncio
asyncio.run(main())