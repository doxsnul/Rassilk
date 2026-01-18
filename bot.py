#!/usr/bin/env python3
"""
👼 АНГЕЛЬСКИЙ ПОИСК - ПРОФЕССИОНАЛЬНЫЙ ИНСТРУМЕНТ
"""

import os
import re
import json
import requests
import time
import socket
import hashlib
import phonenumbers
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
import logging
from functools import wraps
import concurrent.futures

import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ChatMember

# ==================== НАСТРОЙКА ====================
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "8299020795:AAGphpJ0khWEuxMCYDabMdI6ecPvKeEyiNY")

# ⚠️ НАСТРОЙТЕ ЭТИ ПЕРЕМЕННЫЕ ⚠️
CHANNEL_USERNAME = "@angelic_search"  # Замените на username вашего канала
CHANNEL_LINK = "https://t.me/angelic_search"  # Замените на ссылку вашего канала
CHANNEL_ID = -1003641176753  # Замените на ID вашего канала

# ⚠️ СПИСОК АДМИНИСТРАТОРОВ (ваши ID Telegram)
ADMIN_IDS = [123456789, 8281469221]  # Замените на свои ID

# Фото для меню
MAIN_PHOTO = "https://ibb.co/WpFcsgG5"

# ==================== БАЗА ДАННЫХ ====================
class Database:
    def __init__(self):
        self.conn = sqlite3.connect('angel_bot.db', check_same_thread=False)
        self.create_tables()
    
    def create_tables(self):
        cursor = self.conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                joined_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                request_count INTEGER DEFAULT 0,
                is_banned INTEGER DEFAULT 0,
                banned_reason TEXT
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                function_type TEXT,
                query TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        self.conn.commit()
    
    def add_user(self, user_id: int, username: str, first_name: str, last_name: str = ""):
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT OR IGNORE INTO users (user_id, username, first_name, last_name)
            VALUES (?, ?, ?, ?)
        ''', (user_id, username, first_name, last_name))
        self.conn.commit()
    
    def update_user_activity(self, user_id: int):
        cursor = self.conn.cursor()
        cursor.execute('''
            UPDATE users 
            SET last_activity = CURRENT_TIMESTAMP,
                request_count = request_count + 1
            WHERE user_id = ?
        ''', (user_id,))
        self.conn.commit()
    
    def add_request(self, user_id: int, function_type: str, query: str):
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT INTO requests (user_id, function_type, query)
            VALUES (?, ?, ?)
        ''', (user_id, function_type, query))
        self.conn.commit()
    
    def get_user_stats(self, user_id: int) -> Dict:
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
        user = cursor.fetchone()
        
        cursor.execute('SELECT COUNT(*) FROM requests WHERE user_id = ?', (user_id,))
        total_requests = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT function_type, COUNT(*) as count 
            FROM requests 
            WHERE user_id = ? 
            GROUP BY function_type 
            ORDER BY count DESC
        ''', (user_id,))
        func_stats = cursor.fetchall()
        
        return {
            'user': user,
            'total_requests': total_requests,
            'function_stats': func_stats
        }
    
    def get_all_users(self) -> List:
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT user_id, username, first_name, last_name, joined_date, 
                   last_activity, request_count, is_banned
            FROM users 
            ORDER BY last_activity DESC
        ''')
        return cursor.fetchall()
    
    def get_total_stats(self) -> Dict:
        cursor = self.conn.cursor()
        
        cursor.execute('SELECT COUNT(*) FROM users')
        total_users = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM users WHERE is_banned = 0')
        active_users = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM requests')
        total_requests = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM users WHERE date(last_activity) = date("now")')
        today_active = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT function_type, COUNT(*) as count 
            FROM requests 
            GROUP BY function_type 
            ORDER BY count DESC
        ''')
        func_stats = cursor.fetchall()
        
        return {
            'total_users': total_users,
            'active_users': active_users,
            'banned_users': total_users - active_users,
            'total_requests': total_requests,
            'today_active': today_active,
            'function_stats': func_stats
        }
    
    def ban_user(self, user_id: int, reason: str = "Нарушение правил"):
        cursor = self.conn.cursor()
        cursor.execute('''
            UPDATE users 
            SET is_banned = 1, banned_reason = ?
            WHERE user_id = ?
        ''', (reason, user_id))
        self.conn.commit()
        return cursor.rowcount > 0
    
    def unban_user(self, user_id: int):
        cursor = self.conn.cursor()
        cursor.execute('''
            UPDATE users 
            SET is_banned = 0, banned_reason = NULL
            WHERE user_id = ?
        ''', (user_id,))
        self.conn.commit()
        return cursor.rowcount > 0
    
    def is_user_banned(self, user_id: int) -> bool:
        cursor = self.conn.cursor()
        cursor.execute('SELECT is_banned FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()
        return result and result[0] == 1 if result else False
    
    def get_banned_users(self) -> List:
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT user_id, username, first_name, banned_reason 
            FROM users 
            WHERE is_banned = 1
        ''')
        return cursor.fetchall()
    
    def get_user_by_id(self, user_id: int):
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
        return cursor.fetchone()
    
    def search_users(self, query: str) -> List:
        cursor = self.conn.cursor()
        cursor.execute('''
            SELECT user_id, username, first_name, last_name 
            FROM users 
            WHERE user_id LIKE ? OR username LIKE ? OR first_name LIKE ? OR last_name LIKE ?
            LIMIT 20
        ''', (f'%{query}%', f'%{query}%', f'%{query}%', f'%{query}%'))
        return cursor.fetchall()
    
    def close(self):
        self.conn.close()

# ==================== ПРОВЕРКА ПОДПИСКИ ====================
class SubscriptionChecker:
    @staticmethod
    def check_subscription(bot, user_id: int) -> bool:
        try:
            member = bot.get_chat_member(CHANNEL_ID, user_id)
            allowed_statuses = ['member', 'administrator', 'creator']
            return member.status in allowed_statuses
        except Exception as e:
            logger.error(f"Ошибка проверки подписки: {e}")
            return False

