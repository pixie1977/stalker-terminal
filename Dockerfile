FROM python:3.11-slim

# Устанавливаем метаданные
LABEL maintainer="eugenmac56@gmail.com"
LABEL description="Stalker Terminal with Web Server & Pygame"

# Устанавливаем рабочую директорию
WORKDIR /app

# Системные зависимости:
# - Оставляем звук (libportaudio2, libasound2)
# - Добавляем SDL2 для Pygame (libsdl2-dev и др.)
# - Добавляем OpenGL и GLib для работы OpenCV/Камеры (libgl1-mesa-glx, libglib2.0-0)
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    libportaudio2 \
    libasound2 \
    build-essential \
    libsdl2-dev \
    libsdl2-image-dev \
    libsdl2-mixer-dev \
    libsdl2-ttf-dev \
    libgl1-mesa-glx \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Копируем requirements.txt и устанавливаем зависимости
COPY requirements.txt ./

# Исправлено: убрано дублирование pip install. Обновляем pip и ставим пакеты в один слой.
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Копируем остальные файлы проекта
COPY . .

# Делаем start.sh исполняемым
RUN chmod +x /app/start_in_docker.sh

# Экспорт переменных окружения по умолчанию
ENV ST_HOST=0.0.0.0
ENV ST_PORT=8080
ENV ST_LOG_LEVEL=info

# В Dockerfile инструкция EXPOSE не поддерживает динамические переменные из ENV на этапе сборки.
# Мы жестко прописываем порт 8080 (значение по умолчанию из ST_PORT).
EXPOSE 8080

# Точка входа
CMD ["/app/start_in_docker.sh"]
