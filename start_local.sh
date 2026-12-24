#!/bin/bash
set -e

echo "🚀 Запуск Stalker Terminal (Локальный режим)..."

# 1. Задаем локальные переменные окружения по умолчанию (если они еще не заданы в системе)
export ST_HOST="${ST_HOST:-127.0.0.1}"
export ST_PORT="${ST_PORT:-8080}"
export ST_LOG_LEVEL="${ST_LOG_LEVEL:-info}"

# 2. Проверка и активация виртуального окружения
VENV_DIR="./venv"

if [ ! -d "$VENV_DIR" ]; then
    echo "📁 Создаём виртуальное окружение..."
    python3 -m venv "$VENV_DIR"
else
    echo "✅ Виртуальное окружение найдено."
fi

# Активация venv
source "$VENV_DIR/bin/activate"

# 3. Установка и обновление зависимостей (исправлено обновление pip)
if [ ! -f "$VENV_DIR/.requirements_installed" ] || [ "requirements.txt" -nt "$VENV_DIR/.requirements_installed" ]; then
    echo "📦 Обновляем pip и устанавливаем зависимости из requirements.txt..."
    pip install --no-cache-dir --upgrade pip
    pip install --no-cache-dir -r requirements.txt
    touch "$VENV_DIR/.requirements_installed"
else
    echo "✅ Зависимости актуальны."
fi

# 4. Проверка модели
MODEL_PATH="./app/models/silero_model_ru.pt"
if [ ! -f "$MODEL_PATH" ]; then
    echo "❌ Ошибка: модель не найдена по пути $MODEL_PATH"
    echo "👉 Скачайте silero_model_ru.pt и поместите в папку app/models/"
    exit 1
fi
echo "✅ Модель найдена: $MODEL_PATH"

echo "📦 Версия Python: $(python --version 2>&1)"
echo "🌍 API будет доступен на http://$ST_HOST:$ST_PORT"

# 5. Проверка звуковой подсистемы PulseAudio
if command -v pactl &> /dev/null; then
    echo "🔊 PulseAudio: доступен"
    pactl info | grep 'Server Name\|Library' || true
else
    echo "🔊 PulseAudio: не установлен локально"
fi

# 6. Запуск приложения
echo "▶️ Запуск app.main..."
exec python -m app.main
