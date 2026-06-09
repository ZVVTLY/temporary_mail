import asyncio
import aiohttp
import json
from datetime import datetime

API_BASE = "https://api.mail.tm"

async def create_account():
    """Создаёт новый случайный временный почтовый ящик."""
    async with aiohttp.ClientSession() as session:
        # 1. Получить доступные домены
        async with session.get(f"{API_BASE}/domains") as resp:
            domains = await resp.json()
            domain = domains['hydra:member'][0]['domain']
        
        # 2. Сгенерировать случайный адрес
        import random, string
        local = ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))
        email = f"{local}@{domain}"
        
        # 3. Зарегистрировать аккаунт
        password = "temp123"  # пароль не важен для чтения писем, но API требует
        async with session.post(f"{API_BASE}/accounts", json={
            "address": email,
            "password": password
        }) as resp:
            if resp.status == 201:
                account = await resp.json()
                return {
                    "email": email,
                    "password": password,
                    "id": account['id']
                }
            else:
                # если email занят, пробуем ещё раз (рекурсия)
                return await create_account()

async def wait_for_messages(session, account, last_id=None):
    """Проверяет новые письма и возвращает список сообщений."""
    headers = {"Authorization": f"Bearer {account['token']}"}
    async with session.get(f"{API_BASE}/messages", headers=headers) as resp:
        if resp.status == 200:
            messages = await resp.json()
            # фильтруем только новые (id > last_id)
            new_msgs = []
            for msg in messages['hydra:member']:
                if last_id is None or msg['id'] != last_id:
                    new_msgs.append(msg)
            if new_msgs:
                # обновляем last_id последним полученным
                last_id = new_msgs[-1]['id']
            return new_msgs, last_id
        return [], last_id

async def get_message_content(session, account, msg_id):
    """Получает полное содержимое письма (текст, HTML, тему и т.д.)"""
    headers = {"Authorization": f"Bearer {account['token']}"}
    async with session.get(f"{API_BASE}/messages/{msg_id}", headers=headers) as resp:
        if resp.status == 200:
            return await resp.json()
        return None

async def login(account):
    """Выполняет вход и получает токен доступа."""
    async with aiohttp.ClientSession() as session:
        async with session.post(f"{API_BASE}/token", json={
            "address": account['email'],
            "password": account['password']
        }) as resp:
            if resp.status == 200:
                token_data = await resp.json()
                account['token'] = token_data['token']
                return True
    return False

async def main():
    print("Запуск временной почты...")
    
    # Создаём аккаунт
    account = await create_account()
    print(f"\nВаш временный email: {account['email']}")
    
    # Логинимся для получения токена
    if not await login(account):
        print("Ошибка авторизации")
        return
    
    print("Ожидание писем... (Ctrl+C для выхода)\n")
    
    last_id = None
    async with aiohttp.ClientSession() as session:
        while True:
            new_msgs, last_id = await wait_for_messages(session, account, last_id)
            for msg in new_msgs:
                full = await get_message_content(session, account, msg['id'])
                if full:
                    print("\n" + "="*50)
                    print(f"✉️  НОВОЕ ПИСЬМО")
                    print(f"От: {full.get('from', {}).get('address', 'неизвестно')}")
                    print(f"Тема: {full.get('subject', 'без темы')}")
                    print(f"Время: {full.get('createdAt', '')}")
                    
                    # Содержимое (текст или HTML)
                    text = full.get('text', full.get('html', 'Нет содержимого'))
                    # Убираем HTML-теги, если пришёл HTML
                    import re
                    clean_text = re.sub(r'<[^>]+>', '', text) if full.get('html') else text
                    print(f"Содержимое:\n{clean_text[:500]}")  # первые 500 символов
                    print("="*50)
            
            await asyncio.sleep(5)  # проверяем каждые 5 секунд

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nПрограмма остановлена.")