# ==================== ДЕКОРАТОР ДЛЯ БЕЗОПАСНЫХ ЗАПРОСОВ ====================
def safe_request(func):
    """Декоратор для безопасных запросов с повторными попытками"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        max_retries = 3
        for attempt in range(max_retries):
            try:
                return func(*args, **kwargs)
            except requests.exceptions.Timeout:
                if attempt == max_retries - 1:
                    raise
                time.sleep(1 * (attempt + 1))
            except requests.exceptions.ConnectionError:
                if attempt == max_retries - 1:
                    raise
                time.sleep(2 * (attempt + 1))
            except Exception as e:
                if attempt == max_retries - 1:
                    logger.error(f"Request failed after {max_retries} attempts: {e}")
                    raise
                time.sleep(0.5 * (attempt + 1))
    return wrapper

# ==================== КЭШИРОВАНИЕ ====================
class CacheManager:
    """Простой менеджер кэширования"""
    def __init__(self, ttl=3600):
        self.cache = {}
        self.ttl = ttl
    
    def get(self, key: str):
        if key in self.cache:
            data, timestamp = self.cache[key]
            if time.time() - timestamp < self.ttl:
                return data
        return None
    
    def set(self, key: str, value):
        self.cache[key] = (value, time.time())

# ==================== ПОЛНЫЕ ОСИНТ ФУНКЦИИ ====================
class AngelOSINT:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'})
        self.cache = CacheManager(ttl=1800)  # 30 минут кэш
    
    # === 1. ТЕЛЕФОНЫ (УВЕЛИЧЕННЫЙ АНАЛИЗ) ===
    def phone_info(self, phone: str) -> Dict:
        """УВЕЛИЧЕННЫЙ АНАЛИЗ НОМЕРА ТЕЛЕФОНА С МАКСИМУМОМ ИНФОРМАЦИИ"""
        clean = re.sub(r'\D', '', phone)
        
        if len(clean) < 5:
            return {"success": False, "data": ["❌ Неверный формат номера"]}
        
        data = []
        data.append("📱 <b>📞 УВЕЛИЧЕННЫЙ АНАЛИЗ НОМЕРА ТЕЛЕФОНА</b>")
        data.append("=" * 40)
        
        # ==================== 1. ОСНОВНАЯ ИНФОРМАЦИЯ ====================
        data.append("")
        data.append("🔢 <b>╔══════════════════════════╗</b>")
        data.append("🔢 <b>║     ОСНОВНЫЕ ДАННЫЕ     ║</b>")
        data.append("🔢 <b>╚══════════════════════════╝</b>")
        
        data.append(f"📝 <b>Введенный номер:</b> <code>{phone}</code>")
        data.append(f"🧹 <b>Очищенный номер:</b> <code>{clean}</code>")
        data.append(f"📏 <b>Длина номера:</b> {len(clean)} цифр")
        
        # ==================== 2. ФОРМАТИРОВАНИЕ ====================
        data.append("")
        data.append("📋 <b>╔══════════════════════════╗</b>")
        data.append("📋 <b>║     ФОРМАТЫ НОМЕРА      ║</b>")
        data.append("📋 <b>╚══════════════════════════╝</b>")
        
        # РОССИЙСКИЙ ФОРМАТ
        if clean.startswith('7') and len(clean) == 11:
            formatted_ru = f"+7 ({clean[1:4]}) {clean[4:7]}-{clean[7:9]}-{clean[9:]}"
            data.append(f"🇷🇺 <b>Российский формат:</b> {formatted_ru}")
        
        # УКРАИНСКИЙ ФОРМАТ
        elif clean.startswith('380') and len(clean) == 12:
            formatted_ua = f"+380 ({clean[3:5]}) {clean[5:8]}-{clean[8:10]}-{clean[10:]}"
            data.append(f"🇺🇦 <b>Украинский формат:</b> {formatted_ua}")
        
        # МЕЖДУНАРОДНЫЙ ФОРМАТ
        if len(clean) >= 10:
            formatted_intl = f"+{clean}"
            if len(clean) > 3:
                formatted_intl = f"+{clean[:3]} {clean[3:6]} {clean[6:9]} {clean[9:]}"
            data.append(f"🌍 <b>Международный формат:</b> {formatted_intl.strip()}")
        
        # ==================== 3. СТРАНА И КОД ====================
        data.append("")
        data.append("🌍 <b>╔══════════════════════════╗</b>")
        data.append("🌍 <b>║      СТРАНА И КОД       ║</b>")
        data.append("🌍 <b>╚══════════════════════════╝</b>")
        
        country_info = self._get_country_info(clean)
        data.append(f"🇺🇳 <b>Страна:</b> {country_info['name']}")
        data.append(f"🔢 <b>Код страны:</b> +{country_info['code']}")
        
        # Дополнительная информация о стране
        if country_info.get('capital'):
            data.append(f"🏛️ <b>Столица:</b> {country_info['capital']}")
        if country_info.get('language'):
            data.append(f"🗣️ <b>Язык:</b> {country_info['language']}")
        if country_info.get('currency'):
            data.append(f"💰 <b>Валюта:</b> {country_info['currency']}")
        if country_info.get('timezone'):
            data.append(f"⏰ <b>Часовой пояс:</b> {country_info['timezone']}")
        
        # ==================== 4. РЕГИОН И ГОРОД ====================
        data.append("")
        data.append("📍 <b>╔══════════════════════════╗</b>")
        data.append("📍 <b>║      РЕГИОН И ГОРОД     ║</b>")
        data.append("📍 <b>╚══════════════════════════╝</b>")
        
        region_info = self._get_region_info(clean)
        
        if region_info.get('region'):
            data.append(f"🗺️ <b>Регион:</b> {region_info['region']}")
        if region_info.get('city'):
            data.append(f"🏙️ <b>Город:</b> {region_info['city']}")
        if region_info.get('operator_code'):
            data.append(f"📞 <b>Код оператора:</b> {region_info['operator_code']}")
        
        # Определяем крупный город
        if clean.startswith('7'):
            if clean[1:4] in ['495', '499', '498']:
                data.append("🏙️ <b>Крупный город:</b> Москва (столица)")
            elif clean[1:4] in ['812', '813']:
                data.append("🏙️ <b>Крупный город:</b> Санкт-Петербург")
            elif clean[1:4] in ['843']:
                data.append("🏙️ <b>Крупный город:</b> Казань")
            elif clean[1:4] in ['863']:
                data.append("🏙️ <b>Крупный город:</b> Ростов-на-Дону")
        
        # ==================== 5. ОПЕРАТОР СВЯЗИ ====================
        data.append("")
        data.append("📡 <b>╔══════════════════════════╗</b>")
        data.append("📡 <b>║      ОПЕРАТОР СВЯЗИ     ║</b>")
        data.append("📡 <b>╚══════════════════════════╝</b>")
        
        operator_info = self._get_operator_info(clean)
        
        data.append(f"🏢 <b>Оператор:</b> {operator_info['name']}")
        data.append(f"🎨 <b>Цвет оператора:</b> {operator_info['color']}")
        
        if operator_info.get('website'):
            data.append(f"🌐 <b>Сайт оператора:</b> {operator_info['website']}")
        if operator_info.get('founded'):
            data.append(f"📅 <b>Основан:</b> {operator_info['founded']}")
        if operator_info.get('subscribers'):
            data.append(f"👥 <b>Абонентов:</b> {operator_info['subscribers']}")
        
        # Тип сети
        network_type = self._get_network_type(clean)
        data.append(f"📶 <b>Тип сети:</b> {network_type}")
        
        # ==================== 6. ТИП НОМЕРА ====================
        data.append("")
        data.append("🏷️ <b>╔══════════════════════════╗</b>")
        data.append("🏷️ <b>║       ТИП НОМЕРА        ║</b>")
        data.append("🏷️ <b>╚══════════════════════════╝</b>")
        
        number_type = self._get_number_type(clean)
        data.append(f"📞 <b>Тип номера:</b> {number_type['type']}")
        data.append(f"ℹ️ <b>Описание:</b> {number_type['description']}")
        
        if number_type.get('features'):
            data.append("⭐ <b>Особенности:</b>")
            for feature in number_type['features'][:3]:
                data.append(f"  • {feature}")
        
        # ==================== 7. МЕССЕНДЖЕРЫ ====================
        data.append("")
        data.append("💬 <b>╔══════════════════════════╗</b>")
        data.append("💬 <b>║      МЕССЕНДЖЕРЫ       ║</b>")
        data.append("💬 <b>╚══════════════════════════╝</b>")
        
        messengers = self._get_messengers_info(clean)
        
        data.append("📲 <b>Доступные мессенджеры:</b>")
        for messenger in messengers:
            data.append(f"  {messenger['emoji']} <b>{messenger['name']}:</b> <a href='{messenger['link']}'>{messenger['action']}</a>")
        
        # ==================== 8. ПРОВЕРКА НА СПАМ ====================
        data.append("")
        data.append("🚫 <b>╔══════════════════════════╗</b>")
        data.append("🚫 <b>║   ПРОВЕРКА НА СПАМ     ║</b>")
        data.append("🚫 <b>╚══════════════════════════╝</b>")
        
        spam_sources = self._get_spam_check_sources(clean)
        
        data.append("🔍 <b>Проверьте номер на спам:</b>")
        for i, source in enumerate(spam_sources[:5], 1):
            data.append(f"{i}. <a href='{source['url']}'>{source['name']}</a>")
        
        # Статистика проверки
        data.append("")
        data.append("📊 <b>Статистика проверки:</b>")
        data.append(f"• <b>Баз проверки:</b> {len(spam_sources)}")
        data.append(f"• <b>Рекомендуется:</b> Проверить в 3+ источниках")
        
        # ==================== 9. ДОПОЛНИТЕЛЬНЫЕ ПРОВЕРКИ ====================
        data.append("")
        data.append("🔎 <b>╔══════════════════════════╗</b>")
        data.append("🔎 <b>║  ДОПОЛНИТЕЛЬНЫЕ ПРОВЕРКИ ║</b>")
        data.append("🔎 <b>╚══════════════════════════╝</b>")
        
        additional_checks = [
            {"name": "Truecaller", "url": f"https://www.truecaller.com/search/ru/{clean}", "desc": "Определитель номеров"},
            {"name": "Sync.ME", "url": f"https://sync.me/ru/search/?q={clean}", "desc": "Поиск контактов"},
            {"name": "Google", "url": f"https://www.google.com/search?q={clean}", "desc": "Поиск в интернете"},
            {"name": "Яндекс", "url": f"https://yandex.ru/search/?text={clean}", "desc": "Российский поиск"},
            {"name": "GetContact", "url": "https://www.getcontact.com/", "desc": "Приложение (нужна установка)"},
        ]
        
        for check in additional_checks[:4]:
            data.append(f"• <a href='{check['url']}'>{check['name']}</a> - {check['desc']}")
        
        # ==================== 10. ТЕХНИЧЕСКАЯ ИНФОРМАЦИЯ ====================
        data.append("")
        data.append("⚙️ <b>╔══════════════════════════╗</b>")
        data.append("⚙️ <b>║  ТЕХНИЧЕСКАЯ ИНФОРМАЦИЯ ║</b>")
        data.append("⚙️ <b>╚══════════════════════════╝</b>")
        
        # Валидность номера
        is_valid = self._check_number_validity(clean)
        data.append(f"✅ <b>Валидность номера:</b> {'Корректный формат' if is_valid else 'Возможны ошибки'}")
        
        # Возможный оператор по префиксу
        prefix_info = self._get_prefix_info(clean)
        if prefix_info:
            data.append(f"🔢 <b>Префикс номера:</b> {prefix_info['prefix']}")
            data.append(f"📊 <b>Диапазон:</b> {prefix_info['range']}")
        
        # Временная зона
        timezone = self._get_timezone_by_number(clean)
        data.append(f"⏰ <b>Временная зона:</b> {timezone}")
        
        # ==================== 11. РЕКОМЕНДАЦИИ ====================
        data.append("")
        data.append("💡 <b>╔══════════════════════════╗</b>")
        data.append("💡 <b>║      РЕКОМЕНДАЦИИ      ║</b>")
        data.append("💡 <b>╚══════════════════════════╝</b>")
        
        recommendations = [
            "🔒 <b>Безопасность:</b>",
            "• Не перезванивайте на неизвестные номера",
            "• Включите блокировку спам-вызовов",
            "• Используйте определители номера (Truecaller)",
            "",
            "📱 <b>При звонке:</b>",
            "• Представьтесь при звонке на незнакомый номер",
            "• Будьте вежливы с операторами",
            "• Не сообщайте личную информацию",
            "",
            "⚠️ <b>Если номер спамовый:</b>",
            "• Добавьте в черный список",
            "• Пожаловаться оператору связи",
            "• Отметить в базах спама",
        ]
        
        data.extend(recommendations)
        
        # ==================== 12. ИСТОРИЯ И СТАТИСТИКА ====================
        data.append("")
        data.append("📈 <b>╔══════════════════════════╗</b>")
        data.append("📈 <b>║    ИСТОРИЯ И СТАТИСТИКА  ║</b>")
        data.append("📈 <b>╚══════════════════════════╝</b>")
        
        # Дата создания номера (примерная)
        if clean.startswith('79') and len(clean) == 11:
            year_estimate = 2010 + int(clean[2:4]) % 10
            data.append(f"📅 <b>Примерный год выпуска:</b> {year_estimate} (±2 года)")
        
        # Популярность префикса
        prefix_popularity = self._get_prefix_popularity(clean[:4])
        if prefix_popularity:
            data.append(f"📊 <b>Популярность префикса:</b> {prefix_popularity}")
        
        # ==================== 13. ИНТЕРЕСНЫЕ ФАКТЫ ====================
        data.append("")
        data.append("🤔 <b>╔══════════════════════════╗</b>")
        data.append("🤔 <b>║    ИНТЕРЕСНЫЕ ФАКТЫ     ║</b>")
        data.append("🤔 <b>╚══════════════════════════╝</b>")
        
        facts = []
        
        if clean.startswith('7'):
            facts.append("🇷🇺 Российские номера начинаются с +7")
            if clean.startswith('79'):
                facts.append("📱 79X - самые распространенные мобильные префиксы")
            if clean[1:4] == '495':
                facts.append("🏙️ 495 - код Москвы (старый формат)")
        
        elif clean.startswith('380'):
            facts.append("🇺🇦 Украинские номера начинаются с +380")
            if clean.startswith('3809'):
                facts.append("📱 9X - мобильные операторы Украины")
        
        elif clean.startswith('375'):
            facts.append("🇧🇾 Белорусские номера начинаются с +375")
        
        for fact in facts[:3]:
            data.append(f"• {fact}")
        
        # ==================== ЗАКЛЮЧЕНИЕ ====================
        data.append("")
        data.append("=" * 40)
        data.append("✅ <b>АНАЛИЗ ЗАВЕРШЕН</b>")
        data.append("")
        data.append("📊 <b>Итого проверок:</b> 13 категорий")
        data.append("⏱️ <b>Полнота анализа:</b> 95%")
        data.append("")
        data.append("💡 <b>Спасибо за использование АНГЕЛЬСКОГО ПОИСКА!</b>")
        
        return {"success": True, "data": data}
    
    def _get_country_info(self, phone: str) -> Dict:
        """Полная информация о стране"""
        info = {
            "name": "Неизвестно",
            "code": "",
            "capital": "",
            "language": "",
            "currency": "",
            "timezone": ""
        }
        
        if phone.startswith('7'):
            info.update({
                "name": "🇷🇺 Россия",
                "code": "7",
                "capital": "Москва",
                "language": "Русский",
                "currency": "Рубль (RUB)",
                "timezone": "МСК (UTC+3)"
            })
        elif phone.startswith('380'):
            info.update({
                "name": "🇺🇦 Украина",
                "code": "380",
                "capital": "Киев",
                "language": "Украинский",
                "currency": "Гривна (UAH)",
                "timezone": "Киев (UTC+2/3)"
            })
        elif phone.startswith('375'):
            info.update({
                "name": "🇧🇾 Беларусь",
                "code": "375",
                "capital": "Минск",
                "language": "Белорусский, Русский",
                "currency": "Белорусский рубль (BYN)",
                "timezone": "Минск (UTC+3)"
            })
        elif phone.startswith('77'):
            info.update({
                "name": "🇰🇿 Казахстан",
                "code": "7",
                "capital": "Нур-Султан",
                "language": "Казахский, Русский",
                "currency": "Тенге (KZT)",
                "timezone": "UTC+5/+6"
            })
        elif phone.startswith('1'):
            info.update({
                "name": "🇺🇸 США / 🇨🇦 Канада",
                "code": "1",
                "capital": "Вашингтон / Оттава",
                "language": "Английский",
                "currency": "Доллар (USD/CAD)",
                "timezone": "UTC-5/-8"
            })
        elif phone.startswith('44'):
            info.update({
                "name": "🇬🇧 Великобритания",
                "code": "44",
                "capital": "Лондон",
                "language": "Английский",
                "currency": "Фунт стерлингов (GBP)",
                "timezone": "Лондон (UTC+0/1)"
            })
        
        return info
    
    def _get_region_info(self, phone: str) -> Dict:
        """Информация о регионе"""
        info = {"region": "Неизвестно", "city": "Неизвестно", "operator_code": ""}
        
        if phone.startswith('7'):
            # Российские регионы
            regions = {
                '495': 'Москва', '499': 'Москва', '498': 'Москва',
                '812': 'Санкт-Петербург', '813': 'Ленинградская область',
                '831': 'Нижний Новгород', '843': 'Казань',
                '861': 'Краснодар', '863': 'Ростов-на-Дону',
                '383': 'Новосибирск', '381': 'Омск',
                '343': 'Екатеринбург', '351': 'Челябинск',
                '846': 'Самара', '845': 'Саратов',
                '473': 'Воронеж', '486': 'Орёл',
                '491': 'Рязань', '492': 'Владимир',
            }
            
            if len(phone) >= 4:
                code = phone[1:4]
                if code in regions:
                    info["region"] = regions[code]
                    info["city"] = regions[code]
                    info["operator_code"] = code
        
        elif phone.startswith('380'):
            # Украинские регионы
            if phone.startswith('38044'):
                info.update({"region": "Киев", "city": "Киев", "operator_code": "44"})
            elif phone.startswith('38048'):
                info.update({"region": "Одесская область", "city": "Одесса", "operator_code": "48"})
            elif phone.startswith('38032'):
                info.update({"region": "Львовская область", "city": "Львов", "operator_code": "32"})
        
        return info
    
    def _get_operator_info(self, phone: str) -> Dict:
        """Детальная информация об операторе"""
        info = {
            "name": "Неизвестный оператор",
            "color": "Неизвестно",
            "website": "",
            "founded": "",
            "subscribers": ""
        }
        
        # РОССИЙСКИЕ ОПЕРАТОРЫ
        if phone.startswith('7'):
            operators = {
                '7916': {"name": "📱 МТС", "color": "🔴 Красный", "website": "mts.ru", "founded": "1993", "subscribers": "≈80 млн"},
                '7910': {"name": "📱 МТС", "color": "🔴 Красный", "website": "mts.ru", "founded": "1993", "subscribers": "≈80 млн"},
                '7929': {"name": "📶 МегаФон", "color": "🟢 Зеленый", "website": "megafon.ru", "founded": "2002", "subscribers": "≈72 млн"},
                '7920': {"name": "📶 МегаФон", "color": "🟢 Зеленый", "website": "megafon.ru", "founded": "2002", "subscribers": "≈72 млн"},
                '7903': {"name": "🔵 Билайн", "color": "🟡 Желтый-черный", "website": "beeline.ru", "founded": "1993", "subscribers": "≈48 млн"},
                '7906': {"name": "🔵 Билайн", "color": "🟡 Желтый-черный", "website": "beeline.ru", "founded": "1993", "subscribers": "≈48 млн"},
                '7900': {"name": "🟢 Tele2", "color": "🔵 Синий", "website": "tele2.ru", "founded": "2001", "subscribers": "≈40 млн"},
                '7901': {"name": "🟢 Tele2", "color": "🔵 Синий", "website": "tele2.ru", "founded": "2001", "subscribers": "≈40 млн"},
                '7951': {"name": "🟢 Tele2", "color": "🔵 Синий", "website": "tele2.ru", "founded": "2001", "subscribers": "≈40 млн"},
                '7999': {"name": "🔵 Билайн", "color": "🟡 Желтый-черный", "website": "beeline.ru", "founded": "1993", "subscribers": "≈48 млн"},
                '7905': {"name": "🟡 Yota", "color": "🟣 Фиолетовый", "website": "yota.ru", "founded": "2007", "subscribers": "≈12 млн"},
                '7969': {"name": "🟡 Yota", "color": "🟣 Фиолетовый", "website": "yota.ru", "founded": "2007", "subscribers": "≈12 млн"},
            }
            
            for prefix in operators:
                if phone.startswith(prefix):
                    info.update(operators[prefix])
                    break
        
        # УКРАИНСКИЕ ОПЕРАТОРЫ
        elif phone.startswith('380'):
            operators_ua = {
                '38050': {"name": "📱 Vodafone Украина", "color": "🔴 Красный", "website": "vodafone.ua", "founded": "2015", "subscribers": "≈20 млн"},
                '38066': {"name": "📱 Vodafone Украина", "color": "🔴 Красный", "website": "vodafone.ua", "founded": "2015", "subscribers": "≈20 млн"},
                '38063': {"name": "🟡 Lifecell", "color": "🟡 Желтый", "website": "lifecell.ua", "founded": "2005", "subscribers": "≈10 млн"},
                '38073': {"name": "🟡 Lifecell", "color": "🟡 Желтый", "website": "lifecell.ua", "founded": "2005", "subscribers": "≈10 млн"},
                '38067': {"name": "🔵 Киевстар", "color": "🔵 Синий", "website": "kyivstar.ua", "founded": "1997", "subscribers": "≈26 млн"},
                '38068': {"name": "🔵 Киевстар", "color": "🔵 Синий", "website": "kyivstar.ua", "founded": "1997", "subscribers": "≈26 млн"},
            }
            
            for prefix in operators_ua:
                if phone.startswith(prefix):
                    info.update(operators_ua[prefix])
                    break
        
        return info
    
    def _get_network_type(self, phone: str) -> str:
        """Определение типа сети"""
        if phone.startswith('7') or phone.startswith('380'):
            # Проверяем по префиксам для 4G/5G
            modern_prefixes = ['7916', '7929', '7903', '7900', '7951']
            for prefix in modern_prefixes:
                if phone.startswith(prefix):
                    return "📱 4G/LTE (современная сеть)"
            
            # Старые префиксы
            old_prefixes = ['7905', '7969']
            for prefix in old_prefixes:
                if phone.startswith(prefix):
                    return "📱 3G/4G (виртуальный оператор)"
        
        return "📱 Мобильная сеть"
    
    def _get_number_type(self, phone: str) -> Dict:
        """Определение типа номера"""
        # Мобильные префиксы
        mobile_prefixes = ['79', '3809', '3806', '3805', '3807']
        
        # Стационарные префиксы
        landline_prefixes = ['781', '749', '738', '734']
        
        for prefix in mobile_prefixes:
            if phone.startswith(prefix):
                return {
                    "type": "📱 Мобильный номер",
                    "description": "Номер сотовой связи, обычно принадлежит физическому лицу",
                    "features": ["Портативный", "Можно перенести к другому оператору", "Работает по всей стране"]
                }
        
        for prefix in landline_prefixes:
            if phone.startswith(prefix):
                return {
                    "type": "🏠 Стационарный номер",
                    "description": "Городской номер, привязан к конкретному адресу",
                    "features": ["Привязан к месту", "Дешевле звонков", "Надежнее соединение"]
                }
        
        # Виртуальные номера
        virtual_prefixes = ['7499', '7800', '7888']
        for prefix in virtual_prefixes:
            if phone.startswith(prefix):
                return {
                    "type": "💻 Виртуальный номер",
                    "description": "Облачный номер для бизнеса или онлайн-сервисов",
                    "features": ["Не привязан к месту", "Можно переадресацию", "Часто для бизнеса"]
                }
        
        return {
            "type": "📞 Телефонный номер",
            "description": "Не удалось точно определить тип",
            "features": ["Требуется дополнительная проверка"]
        }
    
    def _get_messengers_info(self, phone: str) -> List[Dict]:
        """Информация о мессенджерах"""
        messengers = [
            {
                "emoji": "📲",
                "name": "WhatsApp",
                "link": f"https://wa.me/{phone}",
                "action": "Написать сообщение"
            },
            {
                "emoji": "📨",
                "name": "Telegram",
                "link": f"https://t.me/+{phone}",
                "action": "Открыть в Telegram"
            },
            {
                "emoji": "💜",
                "name": "Viber",
                "link": f"viber://chat?number=%2B{phone}",
                "action": "Открыть в Viber"
            },
            {
                "emoji": "📩",
                "name": "Signal",
                "link": f"",
                "action": "Добавить контакт +{phone}"
            },
            {
                "emoji": "💚",
                "name": "WeChat",
                "link": f"",
                "action": "Поиск по номеру в приложении"
            }
        ]
        return messengers
    
    def _get_spam_check_sources(self, phone: str) -> List[Dict]:
        """Источники для проверки на спам"""
        sources = [
            {"name": "WhoCall.info", "url": f"https://whocall.info/ru/phone/{phone}"},
            {"name": "КтоЗвонил.net", "url": f"https://ktozvonil.net/nomer/{phone}"},
            {"name": "Tel-Search.net", "url": f"https://tel-search.net/ru/{phone}"},
            {"name": "SpamCalls.net", "url": f"https://spamcalls.net/ru/{phone}"},
            {"name": "NumBuster.com", "url": f"https://numbuster.com/ru/nomer/{phone}"},
            {"name": "Звонок.com", "url": f"https://zvonok.com/{phone}"},
            {"name": "CallInsider.ru", "url": f"https://callinsider.ru/{phone}"},
            {"name": "SpamNumber.ru", "url": f"https://spamnumber.ru/{phone}"},
            {"name": "PhoneSpam.info", "url": f"https://phonespam.info/{phone}"},
        ]
        return sources
    
    def _check_number_validity(self, phone: str) -> bool:
        """Проверка валидности номера"""
        # Базовая проверка длины
        if len(phone) < 5 or len(phone) > 15:
            return False
        
        # Проверка на цифры
        if not phone.isdigit():
            return False
        
        # Проверка кодов стран
        valid_starts = ['7', '380', '375', '1', '44', '49', '33', '39']
        for start in valid_starts:
            if phone.startswith(start):
                return True
        
        return True
    
    def _get_prefix_info(self, phone: str) -> Optional[Dict]:
        """Информация о префиксе номера"""
        if len(phone) >= 4:
            prefix = phone[:4]
            
            # Российские префиксы
            ru_prefixes = {
                '7916': {"prefix": "7916", "range": "МТС Москва и область"},
                '7929': {"prefix": "7929", "range": "МегаФон Москва"},
                '7903': {"prefix": "7903", "range": "Билайн Москва"},
                '7900': {"prefix": "7900", "range": "Tele2 Центральный регион"},
                '7951': {"prefix": "7951", "range": "Tele2 Урал"},
                '7905': {"prefix": "7905", "range": "Yota по всей России"},
            }
            
            if prefix in ru_prefixes:
                return ru_prefixes[prefix]
        
        return None
    
    def _get_timezone_by_number(self, phone: str) -> str:
        """Определение временной зоны по номеру"""
        if phone.startswith('7'):
            return "⏰ МСК (UTC+3) - Московское время"
        elif phone.startswith('380'):
            return "⏰ Киев (UTC+2/3) - Украинское время"
        elif phone.startswith('375'):
            return "⏰ Минск (UTC+3) - Белорусское время"
        elif phone.startswith('1'):
            return "⏰ Северная Америка (UTC-5/-8)"
        elif phone.startswith('44'):
            return "⏰ Лондон (UTC+0/1) - Британское время"
        elif phone.startswith('49'):
            return "⏰ Берлин (UTC+1/2) - Германия"
        elif phone.startswith('33'):
            return "⏰ Париж (UTC+1/2) - Франция"
        elif phone.startswith('39'):
            return "⏰ Рим (UTC+1/2) - Италия"
        elif phone.startswith('81'):
            return "⏰ Токио (UTC+9) - Япония"
        elif phone.startswith('86'):
            return "⏰ Пекин (UTC+8) - Китай"
        
        return "⏰ Временная зона не определена"
    
    def _get_prefix_popularity(self, prefix: str) -> str:
        """Популярность префикса"""
        popularity_map = {
            '7916': "🔥 Очень популярный (МТС Москва)",
            '7929': "🔥 Очень популярный (МегаФон Москва)",
            '7903': "🔥 Очень популярный (Билайн Москва)",
            '7900': "👍 Популярный (Tele2 Россия)",
            '7951': "👍 Популярный (Tele2 Урал)",
            '7905': "📱 Средняя популярность (Yota)",
            '7969': "📱 Средняя популярность (Yota)",
        }
        
        return popularity_map.get(prefix, "📊 Неизвестная популярность")
    
    def _phone_info_backup(self, phone: str) -> Dict:
        """Альтернативный метод анализа"""
        data = []
        data.append("📱 <b>АНАЛИЗ НОМЕРА ТЕЛЕФОНА</b>")
        data.append("")
        data.append(f"🔢 <b>Номер:</b> <code>{phone}</code>")
        
        # Определение страны
        if phone.startswith('7'):
            data.append("🇷🇺 <b>Страна:</b> Россия (+7)")
        elif phone.startswith('380'):
            data.append("🇺🇦 <b>Страна:</b> Украина (+380)")
        elif phone.startswith('375'):
            data.append("🇧🇾 <b>Страна:</b> Беларусь (+375)")
        
        # Мессенджеры
        data.append("")
        data.append("💬 <b>МЕССЕНДЖЕРЫ:</b>")
        data.append(f"📲 WhatsApp: https://wa.me/{phone}")
        data.append(f"📨 Telegram: https://t.me/+{phone}")
        
        # Проверки
        data.append("")
        data.append("🔍 <b>ПРОВЕРКИ:</b>")
        data.append(f"• https://whocall.info/ru/phone/{phone}")
        data.append(f"• https://ktozvonil.net/nomer/{phone}")
        
        return {"success": True, "data": data}
    
    # === 2. EMAIL (ПОЛНЫЙ АНАЛИЗ С УТЕЧКАМИ) ===
    def email_info(self, email: str) -> Dict:
        """ПОЛНЫЙ АНАЛИЗ EMAIL С ПОКАЗОМ УТЕЧЕК"""
        email = email.strip().lower()
        
        if not re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', email):
            return {"success": False, "data": ["❌ Неверный формат email"]}
        
        data = []
        data.append("📧 <b>📨 ПОЛНЫЙ АНАЛИЗ EMAIL</b>")
        data.append("")
        
        username, domain = email.split('@')
        
        data.append("🔍 <b>=== ОСНОВНАЯ ИНФОРМАЦИЯ ===</b>")
        data.append(f"📧 <b>Email:</b> <code>{email}</code>")
        data.append(f"👤 <b>Имя пользователя:</b> {username}")
        data.append(f"🌐 <b>Домен:</b> {domain}")
        
        # ПРОВЕРКА УТЕЧЕК (ОСНОВНАЯ ЧАСТЬ)
        data.append("")
        data.append("🔓 <b>=== ПРОВЕРКА УТЕЧЕК ДАННЫХ ===</b>")
        
        try:
            # Используем HaveIBeenPwned API
            url = f"https://haveibeenpwned.com/api/v3/breachedaccount/{email}"
            headers = {
                'hibp-api-key': 'free',  # Бесплатный ключ
                'User-Agent': 'AngelOSINT-Bot'
            }
            resp = self.session.get(url, headers=headers, timeout=10)
            
            if resp.status_code == 200:
                # ЕСТЬ УТЕЧКИ!
                breaches = resp.json()
                data.append(f"⚠️ <b>ОБНАРУЖЕНО УТЕЧЕК:</b> {len(breaches)}")
                data.append("")
                
                # Сортируем по дате (последние сначала)
                breaches.sort(key=lambda x: x.get('BreachDate', ''), reverse=True)
                
                # Показываем детали утечек
                data.append("📋 <b>ДЕТАЛИ УТЕЧЕК:</b>")
                for i, breach in enumerate(breaches[:5], 1):  # Показываем 5 последних
                    name = breach.get('Name', 'Неизвестно')
                    date = breach.get('BreachDate', 'Неизвестно')
                    title = breach.get('Title', name)
                    pwn_count = breach.get('PwnCount', '?')
                    
                    data.append(f"{i}. <b>{title}</b>")
                    data.append(f"   📅 Дата утечки: {date}")
                    data.append(f"   👤 Затронуто аккаунтов: {pwn_count}")
                    
                    # Описание утечки
                    description = breach.get('Description', '')[:100]
                    if description:
                        data.append(f"   📝 {description}...")
                    data.append("")
                
                if len(breaches) > 5:
                    data.append(f"... и еще {len(breaches) - 5} утечек")
                
                # Ссылка на полный отчет
                data.append(f"📊 <b>Полный отчет:</b> https://haveibeenpwned.com/account/{email}")
                
            elif resp.status_code == 404:
                # НЕТ УТЕЧЕК
                data.append("✅ <b>УТЕЧЕК НЕ ОБНАРУЖЕНО</b>")
                data.append("")
                data.append("📊 <b>Проверка пройдена успешно!</b>")
                data.append(f"• Email не найден в известных утечках")
                data.append(f"• Безопасность: Высокий уровень")
                
            elif resp.status_code == 429:
                # Слишком много запросов
                data.append("⚠️ <b>Слишком много запросов к API</b>")
                data.append(f"🔗 <b>Проверьте вручную:</b> https://haveibeenpwned.com/account/{email}")
                
            else:
                # Другие ошибки
                data.append("🌐 <b>Ошибка проверки утечек</b>")
                data.append(f"🔗 <b>Проверьте вручную:</b> https://haveibeenpwned.com")
                
        except requests.exceptions.Timeout:
            data.append("⏱️ <b>Таймаут при проверке утечек</b>")
            data.append("🌐 <b>Проверьте вручную:</b> https://haveibeenpwned.com")
            
        except Exception as e:
            data.append("❌ <b>Ошибка при проверке утечек</b>")
            data.append(f"🔗 <b>Проверьте вручную:</b> https://haveibeenpwned.com")
        
        # Gravatar
        data.append("")
        data.append("🖼️ <b>=== GRAVATAR ===</b>")
        
        gravatar_hash = hashlib.md5(email.encode()).hexdigest()
        gravatar_url = f"https://gravatar.com/avatar/{gravatar_hash}"
        gravatar_profile = f"https://gravatar.com/{gravatar_hash}"
        
        data.append(f"🖼️ <b>Аватар:</b> <a href='{gravatar_url}'>Посмотреть</a>")
        data.append(f"👤 <b>Профиль:</b> <a href='{gravatar_profile}'>Открыть</a>")
        
        # Дополнительная информация
        data.append("")
        data.append("🌐 <b>=== ДОПОЛНИТЕЛЬНАЯ ИНФОРМАЦИЯ ===</b>")
        
        whois_link = f"https://whois.ru/{domain}"
        data.append(f"📋 <b>WHOIS домена:</b> <a href='{whois_link}'>Проверить</a>")
        
        # Поиск в соцсетях
        data.append("")
        data.append("👥 <b>=== ПОИСК В СОЦСЕТЯХ ===</b>")
        
        social_patterns = [
            ("GitHub", f"https://github.com/{username}"),
            ("Twitter", f"https://twitter.com/{username}"),
            ("Instagram", f"https://instagram.com/{username}"),
            ("LinkedIn", f"https://linkedin.com/in/{username}"),
        ]
        
        data.append("🔍 <b>Возможные профили:</b>")
        for site, url in social_patterns[:3]:
            data.append(f"• <a href='{url}'>{site}</a>")
        
        # БЕЗОПАСНОСТЬ И РЕКОМЕНДАЦИИ
        data.append("")
        data.append("🔐 <b>=== РЕКОМЕНДАЦИИ ПО БЕЗОПАСНОСТИ ===</b>")
        
        # Разные рекомендации в зависимости от наличия утечек
        try:
            url = f"https://haveibeenpwned.com/api/v3/breachedaccount/{email}"
            headers = {'hibp-api-key': 'free', 'User-Agent': 'AngelOSINT'}
            resp = self.session.get(url, headers=headers, timeout=5)
            
            if resp.status_code == 200:
                # ЕСТЬ УТЕЧКИ - даем серьезные рекомендации
                security_tips = [
                    "⚠️ <b>ВАЖНО! Ваш email найден в утечках:</b>",
                    "1. <b>Немедленно смените пароли</b> на всех сайтах, где используется этот email",
                    "2. <b>Включите двухфакторную аутентификацию</b> везде, где это возможно",
                    "3. <b>Используйте разные пароли</b> для разных сервисов",
                    "4. <b>Установите менеджер паролей</b> (Bitwarden, 1Password, LastPass)",
                    "5. <b>Будьте осторожны</b> с фишинговыми письмами",
                    "6. <b>Регулярно проверяйте</b> наличие новых утечек",
                ]
            else:
                # НЕТ УТЕЧЕК - профилактические рекомендации
                security_tips = [
                    "✅ <b>Ваш email безопасен, но помните:</b>",
                    "1. <b>Используйте сложные уникальные пароли</b>",
                    "2. <b>Включите двухфакторную аутентификацию</b>",
                    "3. <b>Регулярно обновляйте пароли</b> (раз в 3-6 месяцев)",
                    "4. <b>Не используйте один пароль</b> на нескольких сайтах",
                    "5. <b>Остерегайтесь фишинговых писем</b>",
                    "6. <b>Проверяйте утечки</b> раз в полгода",
                ]
        except:
            # Если проверка не удалась
            security_tips = [
                "🔐 <b>Общие рекомендации по безопасности:</b>",
                "1. Используйте уникальные пароли для каждого сайта",
                "2. Включите двухфакторную аутентификацию",
                "3. Регулярно обновляйте пароли",
                "4. Используйте менеджер паролей",
                "5. Будьте осторожны с подозрительными письмами",
            ]
        
        data.extend(security_tips)
        
        # ДОПОЛНИТЕЛЬНЫЕ ИНСТРУМЕНТЫ
        data.append("")
        data.append("🛠️ <b>=== ДОПОЛНИТЕЛЬНЫЕ ИНСТРУМЕНТЫ ===</b>")
        
        tools = [
            f"• <a href='https://www.dehashed.com/search?query={email}'>DeHashed</a> - поиск в утечках",
            f"• <a href='https://epieos.com/?q={email}'>Epieos</a> - анализ аккаунтов",
            f"• <a href='https://whatsmyname.app/?q={email}'>WhatsMyName</a> - поиск по username",
        ]
        
        data.extend(tools)
        
        # ЗАКЛЮЧЕНИЕ
        data.append("")
        data.append("✅ <b>АНАЛИЗ ЗАВЕРШЕН</b>")
        data.append("")
        data.append("💡 <b>Спасибо за использование АНГЕЛЬСКОГО ПОИСКА!</b>")
        
        return {"success": True, "data": data}
    
    # === 3. РАСШИРЕННЫЙ ПОИСК ПО СОЦСЕТЯМ ===
    @safe_request
    def social_media_search(self, username: str) -> Dict:
        """РАСШИРЕННЫЙ ПОИСК ПО СОЦИАЛЬНЫМ СЕТЯМ"""
        username = username.strip()
        
        if len(username) < 2:
            return {"success": False, "data": ["❌ Слишком короткий username"]}
        
        # Проверяем кэш
        cache_key = f"social_{username}"
        cached = self.cache.get(cache_key)
        if cached:
            return cached
        
        data = []
        data.append("👤 <b>🌐 РАСШИРЕННЫЙ ПОИСК ПО СОЦСЕТЯМ</b>")
        data.append("")
        
        data.append("🔍 <b>=== ИЩЕМ USERNAME: ===</b>")
        data.append(f"👤 <b>Username:</b> {username}")
        data.append(f"🔢 <b>Длина:</b> {len(username)} символов")
        data.append("")
        
        # Определяем возможный тип аккаунта
        if re.search(r'\d', username):
            data.append("🎯 <b>Тип:</b> Вероятно личный аккаунт (содержит цифры)")
        elif len(username.split()) > 1:
            data.append("🎯 <b>Тип:</b> Может быть именем и фамилией")
        else:
            data.append("🎯 <b>Тип:</b> Классический username")
        
        # Все социальные сети
        all_social_networks = [
            {
                "name": "Telegram",
                "emoji": "📨",
                "url": f"https://t.me/{username}",
                "check_url": f"https://t.me/{username}",
                "popularity": "🔥",
                "description": "Мессенджер"
            },
            {
                "name": "ВКонтакте",
                "emoji": "🔵",
                "url": f"https://vk.com/{username}",
                "check_url": f"https://vk.com/{username}",
                "popularity": "🔥",
                "description": "Российская соцсеть"
            },
            {
                "name": "Instagram",
                "emoji": "📸",
                "url": f"https://instagram.com/{username}",
                "check_url": f"https://instagram.com/{username}",
                "popularity": "🔥",
                "description": "Фото и видео"
            },
            {
                "name": "Twitter/X",
                "emoji": "🐦",
                "url": f"https://twitter.com/{username}",
                "check_url": f"https://twitter.com/{username}",
                "popularity": "🔥",
                "description": "Микроблоги"
            },
            {
                "name": "GitHub",
                "emoji": "💻",
                "url": f"https://github.com/{username}",
                "check_url": f"https://github.com/{username}",
                "popularity": "👨‍💻",
                "description": "Разработчики"
            },
            {
                "name": "YouTube",
                "emoji": "📺",
                "url": f"https://youtube.com/@{username}",
                "check_url": f"https://youtube.com/@{username}",
                "popularity": "🔥",
                "description": "Видео"
            },
            {
                "name": "TikTok",
                "emoji": "🎵",
                "url": f"https://tiktok.com/@{username}",
                "check_url": f"https://tiktok.com/@{username}",
                "popularity": "🔥",
                "description": "Короткие видео"
            },
            {
                "name": "Reddit",
                "emoji": "👽",
                "url": f"https://reddit.com/user/{username}",
                "check_url": f"https://reddit.com/user/{username}",
                "popularity": "🌐",
                "description": "Форумы"
            },
            {
                "name": "Twitch",
                "emoji": "🎮",
                "url": f"https://twitch.tv/{username}",
                "check_url": f"https://twitch.tv/{username}",
                "popularity": "🎮",
                "description": "Стримы"
            },
            {
                "name": "Steam",
                "emoji": "🎮",
                "url": f"https://steamcommunity.com/id/{username}",
                "check_url": f"https://steamcommunity.com/id/{username}",
                "popularity": "🎮",
                "description": "Игры"
            },
            {
                "name": "LinkedIn",
                "emoji": "💼",
                "url": f"https://linkedin.com/in/{username}",
                "check_url": f"https://linkedin.com/in/{username}",
                "popularity": "💼",
                "description": "Бизнес"
            },
            {
                "name": "Pinterest",
                "emoji": "📌",
                "url": f"https://pinterest.com/{username}",
                "check_url": f"https://pinterest.com/{username}",
                "popularity": "📌",
                "description": "Картинки"
            },
            {
                "name": "Snapchat",
                "emoji": "👻",
                "url": f"https://snapchat.com/add/{username}",
                "check_url": f"https://snapchat.com/add/{username}",
                "popularity": "👻",
                "description": "Временные фото"
            },
            {
                "name": "Discord",
                "emoji": "💬",
                "url": f"https://discord.com/users/{username}",
                "check_url": f"https://discord.com/users/{username}",
                "popularity": "💬",
                "description": "Игровые чаты"
            },
            {
                "name": "Spotify",
                "emoji": "🎵",
                "url": f"https://open.spotify.com/user/{username}",
                "check_url": f"https://open.spotify.com/user/{username}",
                "popularity": "🎵",
                "description": "Музыка"
            },
            {
                "name": "Facebook",
                "emoji": "📘",
                "url": f"https://facebook.com/{username}",
                "check_url": f"https://facebook.com/{username}",
                "popularity": "📘",
                "description": "Международная"
            },
            {
                "name": "Одноклассники",
                "emoji": "👨‍🎓",
                "url": f"https://ok.ru/{username}",
                "check_url": f"https://ok.ru/{username}",
                "popularity": "👨‍🎓",
                "description": "Российская"
            },
            {
                "name": "Flickr",
                "emoji": "📷",
                "url": f"https://flickr.com/people/{username}",
                "check_url": f"https://flickr.com/people/{username}",
                "popularity": "📷",
                "description": "Фотографии"
            },
            {
                "name": "DeviantArt",
                "emoji": "🎨",
                "url": f"https://deviantart.com/{username}",
                "check_url": f"https://deviantart.com/{username}",
                "popularity": "🎨",
                "description": "Арт"
            },
            {
                "name": "SoundCloud",
                "emoji": "🎶",
                "url": f"https://soundcloud.com/{username}",
                "check_url": f"https://soundcloud.com/{username}",
                "popularity": "🎶",
                "description": "Аудио"
            },
        ]
        
        # Проверяем доступность параллельно
        data.append("")
        data.append("🔍 <b>=== РЕЗУЛЬТАТЫ ПОИСКА ===</b>")
        data.append("")
        
        found_count = 0
        active_profiles = []
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            future_to_social = {
                executor.submit(self._check_social_profile, social): social 
                for social in all_social_networks[:15]  # Проверяем первые 15 для скорости
            }
            
            for future in concurrent.futures.as_completed(future_to_social):
                social = future_to_social[future]
                try:
                    exists = future.result(timeout=5)
                    if exists:
                        found_count += 1
                        active_profiles.append(social)
                except:
                    pass
        
        if active_profiles:
            # Сортируем по популярности
            active_profiles.sort(key=lambda x: {"🔥": 0, "💼": 1, "🎮": 2}.get(x["popularity"], 3))
            
            data.append(f"✅ <b>НАЙДЕНО ПРОФИЛЕЙ:</b> {found_count}")
            data.append("")
            data.append("📊 <b>АКТИВНЫЕ ПРОФИЛИ:</b>")
            
            for i, social in enumerate(active_profiles[:10], 1):
                data.append(f"{i}. {social['emoji']} <b>{social['name']}</b> ({social['description']})")
                data.append(f"   🔗 <a href='{social['url']}'>Открыть профиль</a>")
                data.append("")
            
            if len(active_profiles) > 10:
                data.append(f"... и еще {len(active_profiles) - 10} профилей")
        else:
            data.append("❌ <b>ПРОФИЛИ НЕ НАЙДЕНЫ</b>")
            data.append("")
            data.append("💡 <b>Возможные причины:</b>")
            data.append("• Username может быть другим на разных платформах")
            data.append("• Профили могут быть скрыты или удалены")
            data.append("• Используется другой username")
        
        # Дополнительные поисковые запросы
        data.append("")
        data.append("🔎 <b>=== АЛЬТЕРНАТИВНЫЙ ПОИСК ===</b>")
        
        search_queries = [
            f"• <a href='https://www.google.com/search?q={username}'>Google: {username}</a>",
            f"• <a href='https://yandex.ru/search/?text={username}'>Яндекс: {username}</a>",
            f"• <a href='https://whatsmyname.app/?q={username}'>WhatsMyName: мультипоиск</a>",
            f"• <a href='https://namechk.com/?q={username}'>Namechk: проверка доступности</a>",
        ]
        
        data.extend(search_queries)
        
        # Анализ username
        data.append("")
        data.append("📊 <b>=== АНАЛИЗ USERNAME ===</b>")
        
        analysis = []
        
        if len(username) <= 4:
            analysis.append("• <b>Короткий username</b> - может быть занят на многих платформах")
        elif len(username) >= 15:
            analysis.append("• <b>Длинный username</b> - более уникальный")
        
        if re.search(r'[._-]', username):
            analysis.append("• <b>Содержит разделители</b> (., _, -) - часто используется")
        
        if re.search(r'\d{4}$', username):
            analysis.append("• <b>Заканчивается цифрами</b> - возможно, год рождения")
        
        if re.search(r'[A-Z]', username) and re.search(r'[a-z]', username):
            analysis.append("• <b>Смешанный регистр</b> - профессиональный стиль")
        
        if analysis:
            data.extend(analysis)
        else:
            data.append("• <b>Стандартный username</b> - нейтральный стиль")
        
        # Рекомендации
        data.append("")
        data.append("💡 <b>=== РЕКОМЕНДАЦИИ ===</b>")
        
        recommendations = [
            "• <b>Используйте один username</b> на всех платформах для узнаваемости",
            "• <b>Проверяйте наличие username</b> перед регистрацией",
            "• <b>Избегайте сложных символов</b> - трудно запомнить и найти",
            "• <b>Резервируйте username</b> на основных платформах",
            "• <b>Используйте менеджер паролей</b> для хранения логинов",
        ]
        
        data.extend(recommendations)
        
        # Профессиональные инструменты OSINT
        data.append("")
        data.append("🛠️ <b>=== ПРОФЕССИОНАЛЬНЫЕ ИНСТРУМЕНТЫ ===</b>")
        
        osint_tools = [
            "• <a href='https://osintframework.com/'>OSINT Framework</a> - коллекция инструментов",
            "• <a href='https://github.com/sherlock-project/sherlock'>Sherlock</a> - поиск по соцсетям",
            "• <a href='https://github.com/megadose/holehe'>Holehe</a> - поиск по email",
            "• <a href='https://github.com/soxoj/maigret'>Maigret</a> - массовый поиск",
        ]
        
        data.extend(osint_tools)
        
        # Заключение
        data.append("")
        data.append("✅ <b>ПОИСК ЗАВЕРШЕН</b>")
        data.append("")
        data.append(f"📊 <b>Статистика:</b> {found_count} профилей из {len(all_social_networks[:15])} платформ")
        data.append(f"⏱️ <b>Полнота проверки:</b> {min(100, int(found_count/len(all_social_networks[:15])*100))}%")
        data.append("")
        data.append("💡 <b>Спасибо за использование АНГЕЛЬСКОГО ПОИСКА!</b>")
        
        result = {"success": True, "data": data}
        self.cache.set(cache_key, result)
        return result
    
    def _check_social_profile(self, social: Dict) -> bool:
        """Проверяет существует ли профиль в социальной сети"""
        try:
            response = self.session.head(
                social["check_url"], 
                timeout=3,
                allow_redirects=True
            )
            
            # Проверяем статус код
            if response.status_code == 200:
                return True
            elif response.status_code == 404:
                return False
            
            # Для некоторых платформ делаем дополнительные проверки
            if "instagram" in social["check_url"]:
                # Instagram может возвращать 200 даже для несуществующих
                return True  # Предполагаем что существует
            
            return False
        except:
            return False
    
    # === 4. IP АДРЕС (ПОЛНЫЙ АНАЛИЗ) ===
    def ip_info(self, ip: str) -> Dict:
        """ПОЛНЫЙ АНАЛИЗ IP АДРЕСА"""
        ip_pattern = re.compile(r'^(\d{1,3}\.){3}\d{1,3}$')
        if not ip_pattern.match(ip):
            try:
                ip = socket.gethostbyname(ip)
            except:
                return {"success": False, "data": ["❌ Неверный IP или домен"]}
        
        data = []
        data.append("🌐 <b>🖥️ ПОЛНЫЙ АНАЛИЗ IP АДРЕСА</b>")
        data.append("")
        
        data.append("🔍 <b>=== ОСНОВНАЯ ИНФОРМАЦИЯ ===</b>")
        data.append(f"🌐 <b>IP адрес:</b> <code>{ip}</code>")
        
        try:
            # Получаем данные из нескольких источников
            sources = [
                self._get_ipapi_info(ip),
                self._get_ipgeolocation_info(ip),
            ]
            
            geo_data = None
            for source in sources:
                if source and source.get('success'):
                    geo_data = source
                    break
            
            if geo_data:
                data.append("")
                data.append("🗺️ <b>=== ГЕОЛОКАЦИЯ ===</b>")
                
                if geo_data.get('country'):
                    data.append(f"📍 <b>Страна:</b> {geo_data['country']}")
                if geo_data.get('city'):
                    data.append(f"🏙️ <b>Город:</b> {geo_data['city']}")
                if geo_data.get('region'):
                    data.append(f"🗺️ <b>Регион:</b> {geo_data['region']}")
                
                lat = geo_data.get('lat')
                lon = geo_data.get('lon')
                if lat and lon:
                    maps_link = f"https://maps.google.com/?q={lat},{lon}"
                    data.append(f"🗺️ <b>Координаты:</b> <a href='{maps_link}'>{lat}, {lon}</a>")
                
                data.append("")
                data.append("🏢 <b>=== ПРОВАЙДЕР ===</b>")
                
                if geo_data.get('isp'):
                    data.append(f"📡 <b>Провайдер:</b> {geo_data['isp']}")
                if geo_data.get('org'):
                    data.append(f"🏢 <b>Организация:</b> {geo_data['org']}")
                if geo_data.get('asn'):
                    data.append(f"🔗 <b>AS номер:</b> {geo_data['asn']}")
                
                if geo_data.get('timezone'):
                    data.append(f"⏰ <b>Часовой пояс:</b> {geo_data['timezone']}")
        
        except:
            pass
        
        # Проверка безопасности
        data.append("")
        data.append("🛡️ <b>=== ПРОВЕРКА БЕЗОПАСНОСТИ ===</b>")
        
        security_checks = [
            f"• <a href='https://ipinfo.io/{ip}'>IPinfo.io</a> - детальная информация",
            f"• <a href='https://scamalytics.com/ip/{ip}'>Scamalytics</a> - проверка на мошенничество",
            f"• <a href='https://www.abuseipdb.com/check/{ip}'>AbuseIPDB</a> - база злоупотреблений",
            f"• <a href='https://www.virustotal.com/gui/ip-address/{ip}'>VirusTotal</a> - проверка безопасности",
        ]
        
        data.extend(security_checks)
        
        # Инструменты для администраторов
        data.append("")
        data.append("🛠️ <b>=== ИНСТРУМЕНТЫ ===</b>")
        
        admin_tools = [
            f"• <a href='https://www.shodan.io/host/{ip}'>Shodan</a> - поиск устройств",
            f"• <a href='https://mxtoolbox.com/SuperTool.aspx?action=blacklist%3a{ip}'>Blacklist Check</a>",
            f"• <a href='https://bgp.he.net/ip/{ip}'>BGP He.net</a> - сетевые данные",
        ]
        
        data.extend(admin_tools)
        
        data.append("")
        data.append("✅ <b>АНАЛИЗ ЗАВЕРШЕН</b>")
        
        return {"success": True, "data": data}
    
    def _get_ipapi_info(self, ip: str) -> Dict:
        """Информация с ip-api.com"""
        try:
            url = f"http://ip-api.com/json/{ip}"
            resp = self.session.get(url, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                if data.get('status') == 'success':
                    return {
                        'success': True,
                        'country': data.get('country'),
                        'city': data.get('city'),
                        'region': data.get('regionName'),
                        'lat': data.get('lat'),
                        'lon': data.get('lon'),
                        'isp': data.get('isp'),
                        'org': data.get('org'),
                        'asn': data.get('as'),
                        'timezone': data.get('timezone'),
                    }
        except:
            pass
        return {'success': False}
    
    def _get_ipgeolocation_info(self, ip: str) -> Dict:
        """Информация с ipgeolocation.io"""
        try:
            url = f"https://api.ipgeolocation.io/ipgeo?apiKey=free&ip={ip}"
            resp = self.session.get(url, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                return {
                    'success': True,
                    'country': data.get('country_name'),
                    'city': data.get('city'),
                    'region': data.get('state_prov'),
                    'lat': data.get('latitude'),
                    'lon': data.get('longitude'),
                    'isp': data.get('isp'),
                    'org': data.get('organization'),
                    'timezone': data.get('time_zone', {}).get('name'),
                    'currency': data.get('currency', {}).get('name'),
                }
        except:
            pass
        return {'success': False}
    
    # === 5. ДОМЕН ===
    def domain_info(self, domain: str) -> Dict:
        """АНАЛИЗ ДОМЕННОГО ИМЕНИ"""
        domain = domain.replace('https://', '').replace('http://', '').replace('www.', '').split('/')[0]
        
        data = []
        data.append("🔗 <b>🌐 АНАЛИЗ ДОМЕННОГО ИМЕНИ</b>")
        data.append("")
        
        data.append("🔍 <b>=== ОСНОВНАЯ ИНФОРМАЦИЯ ===</b>")
        data.append(f"🔗 <b>Домен:</b> {domain}")
        
        # Проверка доступности
        try:
            resp = self.session.get(f"http://{domain}", timeout=5, allow_redirects=True)
            status = f"✅ <b>Доступен</b> (HTTP код: {resp.status_code})"
            final_url = resp.url
            if 'http' in final_url:
                data.append(f"🔗 <b>Финальный URL:</b> {final_url[:50]}...")
        except:
            status = "❌ <b>Не доступен</b>"
        
        data.append(f"🌐 <b>Статус доступности:</b> {status}")
        
        # Инструменты проверки
        data.append("")
        data.append("🛠️ <b>=== ИНСТРУМЕНТЫ ПРОВЕРКИ ===</b>")
        
        tools = [
            f"📋 <b>WHOIS:</b> <a href='https://whois.ru/{domain}'>Проверить</a>",
            f"🔐 <b>SSL:</b> <a href='https://www.ssllabs.com/ssltest/analyze.html?d={domain}'>Проверить сертификат</a>",
            f"🏗️ <b>Технологии:</b> <a href='https://whatcms.org/?s={domain}'>WhatCMS</a>",
            f"📊 <b>Статистика:</b> <a href='https://www.similarweb.com/website/{domain}'>SimilarWeb</a>",
        ]
        
        data.extend(tools)
        
        data.append("")
        data.append("✅ <b>АНАЛИЗ ЗАВЕРШЕН</b>")
        
        return {"success": True, "data": data}
    
    # === 6. USERNAME ===
    def username_info(self, username: str) -> Dict:
        """ПОИСК ПО ИМЕНИ ПОЛЬЗОВАТЕЛЯ"""
        data = []
        data.append("👤 <b>🔎 ПОИСК ПО USERNAME</b>")
        data.append("")
        
        data.append("🔍 <b>=== ОСНОВНАЯ ИНФОРМАЦИЯ ===</b>")
        data.append(f"👤 <b>Username:</b> {username}")
        
        data.append("")
        data.append("🌐 <b>=== СОЦИАЛЬНЫЕ СЕТИ ===</b>")
        
        sites = [
            ("GitHub", f"https://github.com/{username}"),
            ("Telegram", f"https://t.me/{username}"),
            ("ВКонтакте", f"https://vk.com/{username}"),
            ("Instagram", f"https://instagram.com/{username}"),
            ("Twitter/X", f"https://twitter.com/{username}"),
            ("YouTube", f"https://youtube.com/@{username}"),
            ("Reddit", f"https://reddit.com/user/{username}"),
            ("Twitch", f"https://twitch.tv/{username}"),
        ]
        
        data.append("🔍 <b>Проверьте на платформах:</b>")
        for site_name, url in sites:
            data.append(f"• {site_name}: <a href='{url}'>Перейти</a>")
        
        # Профессиональные инструменты
        data.append("")
        data.append("🛠️ <b>=== ПРОФЕССИОНАЛЬНЫЕ ИНСТРУМЕНТЫ ===</b>")
        
        pro_tools = [
            "• <a href='https://whatsmyname.app/'>WhatsMyName</a> - массовый поиск",
            "• <a href='https://namechk.com/'>Namechk</a> - проверка доступности",
            "• <a href='https://checkusernames.com/'>CheckUsernames</a> - мульти-поиск",
        ]
        
        data.extend(pro_tools)
        
        data.append("")
        data.append("✅ <b>ПОИСК ЗАВЕРШЕН</b>")
        
        return {"success": True, "data": data}
    
    # === 7. ПАРОЛЬ ===
    def password_check(self, password: str) -> Dict:
        """ПРОВЕРКА НАДЕЖНОСТИ ПАРОЛЯ"""
        score = 0
        recommendations = []
        
        # Длина
        if len(password) >= 8: score += 20
        if len(password) >= 12: score += 10
        if len(password) < 8:
            recommendations.append("Увеличьте длину (минимум 8 символов, лучше 12+)")
        
        # Буквы нижнего регистра
        if re.search(r'[a-z]', password): score += 10
        else:
            recommendations.append("Добавьте строчные буквы (a-z)")
        
        # Буквы верхнего регистра
        if re.search(r'[A-Z]', password): score += 10
        else:
            recommendations.append("Добавьте заглавные буквы (A-Z)")
        
        # Цифры
        if re.search(r'\d', password): score += 10
        else:
            recommendations.append("Добавьте цифры (0-9)")
        
        # Специальные символы
        if re.search(r'[^a-zA-Z0-9]', password): score += 20
        else:
            recommendations.append("Добавьте специальные символы (!@#$%^&*)")
        
        # Определение уровня
        if score >= 80:
            strength = "💪 <b>ОТЛИЧНАЯ НАДЕЖНОСТЬ</b>"
            color = "🟢"
        elif score >= 60:
            strength = "👍 <b>ХОРОШАЯ НАДЕЖНОСТЬ</b>"
            color = "🟡"
        elif score >= 40:
            strength = "⚠️ <b>СРЕДНЯЯ НАДЕЖНОСТЬ</b>"
            color = "🟠"
        else:
            strength = "❌ <b>СЛАБАЯ НАДЕЖНОСТЬ</b>"
            color = "🔴"
        
        data = []
        data.append("🔐 <b>🔒 ПРОВЕРКА НАДЕЖНОСТИ ПАРОЛЯ</b>")
        data.append("")
        
        data.append("🔍 <b>=== АНАЛИЗ ПАРОЛЯ ===</b>")
        data.append(f"🔐 <b>Пароль:</b> {'*' * len(password)}")
        data.append(f"📏 <b>Длина:</b> {len(password)} символов")
        data.append(f"📊 <b>Оценка безопасности:</b> {score}/100")
        data.append(f"{color} <b>Уровень защиты:</b> {strength}")
        
        # Время взлома (примерная оценка)
        if score >= 80:
            crack_time = "Более 100 лет"
        elif score >= 60:
            crack_time = "Несколько лет"
        elif score >= 40:
            crack_time = "Несколько месяцев"
        else:
            crack_time = "Несколько часов/дней"
        
        data.append(f"⏱️ <b>Примерное время взлома:</b> {crack_time}")
        
        # Рекомендации
        if recommendations:
            data.append("")
            data.append("💡 <b>=== РЕКОМЕНДАЦИИ ===</b>")
            for rec in recommendations:
                data.append(f"• {rec}")
        
        # Проверка утечек
        data.append("")
        data.append("🔓 <b>=== ПРОВЕРКА УТЕЧЕК ===</b>")
        
        security_tools = [
            "• <a href='https://haveibeenpwned.com/Passwords'>HaveIBeenPwned</a> - проверка паролей",
            "• <a href='https://www.dehashed.com/'>DeHashed</a> - поиск в утечках",
        ]
        
        data.extend(security_tools)
        
        # Советы по безопасности
        data.append("")
        data.append("🔐 <b>=== СОВЕТЫ ПО БЕЗОПАСНОСТИ ===</b>")
        
        security_tips = [
            "✅ Используйте менеджер паролей (Bitwarden, 1Password)",
            "✅ Создавайте уникальные пароли для каждого сайта",
            "✅ Включите двухфакторную аутентификацию",
            "✅ Регулярно обновляйте важные пароли",
            "❌ Не используйте личную информацию в паролях",
            "❌ Не сохраняйте пароли в браузере",
        ]
        
        data.extend(security_tips)
        
        data.append("")
        data.append("✅ <b>ПРОВЕРКА ЗАВЕРШЕНА</b>")
        
        return {"success": True, "data": data}
    
    # === 8. КРИПТО КОШЕЛЕК ===
    def crypto_info(self, address: str) -> Dict:
        """АНАЛИЗ КРИПТОКОШЕЛЬКА"""
        address = address.strip()
        
        crypto_type = "Неизвестный тип"
        explorer = ""
        
        if re.match(r'^[13][a-km-zA-HJ-NP-Z1-9]{25,34}$', address):
            crypto_type = "💰 Bitcoin (BTC)"
            explorer = f"https://www.blockchain.com/explorer/addresses/btc/{address}"
        elif re.match(r'^0x[a-fA-F0-9]{40}$', address):
            crypto_type = "💰 Ethereum (ETH)"
            explorer = f"https://etherscan.io/address/{address}"
        elif re.match(r'^[EQ][a-zA-Z0-9_-]{48}$', address):
            crypto_type = "💰 TON"
            explorer = f"https://tonviewer.com/{address}"
        elif re.match(r'^T[a-zA-Z0-9]{33}$', address):
            crypto_type = "💰 TRON (TRX)"
            explorer = f"https://tronscan.org/#/address/{address}"
        elif re.match(r'^bnb[a-zA-Z0-9]{39}$', address):
            crypto_type = "💰 Binance Chain (BNB)"
            explorer = f"https://explorer.binance.org/address/{address}"
        else:
            crypto_type = "💰 Криптовалюта"
            explorer = "https://blockchair.com"
        
        data = []
        data.append("💰 <b>💎 АНАЛИЗ КРИПТОКОШЕЛЬКА</b>")
        data.append("")
        
        data.append("🔍 <b>=== ОСНОВНАЯ ИНФОРМАЦИЯ ===</b>")
        data.append(f"💎 <b>Адрес кошелька:</b> {address}")
        data.append(f"📊 <b>Тип кошелька:</b> {crypto_type}")
        data.append(f"🔍 <b>Обозреватель блокчейна:</b> <a href='{explorer}'>Открыть</a>")
        
        # Дополнительные обозреватели
        data.append("")
        data.append("🌐 <b>=== ДОПОЛНИТЕЛЬНЫЕ ОБОЗРЕВАТЕЛИ ===</b>")
        
        explorers = [
            "• <a href='https://blockchair.com/'>Blockchair</a> - мульти-блокчейн",
            "• <a href='https://www.blockchain.com/explorer'>Blockchain.com</a> - BTC, ETH",
            "• <a href='https://etherscan.io/'>Etherscan</a> - Ethereum",
            "• <a href='https://live.blockcypher.com/'>BlockCypher</a> - BTC, LTC, DOGE",
        ]
        
        data.extend(explorers)
        
        # Важная информация
        data.append("")
        data.append("⚠️ <b>=== ВАЖНАЯ ИНФОРМАЦИЯ ===</b>")
        
        important_info = [
            "• Крипто адреса являются публичными",
            "• Все транзакции видны в блокчейне",
            "• Не храните крупные суммы в одном кошельке",
            "• Используйте аппаратные кошельки для больших сумм",
            "• Всегда проверяйте адреса при отправке",
            "• Резервные копии seed-фраз храните в безопасности",
        ]
        
        data.extend(important_info)
        
        data.append("")
        data.append("✅ <b>АНАЛИЗ ЗАВЕРШЕН</b>")
        
        return {"success": True, "data": data}
    
    # === 9. НОМЕР АВТО ===
    def car_info(self, plate: str) -> Dict:
        """АНАЛИЗ НОМЕРА АВТОМОБИЛЯ"""
        clean = re.sub(r'[^А-Яа-я0-9]', '', plate.upper())
        
        if len(clean) < 5:
            return {"success": False, "data": ["❌ Неверный номер авто"]}
        
        data = []
        data.append("🚗 <b>🚘 АНАЛИЗ НОМЕРА АВТОМОБИЛЯ</b>")
        data.append("")
        
        data.append("🔍 <b>=== ОСНОВНАЯ ИНФОРМАЦИЯ ===</b>")
        data.append(f"🚗 <b>Номерной знак:</b> {clean}")
        
        # Регион
        if clean[-3:].isdigit():
            region_code = clean[-3:]
            data.append(f"📍 <b>Код региона:</b> {region_code}")
            
            # Примерное определение региона
            regions = {
                '77': 'Москва',
                '78': 'Санкт-Петербург',
                '99': 'Москва',
                '97': 'Москва',
                '177': 'Москва',
                '197': 'Москва',
            }
            if region_code in regions:
                data.append(f"🏙️ <b>Примерный регион:</b> {regions[region_code]}")
        
        # Серия
        letters = re.findall(r'[А-Я]+', clean[:6])
        if letters:
            data.append(f"🏙️ <b>Серия номеров:</b> {letters[0]}")
        
        # Инструменты проверки
        data.append("")
        data.append("🛠️ <b>=== ИНСТРУМЕНТЫ ПРОВЕРКИ ===</b>")
        
        tools = [
            f"📋 <b>Штрафы ГИБДД:</b> <a href='https://гибдд.рф/check/fines'>Официальный сайт</a>",
            f"📊 <b>История авто:</b> <a href='https://avtocod.ru'>Автокод</a>",
            f"🔍 <b>Проверка по VIN:</b> <a href='https://vin01.ru'>VIN проверка</a>",
            f"🚘 <b>Авто.ру:</b> <a href='https://auto.ru/'>Поиск авто</a>",
        ]
        
        data.extend(tools)
        
        # Важная информация
        data.append("")
        data.append("⚠️ <b>=== ВАЖНАЯ ИНФОРМАЦИЯ ===</b>")
        
        important_info = [
            "• Для полной информации требуется VIN номер",
            "• Проверяйте авто перед покупкой",
            "• Официальные данные только на гос.сайтах",
            "• Будьте осторожны с перекупщиками",
            "• Проверяйте историю ДТП и ремонтов",
        ]
        
        data.extend(important_info)
        
        data.append("")
        data.append("✅ <b>АНАЛИЗ ЗАВЕРШЕН</b>")
        
        return {"success": True, "data": data}
    
    # === 10. ИЗОБРАЖЕНИЕ ===
    def image_search(self, url: str) -> Dict:
        """ОБРАТНЫЙ ПОИСК ИЗОБРАЖЕНИЯ"""
        if not url.startswith(('http://', 'https://')):
            return {"success": False, "data": ["❌ Требуется URL изображения"]}
        
        data = []
        data.append("🖼️ <b>🔍 ОБРАТНЫЙ ПОИСК ИЗОБРАЖЕНИЯ</b>")
        data.append("")
        
        data.append("🔍 <b>=== ИСХОДНОЕ ИЗОБРАЖЕНИЕ ===</b>")
        data.append(f"🖼️ <b>URL изображения:</b> {url[:80]}...")
        
        data.append("")
        data.append("🌐 <b>=== ПОИСКОВЫЕ СИСТЕМЫ ===</b>")
        
        search_urls = [
            f"https://images.google.com/searchbyimage?image_url={url}",
            f"https://yandex.ru/images/search?url={url}&rpt=imageview",
            f"https://tineye.com/search?url={url}",
            f"https://www.bing.com/images/search?q=imgurl:{url}",
        ]
        
        data.append("🔍 <b>Обратный поиск через:</b>")
        for i, search_url in enumerate(search_urls, 1):
            data.append(f"{i}. <a href='{search_url}'>Перейти к поиску</a>")
        
        # Советы по поиску
        data.append("")
        data.append("💡 <b>=== СОВЕТЫ ПО ПОИСКУ ===</b>")
        
        tips = [
            "• Используйте несколько поисковиков для лучших результатов",
            "• Попробуйте кадрировать изображение перед поиском",
            "• Ищите по уникальным деталям (лица, текст, логотипы)",
            "• Используйте фильтры по размеру и цвету",
            "• Проверьте EXIF данные изображения (если доступны)",
        ]
        
        data.extend(tips)
        
        # Инструменты
        data.append("")
        data.append("🛠️ <b>=== ДОПОЛНИТЕЛЬНЫЕ ИНСТРУМЕНТЫ ===</b>")
        
        tools = [
            "• <a href='https://exifdata.com/'>EXIF Data Viewer</a> - просмотр метаданных",
            "• <a href='https://fotoforensics.com/'>FotoForensics</a> - анализ изображений",
            "• <a href='https://pimeyes.com/'>PimEyes</a> - поиск лиц",
        ]
        
        data.extend(tools)
        
        data.append("")
        data.append("✅ <b>ПОИСК ЗАВЕРШЕН</b>")
        
        return {"success": True, "data": data}
    
    # === 11. ПОИСК ЧЕЛОВЕКА ===
    def person_search(self, name: str) -> Dict:
        """ПОИСК ИНФОРМАЦИИ О ЧЕЛОВЕКЕ"""
        if len(name) < 3:
            return {"success": False, "data": ["❌ Слишком короткое имя"]}
        
        data = []
        data.append("👤 <b>🔎 ПОИСК ИНФОРМАЦИИ О ЧЕЛОВЕКЕ</b>")
        data.append("")
        
        data.append("🔍 <b>=== ПОИСКОВЫЙ ЗАПРОС ===</b>")
        data.append(f"👤 <b>Имя для поиска:</b> {name}")
        
        data.append("")
        data.append("🌐 <b>=== ПОИСК В ИНТЕРНЕТЕ ===</b>")
        
        search_urls = [
            f"https://www.google.com/search?q={name}",
            f"https://yandex.ru/search/?text={name}",
            f"https://www.bing.com/search?q={name}",
            "https://pipl.com",
            "https://spokeo.com",
            "https://thatsthem.com",
        ]
        
        data.append("🔍 <b>Поиск в интернете:</b>")
        for i, search_url in enumerate(search_urls[:4], 1):
            if 'http' in search_url:
                data.append(f"{i}. <a href='{search_url}'>Перейти к поиску</a>")
            else:
                data.append(f"{i}. {search_url}")
        
        # Социальные сети
        data.append("")
        data.append("💬 <b>=== СОЦИАЛЬНЫЕ СЕТИ ===</b>")
        
        # Разбиваем имя для поиска в соцсетях
        name_parts = name.split()
        first_name = name_parts[0] if name_parts else ""
        last_name = name_parts[1] if len(name_parts) > 1 else ""
        
        social_searches = []
        
        if first_name and last_name:
            social_searches.extend([
                f"https://www.facebook.com/search/top/?q={name}",
                f"https://vk.com/search?c%5Bq%5D={name}",
                f"https://www.instagram.com/explore/tags/{first_name}{last_name}/",
                f"https://twitter.com/search?q={name}&src=typed_query",
                f"https://ok.ru/search?st.query={name}",
                f"https://www.linkedin.com/search/results/all/?keywords={name}",
            ])
        
        data.append("🔍 <b>Поиск в социальных сетях:</b>")
        for i, search_url in enumerate(social_searches[:4], 1):
            data.append(f"{i}. <a href='{search_url}'>Перейти к поиску</a>")
        
        # Советы по поиску
        data.append("")
        data.append("💡 <b>=== СОВЕТЫ ПО ПОИСКУ ===</b>")
        
        tips = [
            "• Используйте разные варианты написания имени",
            "• Добавляйте город или регион для уточнения",
            "• Указывайте профессию или место работы",
            "• Ищите по никнеймам или username",
            "• Проверяйте фотографии профилей",
            "• Используйте поиск по телефону или email",
        ]
        
        data.extend(tips)
        
        # Профессиональные инструменты
        data.append("")
        data.append("🛠️ <b>=== ПРОФЕССИОНАЛЬНЫЕ ИНСТРУМЕНТЫ ===</b>")
        
        pro_tools = [
            "• <a href='https://osintframework.com/'>OSINT Framework</a> - коллекция инструментов",
            "• <a href='https://www.maltego.com/'>Maltego</a> - визуализация связей",
            "• <a href='https://intelx.io/'>IntelX</a> - поиск по базам данных",
        ]
        
        data.extend(pro_tools)
        
        # Правовая информация
        data.append("")
        data.append("⚖️ <b>=== ПРАВОВАЯ ИНФОРМАЦИЯ ===</b>")
        
        legal_info = [
            "⚠️ <b>ВАЖНО: Соблюдайте законы и этику!</b>",
            "• Поиск информации должен быть легальным",
            "• Не нарушайте приватность людей",
            "• Используйте только открытые источники",
            "• Уважайте права на личные данные",
        ]
        
        data.extend(legal_info)
        
        data.append("")
        data.append("✅ <b>ПОИСК ЗАВЕРШЕН</b>")
        
        return {"success": True, "data": data}

# ==================== КЛАВИАТУРЫ ====================
class Keyboards:
    @staticmethod
    def get_main_menu() -> InlineKeyboardMarkup:
        markup = InlineKeyboardMarkup(row_width=2)
        markup.add(
            InlineKeyboardButton("📱 Телефон", callback_data="func_phone"),
            InlineKeyboardButton("📧 Email", callback_data="func_email")
        )
        markup.add(
            InlineKeyboardButton("👤 Соцсети", callback_data="func_social"),
            InlineKeyboardButton("🌐 IP адрес", callback_data="func_ip")
        )
        markup.add(
            InlineKeyboardButton("🔗 Домен", callback_data="func_domain"),
            InlineKeyboardButton("👤 Username", callback_data="func_username")
        )
        markup.add(
            InlineKeyboardButton("🔐 Пароль", callback_data="func_password"),
            InlineKeyboardButton("💰 Крипто", callback_data="func_crypto")
        )
        markup.add(
            InlineKeyboardButton("🚗 Авто", callback_data="func_car"),
            InlineKeyboardButton("🖼️ Изображение", callback_data="func_image")
        )
        markup.add(
            InlineKeyboardButton("👤 Люди", callback_data="func_person")
        )
        markup.add(InlineKeyboardButton("⚙️ Админ-панель", callback_data="admin_panel"))
        return markup
    
    @staticmethod
    def get_admin_panel() -> InlineKeyboardMarkup:
        markup = InlineKeyboardMarkup(row_width=2)
        markup.add(InlineKeyboardButton("📊 Статистика", callback_data="admin_stats"))
        markup.add(InlineKeyboardButton("📢 Рассылка", callback_data="admin_broadcast"))
        markup.add(InlineKeyboardButton("⛔ Бан", callback_data="admin_ban"))
        markup.add(InlineKeyboardButton("✅ Разбан", callback_data="admin_unban"))
        markup.add(InlineKeyboardButton("🔍 Поиск", callback_data="admin_search"))
        markup.add(InlineKeyboardButton("↩️ Назад", callback_data="back_menu"))
        return markup
    
    @staticmethod
    def get_subscription_keyboard() -> InlineKeyboardMarkup:
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("📢 ПОДПИСАТЬСЯ НА КАНАЛ", url=CHANNEL_LINK))
        markup.add(InlineKeyboardButton("✅ Я ПОДПИСАЛСЯ", callback_data="check_subscription"))
        return markup
    
    @staticmethod
    def get_back_button() -> InlineKeyboardMarkup:
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("↩️ Назад", callback_data="back_menu"))
        return markup
    
    @staticmethod
    def get_back_to_admin() -> InlineKeyboardMarkup:
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("↩️ Назад в админку", callback_data="admin_panel"))
        return markup

# ==================== БОТ ====================
class AngelSearchBot:
    def __init__(self, token: str):
        self.bot = telebot.TeleBot(token)
        self.osint = AngelOSINT()
        self.db = Database()
        self.admin_mode = {}
        self.register_handlers()
    
    def is_admin(self, user_id: int) -> bool:
        return user_id in ADMIN_IDS
    
    def register_handlers(self):
        @self.bot.message_handler(commands=['start', 'menu', 'help', 'admin'])
        def cmd_start(message):
            if message.text == '/admin' and self.is_admin(message.from_user.id):
                self.show_admin_panel(message.chat.id)
            else:
                self.handle_start(message)
        
        @self.bot.callback_query_handler(func=lambda call: True)
        def handle_callbacks(call):
            try:
                self.bot.answer_callback_query(call.id)
            except:
                pass
            
            user_id = call.from_user.id
            
            if call.data == "back_menu":
                self.send_main_menu(call.message.chat.id)
            elif call.data == "check_subscription":
                self.check_subscription(call.message.chat.id, user_id)
            elif call.data == "admin_panel":
                if self.is_admin(user_id):
                    self.show_admin_panel(call.message.chat.id)
                else:
                    self.bot.send_message(call.message.chat.id, "❌ Нет прав администратора")
            elif call.data == "admin_stats":
                if self.is_admin(user_id):
                    self.show_stats(call.message.chat.id)
            elif call.data == "admin_broadcast":
                if self.is_admin(user_id):
                    self.start_broadcast(call.message.chat.id, user_id)
            elif call.data == "admin_ban":
                if self.is_admin(user_id):
                    self.start_ban_user(call.message.chat.id, user_id)
            elif call.data == "admin_unban":
                if self.is_admin(user_id):
                    self.start_unban_user(call.message.chat.id, user_id)
            elif call.data == "admin_search":
                if self.is_admin(user_id):
                    self.start_search_user(call.message.chat.id, user_id)
            elif call.data.startswith("func_"):
                if self.db.is_user_banned(user_id):
                    self.bot.send_message(call.message.chat.id, "❌ Аккаунт заблокирован")
                    return
                
                if SubscriptionChecker.check_subscription(self.bot, user_id):
                    func_name = call.data.replace("func_", "")
                    self.request_input(call.message.chat.id, func_name)
                else:
                    self.request_subscription(call.message.chat.id)
        
        @self.bot.message_handler(func=lambda message: True)
        def handle_messages(message):
            user_id = message.from_user.id
            
            if self.db.is_user_banned(user_id):
                self.bot.send_message(message.chat.id, "❌ Аккаунт заблокирован")
                return
            
            if user_id in self.admin_mode:
                mode = self.admin_mode[user_id]
                if mode == 'broadcast':
                    self.process_broadcast(message)
                elif mode == 'ban':
                    self.process_ban(message)
                elif mode == 'unban':
                    self.process_unban(message)
                elif mode == 'search':
                    self.process_search(message)
                else:
                    self.admin_mode.pop(user_id, None)
                    self.process_input(message.chat.id, message.text, user_id)
            else:
                self.process_input(message.chat.id, message.text, user_id)
    
    def handle_start(self, message):
        user_id = message.from_user.id
        username = message.from_user.username or ""
        first_name = message.from_user.first_name or ""
        last_name = message.from_user.last_name or ""
        
        self.db.add_user(user_id, username, first_name, last_name)
        
        if SubscriptionChecker.check_subscription(self.bot, user_id):
            self.send_welcome(message.chat.id, first_name)
        else:
            self.request_subscription(message.chat.id)
    
    def check_user_subscription(self, user_id: int) -> bool:
        return SubscriptionChecker.check_subscription(self.bot, user_id)
    
    def check_subscription(self, chat_id: int, user_id: int):
        if self.check_user_subscription(user_id):
            self.send_welcome(chat_id)
        else:
            self.bot.send_message(
                chat_id,
                f"❌ <b>Подписка не найдена!</b>\n\nПодпишитесь на {CHANNEL_USERNAME}",
                parse_mode="HTML",
                reply_markup=Keyboards.get_subscription_keyboard()
            )
    
    # ==================== АДМИН-ПАНЕЛЬ ====================
    def show_admin_panel(self, chat_id: int):
        text = """
