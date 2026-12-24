# Stalker Terminal

Интерактивный биометрический терминал в стиле Science-Fiction/Horror.
Система распознаёт людей по лицу, определяет живое ли это лицо или подделка (фото/экран), и реагирует в зависимости от прав доступа.

---

## 📦 Быстрый старт

### 1. Виртуальное окружение

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate
```

### 2. Установка зависимостей

```bash
pip install -r requirements.txt
```

### 3. Переменные окружения

Скопируйте `.env_example` → `.env` и заполните значения.

### 4. Запуск

```bash
python -m app.main
```

---

## 🏗 Архитектура

```
┌─────────────────────────────────────────────────────┐
│                    main.py (Pygame)                  │
│                                                      │
│   FSM  ◄──►  камера  ──►  video_frame_queue  ──►  FastAPI  ──►  браузер
│   │                                       │
│   ▼                                       ▼
│   звук  ◄──  microphone  ◄──  STT          sound_command_queue
│   │                                      (web → TTS)
│   ▼
│   TTS  ──►  динамик
└─────────────────────────────────────────────────────┘
```

**4 процесса** (multiprocessing):

| Процесс | Задача |
|---|---|
| `main.py` (основной) | Pygame UI + FSM (конечный автомат) + координатор |
| `web_server` | FastAPI, MJPEG streaming, логирование, REST API |
| `sound_server` | Распознавание речи (STT) + озвучка (TTS) |
| `face_detector` | Обнаружение и распознавание лиц (face_recognition) |

### Очереди (multiprocessing.Queue)

| Очередь | Направление | Данные |
|---|---|---|
| `video_frame_queue` | FSM → FastAPI | Сжатые JPEG-кадры |
| `video_command_queue` | FastAPI → FSM | Команды переключения камеры |
| `log_queue` | Все → main.py | Текстовые логи |
| `stt_data_queue` | STT → основной процесс | Распознанный текст |
| `sound_command_queue` | FastAPI → TTS | Текст для озвучки |
| `face_detector_in_queue` | FSM → детектор | Кадры + команды DETECT/RECOGNIZE |
| `face_detector_out_queue` | детектор → FSM | Результаты обнаружения/распознавания |

---

## 🧠 Конечный автомат (FSM)

Терминал работает как конечный автомат. Каждый шаг возвращает следующее состояние.

### Состояния

```
INIT
  │
  ▼
SEARCHING (RGB)
  │
  ├─ лицо найдено ──────────────┐
  │                             ▼
  ├─ темно (<15 lux) ──► SEARCHING_IR (IR-камера)
  │                             │
  │                             ├─ лицо найдено ──┐
  │                             │                ▼
  │                             │         GOTO_IR
  │                             │                │
  │                             │                ▼
  │                             │         VERIFYING (IR-сканирование)
  │                             │                │
  │                             │                ├─ anti-spoof ──► ANTI_SPOOF (6с)
  │                             │                ├─ blocked ──────► BLOCKED (6с)
  │                             │                ├─ разрешён ─────► ALLOWED (8с)
  │                             │                └─ unknown ──────► UNKNOWN (6с)
  │                             │                       │
  │                             │                       └─► SEARCHING
  │                             │
  └─────────────────────────────┘
```

### Детали шагов

| Шаг | Что делает |
|---|---|
| `SEARCHING` | RGB-камера. Мониторит освещённость (lux) и ищет лица |
| `SEARCHING_IR` | IR-камера. Используется когда темно или RGB недоступна |
| `GOTO_IR` | Подготовка: закрывает обе камеры |
| `VERIFYING` | 1.8 сек IR-сканирования. Распознаёт лицо и проверяет живость (anti-spoof) |
| `ANTI_SPOOF` | Атака по фото/экрану. 6 сек тревоги |
| `BLOCKED` | Лицо в чёрном списке (locked=true в access_db.json). 6 сек блокировки |
| `ALLOWED` | Авторизованный персонал. Приветствие + 8 сек на действия |
| `UNKNOWN` | Неизвестное лицо. 6 сек уведомления охраны |

### Anti-spoofing (живое ли лицо?)

Камера проверяет вариацию Лапласиана на IR-кадре:
- **< 8** — слишком размыто (возможно фото на телефоне)
- **> 300** — слишком контрастно (возможно экран)
- В обоих случаях лицо считается «мёртвым»

---

## 📷 Камеры

### Жёсткое ограничение
**RGB и IR камеры нельзя открывать одновременно** — это вешает систему.
`CameraManager` автоматически закрывает одну камеру при открытии другой.

### Типы камер

| Камера | Использование |
|---|---|
| RGB | Основной поиск лиц, анализ освещённости |
| IR | Ночной поиск, anti-spoofing, верификация |

### Переключение источника

Через REST API:
```bash
curl -X POST http://localhost:8080/api/video/source \
  -H "Content-Type: application/json" \
  -d '{"source_type": "rgb"}'
