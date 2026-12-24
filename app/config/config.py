# -*- coding: utf-8 -*-
"""Конфигурация приложения из переменных окружения."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Корень репозитория: app/config/config.py -> app/config -> app -> repo root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

MODELS_DIR = PROJECT_ROOT / "app" / "models"
SOUND_DIR = PROJECT_ROOT / "app" / "sound"


def _get_env(name: str, default: str | None = None) -> str:
    """Возвращает переменную окружения или значение по умолчанию."""
    value = os.getenv(name) or default
    if value is None:
        raise ValueError(f"Не задана переменная окружения {name} в .env")
    return value


def _get_env_int(name: str, default: int) -> int:
    """Возвращает целочисленную переменную окружения."""
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        raise ValueError(f"Переменная окружения {name} должна быть целым числом") from None


ST_PORT = _get_env_int("ST_PORT", 8080)
ST_HOST = _get_env("ST_HOST", "0.0.0.0")
ST_LOG_LEVEL = _get_env("ST_LOG_LEVEL", "info")

TTS_MODEL_PATH = os.getenv("TTS_MODEL_PATH") or os.getenv("LOCAL_MODEL_PATH")
if not TTS_MODEL_PATH:
    TTS_MODEL_PATH = MODELS_DIR / "silero_model_ru.pt"

TTS_SOUND_DEVICE_NAME = os.getenv("TTS_SOUND_DEVICE_NAME") or "default"

STT_VOSK_MODEL_PATH = os.getenv("STT_VOSK_MODEL_PATH")
if not STT_VOSK_MODEL_PATH:
    STT_VOSK_MODEL_PATH = MODELS_DIR / "vosk-model-small-ru-0.22"

STT_SOUND_DEVICE_INDEX = _get_env_int("STT_SOUND_DEVICE_INDEX", 0)

ST_DOC_ROOT = os.getenv("ST_DOC_ROOT")
if not ST_DOC_ROOT:
    ST_DOC_ROOT = PROJECT_ROOT / "app" / "content"

ST_SOUND_DEVICE_NAME = os.getenv("ST_SOUND_DEVICE_NAME")

ST_LOGS_DIR = os.getenv("ST_LOGS_DIR")

RGB_CAM_INDEX = _get_env_int("RGB_CAM_INDEX", 0)
IR_CAM_INDEX = _get_env_int("IR_CAM_INDEX", 0)