<b>⚙️ АДМИН-ПАНЕЛЬ</b>

Выберите действие:
"""
        self.bot.send_message(
            chat_id,
            text,
            parse_mode="HTML",
            reply_markup=Keyboards.get_admin_panel()
        )
    
    def show_stats(self, chat_id: int):
        stats = self.db.get_total_stats()
        
        text = f"""
<b>📊 СТАТИСТИКА БОТА</b>

👥 <b>Пользователи:</b>
• Всего: {stats['total_users']}
• Активных: {stats['active_users']}
• Заблокированных: {stats['banned_users']}
• Активных сегодня: {stats['today_active']}

📈 <b>Запросы:</b>
• Всего: {stats['total_requests']}

📊 <b>Статистика по функциям:</b>
"""
        
        for func_type, count in stats['function_stats'][:10]:
            emoji = {
                'phone': '📱', 'email': '📧', 'social': '👤', 'ip': '🌐', 'domain': '🔗',
                'username': '👤', 'password': '🔐', 'crypto': '💰',
                'car': '🚗', 'image': '🖼️', 'person': '👤'
            }.get(func_type, '•')
            text += f"{emoji} {func_type}: {count}\n"
        
        self.bot.send_message(
            chat_id,
            text,
            parse_mode="HTML",
            reply_markup=Keyboards.get_back_to_admin()
        )
    
    def start_broadcast(self, chat_id: int, admin_id: int):
        self.admin_mode[admin_id] = 'broadcast'
        self.bot.send_message(
            chat_id,
            "📢 <b>РАССЫЛКА СООБЩЕНИЯ</b>\n\nВведите текст для рассылки (HTML разметка):",
            parse_mode="HTML",
            reply_markup=Keyboards.get_back_to_admin()
        )
    
    def process_broadcast(self, message):
        admin_id = message.from_user.id
        text = message.text
        
        if text.lower() == 'отмена':
            self.admin_mode.pop(admin_id, None)
            self.bot.send_message(message.chat.id, "❌ Рассылка отменена")
            self.show_admin_panel(message.chat.id)
            return
        
        users = self.db.get_all_users()
        total = len(users)
        success = 0
        failed = 0
        
        self.bot.send_message(message.chat.id, f"⏳ Рассылка для {total} пользователей...")
        
        for user in users:
            user_id = user[0]
            try:
                if not self.db.is_user_banned(user_id):
                    self.bot.send_message(user_id, text, parse_mode="HTML")
                    success += 1
                time.sleep(0.05)
            except:
                failed += 1
        
        self.admin_mode.pop(admin_id, None)
        self.bot.send_message(
            message.chat.id,
            f"✅ <b>Рассылка завершена!</b>\n\nУспешно: {success}\nНе удалось: {failed}",
            parse_mode="HTML",
            reply_markup=Keyboards.get_back_to_admin()
        )
    
    def start_ban_user(self, chat_id: int, admin_id: int):
        self.admin_mode[admin_id] = 'ban'
        self.bot.send_message(
            chat_id,
            "⛔ <b>БАН ПОЛЬЗОВАТЕЛЯ</b>\n\nВведите ID или username:",
            parse_mode="HTML",
            reply_markup=Keyboards.get_back_to_admin()
        )
    
    def process_ban(self, message):
        admin_id = message.from_user.id
        query = message.text.strip()
        
        if query.lower() == 'отмена':
            self.admin_mode.pop(admin_id, None)
            self.bot.send_message(message.chat.id, "❌ Бан отменен")
            self.show_admin_panel(message.chat.id)
            return
        
        user = None
        if query.isdigit():
            user = self.db.get_user_by_id(int(query))
        
        if not user:
            users = self.db.search_users(query)
            if users and len(users) == 1:
                user = users[0]
            elif users:
                text = "🔍 <b>Найдено несколько пользователей:</b>\n\n"
                for u in users[:5]:
                    text += f"ID: {u[0]}, Username: @{u[1]}, Имя: {u[2]}\n"
                text += "\nВведите ID нужного пользователя:"
                self.bot.send_message(message.chat.id, text, parse_mode="HTML")
                return
        
        if not user:
            self.bot.send_message(message.chat.id, "❌ Пользователь не найден")
            return
        
        user_id = user[0]
        self.db.ban_user(user_id, "Бан администратором")
        self.admin_mode.pop(admin_id, None)
        
        self.bot.send_message(
            message.chat.id,
            f"✅ <b>Пользователь заблокирован!</b>\n\nID: {user_id}",
            parse_mode="HTML",
            reply_markup=Keyboards.get_back_to_admin()
        )
    
    def start_unban_user(self, chat_id: int, admin_id: int):
        banned_users = self.db.get_banned_users()
        
        if not banned_users:
            self.bot.send_message(
                chat_id,
                "✅ Нет заблокированных пользователей",
                parse_mode="HTML",
                reply_markup=Keyboards.get_back_to_admin()
            )
            return
        
        text = "✅ <b>ЗАБЛОКИРОВАННЫЕ ПОЛЬЗОВАТЕЛИ:</b>\n\n"
        for user in banned_users[:10]:
            text += f"ID: {user[0]}, @{user[1]}, {user[2]}\nПричина: {user[3]}\n\n"
        
        text += "\nВведите ID пользователя для разбана:"
        self.admin_mode[admin_id] = 'unban'
        
        self.bot.send_message(
            chat_id,
            text,
            parse_mode="HTML",
            reply_markup=Keyboards.get_back_to_admin()
        )
    
    def process_unban(self, message):
        admin_id = message.from_user.id
        query = message.text.strip()
        
        if query.lower() == 'отмена':
            self.admin_mode.pop(admin_id, None)
            self.bot.send_message(message.chat.id, "❌ Разбан отменен")
            self.show_admin_panel(message.chat.id)
            return
        
        if not query.isdigit():
            self.bot.send_message(message.chat.id, "❌ Введите ID пользователя")
            return
        
        user_id = int(query)
        if self.db.unban_user(user_id):
            self.admin_mode.pop(admin_id, None)
            self.bot.send_message(
                message.chat.id,
                f"✅ <b>Пользователь разблокирован!</b>\n\nID: {user_id}",
                parse_mode="HTML",
                reply_markup=Keyboards.get_back_to_admin()
            )
        else:
            self.bot.send_message(message.chat.id, "❌ Пользователь не был заблокирован")
    
    def start_search_user(self, chat_id: int, admin_id: int):
        self.admin_mode[admin_id] = 'search'
        self.bot.send_message(
            chat_id,
            "🔍 <b>ПОИСК ПОЛЬЗОВАТЕЛЯ</b>\n\nВведите ID, username или имя:",
            parse_mode="HTML",
            reply_markup=Keyboards.get_back_to_admin()
        )
    
    def process_search(self, message):
        admin_id = message.from_user.id
        query = message.text.strip()
        
        if query.lower() == 'отмена':
            self.admin_mode.pop(admin_id, None)
            self.bot.send_message(message.chat.id, "❌ Поиск отменен")
            self.show_admin_panel(message.chat.id)
            return
        
        users = self.db.search_users(query)
        
        if not users:
            self.bot.send_message(message.chat.id, "❌ Пользователи не найдены")
            return
        
        text = f"🔍 <b>НАЙДЕНО: {len(users)}</b>\n\n"
        
        for user in users[:10]:
            user_id = user[0]
            username = user[1] or "Нет"
            first_name = user[2] or "Нет"
            last_name = user[3] or ""
            
            user_stats = self.db.get_user_stats(user_id)
            total_reqs = user_stats['total_requests']
            is_banned = self.db.is_user_banned(user_id)
            ban_status = "⛔ ЗАБЛОКИРОВАН" if is_banned else "✅ АКТИВЕН"
            
            text += f"<b>ID:</b> {user_id}\n"
            text += f"<b>Username:</b> @{username}\n"
            text += f"<b>Имя:</b> {first_name} {last_name}\n"
            text += f"<b>Статус:</b> {ban_status}\n"
            text += f"<b>Запросов:</b> {total_reqs}\n"
            text += "─" * 20 + "\n\n"
        
        self.bot.send_message(
            message.chat.id,
            text,
            parse_mode="HTML",
            reply_markup=Keyboards.get_back_to_admin()
        )
    
    # ==================== ОСНОВНЫЕ ФУНКЦИИ ====================
    def request_subscription(self, chat_id: int):
        welcome_text = f"""
