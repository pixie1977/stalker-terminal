"""
Утилиты для работы с распознаванием речи: запуск прослушивания, управление очередью сообщений.
"""

from __future__ import annotations

import asyncio
import threading
from typing import Callable, Optional

from app.core.sound.speech_to_text import Speech2Text

# Глобальные переменные
listening_active = False
latest_transcript = ""
main_loop: asyncio.AbstractEventLoop | None = None  # Будет установлен из основного потока


def is_listening_active() -> bool:
    """
    Проверяет, активно ли прослушивание микрофона.

    :return: True, если прослушивание активно.
    """
    return listening_active


def set_event_loop(loop: asyncio.AbstractEventLoop) -> None:
    """
    Устанавливает основной event loop для использования в фоновых потоках.

    :param loop: цикл событий из основного потока.
    """
    global main_loop
    main_loop = loop


def run_stt_listener(
    stt_engine: Speech2Text,
    callback: Optional[Callable[[str], None]],
) -> None:
    """
    Фоновая функция, запускающая прослушивание микрофона.

    :param stt_engine: экземпляр движка распознавания речи.
    :param callback: опциональная функция обратного вызова при распознавании.
    """
    global listening_active
    listening_active = True
    print("🎙️ Запуск прослушивания микрофона...")

    try:
        for text in stt_engine.listen():
            if not listening_active:
                break
            if callback is not None:
                callback(text)
    except Exception as e:
        print(f"❌ Ошибка в фоновом потоке STT: {e}")
    finally:
        listening_active = False


def start_listening(
    stt_engine: Speech2Text,
    on_result_callback: Optional[Callable[[str], None]] = None,
) -> dict[str, str]:
    """
    Запускает фоновое прослушивание микрофона в отдельном потоке.

    :param stt_engine: движок распознавания речи.
    :param on_result_callback: опциональный callback на каждое распознанное сообщение.
    :return: статус операции.
    """
    global listening_active
    if listening_active:
        return {"status": "already_running"}

    thread = threading.Thread(
        target=run_stt_listener,
        args=(stt_engine, on_result_callback),
        daemon=True,
    )
    thread.start()

    return {"status": "success"}


async def stop_listening() -> dict[str, str]:
    """
    Останавливает прослушивание микрофона.

    :return: статус операции.
    """
    global listening_active
    listening_active = False
    return {"status": "stopped"}
