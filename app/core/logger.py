# -*- coding: utf-8 -*-
"""Настройка логгера приложения с ротацией файлов."""
import logging
import os
from logging.handlers import RotatingFileHandler

from app.config.config import ST_LOGS_DIR

LOGS_DIR = ST_LOGS_DIR or os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "logs"
)
os.makedirs(LOGS_DIR, exist_ok=True)
LOG_FILE_PATH = os.path.join(LOGS_DIR, "stt.log")

formatter = logging.Formatter(
    fmt="%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

handler = RotatingFileHandler(
    LOG_FILE_PATH, maxBytes=10 * 1024 * 1024, backupCount=5
)
handler.setFormatter(formatter)

logger = logging.getLogger("MBB_logger")
logger.setLevel(logging.INFO)
logger.addHandler(handler)

console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)
logger.addHandler(console_handler)

logger.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Возвращает дочерний логгер с указанным именем.

    Args:
        name: имя модуля или компонента.

    Returns:
        Экземпляр дочернего логгера.
    """
    return logger.getChild(name)