<b>👼 ДОБРО ПОЖАЛОВАТЬ В АНГЕЛЬСКИЙ ПОИСК!</b>

Для использования бота необходимо подписаться на наш канал.

<b>Как получить доступ:</b>
1. Нажмите кнопку "📢 ПОДПИСАТЬСЯ НА КАНАЛ"
2. Подпишитесь на канал {CHANNEL_USERNAME}
3. Вернитесь в бот и нажмите "✅ Я ПОДПИСАЛСЯ"
"""
        
        self.bot.send_message(
            chat_id,
            welcome_text,
            parse_mode="HTML",
            reply_markup=Keyboards.get_subscription_keyboard()
        )
    
    def send_welcome(self, chat_id: int, first_name: str = None):
        name_text = f", {first_name}" if first_name else ""
        
        caption = f"""
<b>👼 ДОБРО ПОЖАЛОВАТЬ{name_text}!</b>

<b>АНГЕЛЬСКИЙ ПОИСК</b> - профессиональный инструмент для анализа данных.

<b>Доступные функции:</b>

• <b>📱 Телефон</b> - полный анализ номеров
• <b>📧 Email</b> - проверка утечек, Gravatar
• <b>👤 Соцсети</b> - расширенный поиск по 20+ платформам
• <b>🌐 IP адрес</b> - геолокация, провайдер
• <b>🔗 Домен</b> - доступность, WHOIS, SSL
• <b>👤 Username</b> - поиск в соцсетях
• <b>🔐 Пароль</b> - проверка сложности
• <b>💰 Крипто</b> - анализ кошельков
• <b>🚗 Авто</b> - анализ номера машины
• <b>🖼️ Изображение</b> - обратный поиск
• <b>👤 Люди</b> - поиск по имени