```

---

## 🔐 Базы данных

### Биометрическая (`db.dat`)
Pickle-файл с encoding-ами известных лиц.
```
{
  "encodings": [...],  # numpy-массивы
  "names": [...]       # имена людей
}
```
Файл `app/db/db.dat`

### Доступа (`access_db.json`)
JSON-файл с правами доступа.
```json
{
  "eugen": {
    "l2": "Prof. Eugen",
    "l3": "Access: TOTAL",
    "l4": "PSI-STATUS: 100%"
  },
  "strelok": {
    "l2": "Subject: STRELOK",
    "l3": "Access: LOCKED",
    "l4": "PSI-STATUS: ERROR",
    "locked": true
  }
}
```
Файл `app/db/access_db.json`

**Как заблокировать:** добавить `"locked": true` в профиль.
**Как разрешить:** убрать ключ `locked` или установить в `false`.

---

## 🎤 Звук

### STT (распознавание речи)
- Движок: **Vosk** (модель `vosk-model-small-ru-0.22`)
- Аудио: микрофон 16 kHz, моно
- Распознанный текст → `stt_data_queue` → основной процесс

### TTS (озвучка)
- Движок: **Silero TTS** (модель `silero_model_ru.pt`)
- Аудио: 48 kHz, стерео
- Голос: Ksenya (по умолчанию)
- Воспроизведение: **Pygame mixer** с выбором устройства

---

## 🌐 Веб-интерфейс

| URL | Описание |
|---|---|
| `http://localhost:8080/` | Главная страница |
| `http://localhost:8080/video_feed` | MJPEG поток с камеры |
| `http://localhost:8080/docs` | Swagger API |
| `http://localhost:8080/api/logs` | JSON лог (последние 50 записей) |

### REST API

**Переключение камеры:**
```bash
POST /api/video/source
{"source_type": "rgb"}  # или "ir"
```

**Отправить лог:**
```bash
POST /log
text=Сообщение
```

**Озвучить текст:**
```bash
POST /api/tts
text=Привет
```

---

## 📂 Структура проекта

```
app/
├── main.py                          # Точка входа (Pygame + FSM)
├── config/
│   └── config.py                    # Все настройки из .env
├── core/
│   ├── behaviour/
│   │   └── terminal.py              # Конечный автомат (FSM)
│   ├── video/
│   │   ├── camera_manager.py        # Открытие/закрытие камер
│   │   ├── face_detector.py         # Обнаружение + распознавание лиц
│   │   ├── lcd.py                   # LCD-вывод на консоль
│   │   └── utils/video_utils.py     # MJPEG генератор
│   ├── web/
│   │   └── httpd.py                 # FastAPI сервер
│   ├── sound/
│   │   ├── sound_server.py          # STT + TTS оркестратор
│   │   ├── speech_to_text.py        # Vosk STT движок
│   │   ├── text_to_speech.py        # Silero TTS движок
│   │   ├── sound_device_provider.py # Pygame mixer
│   │   └── utils/stt_utils.py       # Запуск STT-потока
│   ├── queues.py                    # Очереди + SystemCommand
│   └── logger.py                    # Логгер с ротацией файлов
├── db/
│   ├── loader.py                    # Загрузка db.dat + access_db.json
│   ├── upgrade_db.py                # Инициализация биометрии из faces/
│   ├── db.dat                       # Биометрия (encodings)
│   └── access_db.json               # Права доступа
├── content/                         # index.html, access.html
└── utils/                           # Утилиты (http, utils)
```

---

## 🐳 Docker

```bash
docker build -t stalker-terminal .
docker run -p 8080:8080 \
  --device /dev/video0 \
  --device /dev/snd \
  --env-file .env \
  stalker-terminal
```

---

## 📝 Переменные окружения (.env)

| Переменная | Описание | По умолчанию |
|---|---|---|
| `ST_PORT` | Порт веб-сервера | `8080` |
| `ST_HOST` | Хост веб-сервера | `0.0.0.0` |
| `ST_LOG_LEVEL` | Уровень логов | `info` |
| `TTS_MODEL_PATH` | Путь к модели Silero | `models/silero_model_ru.pt` |
| `STT_VOSK_MODEL_PATH` | Путь к модели Vosk | `models/vosk-model-small-ru-0.22` |
| `STT_SOUND_DEVICE_INDEX` | Индекс микрофона | **обязательно** |
| `RGB_CAM_INDEX` | Индекс RGB камеры | `0` |
| `IR_CAM_INDEX` | Индекс IR камеры | `0` |

---

## 🔧 Разработка

```bash
python -m app.main
```

Логи пишутся в `app/logs/stt.log` с ротацией (5 файлов по 10 МБ).

---

## 📄 Лицензия

MIT
