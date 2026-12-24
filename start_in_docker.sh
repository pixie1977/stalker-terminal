#!/bin/bash
# Останавливать скрипт при любой ошибке
set -e

echo "🚀 Запуск Stalker Terminal в Docker..."

# 1. Проверка модели (Критически важно, если папка с моделями монтируется как volume)
MODEL_PATH="./app/models/silero_model_ru.pt"
if [ ! -f "$MODEL_PATH" ]; then
    echo "❌ Ошибка: модель не найдена по пути $MODEL_PATH"
    echo "👉 Скачайте silero_model_ru.pt и поместите в папку app/models/ или проверьте Docker Volumes."
    exit 1
fi
echo "✅ Модель найдена: $MODEL_PATH"

# 2. Вывод отладочной информации в логи контейнера
echo "📦 Версия Python: $(python --version 2>&1)"
echo "🌍 API будет доступен на http://${ST_HOST:-0.0.0.0}:${ST_PORT:-8080}"

# 3. Проверка аудио-подсистемы ALSA/PulseAudio внутри Docker
if command -v pactl &> /dev/null; then
    echo "🔊 PulseAudio: доступен"
    pactl info | grep 'Server Name\|Library' || true
else
    echo "🔊 PulseAudio: не установлен (звук идет через стандартную ALSA драйверов контейнера)"
fi

# 4. Запуск приложения через exec
# Мы используем запуск модуля 'app.main', как и было.
# Главное, чтобы внутри app/main.py сервер Uvicorn запускался через threading, как мы разобрали выше.
echo "▶️ Запуск app.main..."
exec python -m app.main
