# Edu Platform

Локальная образовательная платформа. Минимальный скелет.

## Требования
- Python 3.10+
- Linux (Ubuntu Server)

## Установка (один раз)

```bash
# 1. Клонировать/скопировать проект в папку edu/
cd edu

# 2. Создать виртуальное окружение
python3 -m venv venv
source venv/bin/activate

# 3. Установить зависимости
pip install -r requirements.txt

# 4. Создать БД и первого учителя
python seed.py