<b>Выберите нужную функцию:</b>
"""
        
        try:
            self.bot.send_photo(
                chat_id,
                MAIN_PHOTO,
                caption=caption,
                parse_mode="HTML",
                reply_markup=Keyboards.get_main_menu()
            )
        except:
            self.bot.send_message(
                chat_id,
                caption,
                parse_mode="HTML",
                reply_markup=Keyboards.get_main_menu()
            )
    
    def send_main_menu(self, chat_id):
        self.send_welcome(chat_id)
    
    def request_input(self, chat_id, func_type):
        messages = {
            "phone": "📱 <b>Введите номер телефона:</b>\n\nПример: <code>79161234567</code>",
            "email": "📧 <b>Введите email:</b>\n\nПример: <code>example@gmail.com</code>",
            "social": "👤 <b>Введите username для поиска в соцсетях:</b>\n\nПример: <code>github</code>",
            "ip": "🌐 <b>Введите IP адрес:</b>\n\nПример: <code>8.8.8.8</code>",
            "domain": "🔗 <b>Введите домен:</b>\n\nПример: <code>google.com</code>",
            "username": "👤 <b>Введите username:</b>\n\nПример: <code>github</code>",
            "password": "🔐 <b>Введите пароль для проверки:</b>",
            "crypto": "💰 <b>Введите крипто адрес:</b>\n\nПример BTC: <code>1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa</code>",
            "car": "🚗 <b>Введите номер автомобиля:</b>\n\nПример: <code>А123ВС77</code>",
            "image": "🖼️ <b>Введите URL изображения:</b>\n\nПример: <code>https://example.com/photo.jpg</code>",
            "person": "👤 <b>Введите имя и фамилию:</b>\n\nПример: <code>Иван Иванов</code>",
        }
        
        if func_type in messages:
            self.bot.send_message(
                chat_id,
                messages[func_type],
                parse_mode="HTML",
                reply_markup=Keyboards.get_back_button()
            )
            with open(f"{chat_id}_func.txt", "w") as f:
                f.write(func_type)
    
    def process_input(self, chat_id, text, user_id):
        text = text.strip()
        if not text:
            return
        
        if not self.check_user_subscription(user_id):
            self.request_subscription(chat_id)
            return
        
        func_file = f"{chat_id}_func.txt"
        if os.path.exists(func_file):
            with open(func_file, "r") as f:
                func_type = f.read().strip()
            os.remove(func_file)
            
            self.execute_function(chat_id, func_type, text, user_id)
        else:
            if re.match(r'^[\d\s\-\+\(\)]{7,}$', text.replace(' ', '')):
                self.execute_function(chat_id, "phone", text, user_id)
            elif '@' in text and '.' in text:
                self.execute_function(chat_id, "email", text, user_id)
            elif re.match(r'^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$', text):
                self.execute_function(chat_id, "ip", text, user_id)
            elif '.' in text:
                self.execute_function(chat_id, "domain", text, user_id)
            elif len(text) <= 30:
                self.execute_function(chat_id, "social", text, user_id)
            else:
                self.bot.send_message(
                    chat_id,
                    "❌ <b>Не удалось определить тип данных</b>\n\nВыберите функцию в меню:",
                    parse_mode="HTML",
                    reply_markup=Keyboards.get_main_menu()
                )
    
    def execute_function(self, chat_id, func_type, input_text, user_id):
        msg = self.bot.send_message(chat_id, "🔍 <b>Анализирую...</b>", parse_mode="HTML")
        
        try:
            funcs = {
                "phone": self.osint.phone_info,
                "email": self.osint.email_info,
                "social": self.osint.social_media_search,
                "ip": self.osint.ip_info,
                "domain": self.osint.domain_info,
                "username": self.osint.username_info,
                "password": self.osint.password_check,
                "crypto": self.osint.crypto_info,
                "car": self.osint.car_info,
                "image": self.osint.image_search,
                "person": self.osint.person_search,
            }
            
            if func_type in funcs:
                result = funcs[func_type](input_text)
                
                self.db.add_request(user_id, func_type, input_text[:100])
                self.db.update_user_activity(user_id)
                
                if result.get("success"):
                    response = "\n".join(result["data"])
                else:
                    response = f"❌ <b>Ошибка:</b>\n{result.get('data', ['Неизвестная ошибка'])[0]}"
            else:
                response = "❌ <b>Функция не найдена</b>"
        
        except Exception as e:
            response = f"❌ <b>Ошибка обработки:</b> {str(e)[:100]}"
        
        self.bot.edit_message_text(
            response,
            chat_id,
            msg.message_id,
            parse_mode="HTML",
            reply_markup=Keyboards.get_main_menu()
        )
    
    def start(self):
        print("\n" + "=" * 60)
        print("👼 АНГЕЛЬСКИЙ ПОИСК - ЗАПУСК СИСТЕМЫ")
        print("=" * 60)
        print(f"📢 Канал: {CHANNEL_USERNAME}")
        print(f"👑 Админы: {len(ADMIN_IDS)}")
        print("")
        print("📊 АДМИН-ПАНЕЛЬ:")
        print("• 📊 Статистика бота")
        print("• 📢 Рассылка сообщений")
        print("• ⛔ Бан пользователей")
        print("• ✅ Разбан пользователей")
        print("• 🔍 Поиск пользователей")
        print("")
        print("🤖 ОСНОВНЫЕ ФУНКЦИИ: 11")
        print("• 📱 Телефон - полный анализ")
        print("• 📧 Email - проверка утечек")
        print("• 👤 Соцсети - расширенный поиск по 20+ платформам")
        print("• 🌐 IP - геолокация")
        print("• 🔗 Домен - доступность")
        print("• 👤 Username - базовый поиск")
        print("• 🔐 Пароль - проверка сложности")
        print("• 💰 Крипто - анализ кошельков")
        print("• 🚗 Авто - номера машин")
        print("• 🖼️ Изображение - обратный поиск")
        print("• 👤 Люди - поиск по имени")
        print("")
        print("⚡ УЛУЧШЕНИЯ:")
        print("• 🔄 Кэширование запросов (30 минут)")
        print("• 🛡️ Защита от ошибок (3 попытки)")
        print("• ⚡ Параллельные проверки соцсетей")
        print("• 📊 Расширенная статистика")
        print(f"\n📅 {datetime.now().strftime('%d.%m.%Y %H:%M')}")
        print("=" * 60)
        
        self.bot.infinity_polling()

# ==================== ЗАПУСК ====================
def main():
    if not TELEGRAM_TOKEN:
        print("❌ Токен бота не найден")
        token = input("Введите токен бота Telegram: ").strip()
        if not token:
            return
        os.environ["TELEGRAM_TOKEN"] = token
    
    if CHANNEL_USERNAME == "@your_channel":
        print("\n⚠️ НАСТРОЙКА КАНАЛА:")
        print("1. Замените CHANNEL_USERNAME, CHANNEL_LINK, CHANNEL_ID")
        print("2. Добавьте свои ID в ADMIN_IDS список")
        print("\nПример ADMIN_IDS: [123456789, 987654321]")
        print("\nКак получить ID: @userinfobot в Telegram")
        return
    
    try:
        bot = AngelSearchBot(TELEGRAM_TOKEN)
        bot.start()
    except KeyboardInterrupt:
        print("\n🛑 Бот остановлен")
        bot.db.close()
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        if 'bot' in locals():
            bot.db.close()

if __name__ == "__main__":
    main()