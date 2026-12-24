# -*- coding: utf-8 -*-
"""Оркестратор STT (распознавание) и TTS (озвучка)."""
import time

from app.config.config import STT_SOUND_DEVICE_INDEX, STT_VOSK_MODEL_PATH
from app.core.queues import CommandType, SystemCommand
from app.core.sound.speech_to_text import Speech2Text
from app.core.sound.text_to_speech import Text2Speech
from app.core.sound.utils.stt_utils import start_listening

FRAME_DURATION = 1.0 / 30  # ~30 FPS


def run_sound_server(stt_data_queue, sound_command_queue, log_queue):
    """Запускает STT-слушание и TTS-обработку.

    Args:
        stt_data_queue: очередь для распознанного текста.
        sound_command_queue: очередь команд на озвучку.
        log_queue: очередь для логов.
    """

    def text_callback(text: str) -> None:
        cmd = SystemCommand(
            type=CommandType.STT_TEXT,
            payload={"raw_text": text},
            sender="Speech2Text",
        )
        stt_data_queue.put(cmd)
        log_queue.put(cmd)

    stt_engine = Speech2Text(
        model_path=STT_VOSK_MODEL_PATH,
        samplerate=16000,
        sound_device_index=STT_SOUND_DEVICE_INDEX,
    )

    start_listening(stt_engine, text_callback)

    tts_engine = Text2Speech()

    try:
        while True:
            start_time = time.time()

            if sound_command_queue is not None and not sound_command_queue.empty():
                cmd = sound_command_queue.get_nowait()
                if cmd is None:
                    break
                if cmd.type == CommandType.SAY_TEXT:
                    tts_engine.text_to_speech(cmd.payload.get("raw_text"))

            elapsed_time = time.time() - start_time
            sleep_time = FRAME_DURATION - elapsed_time
            if sleep_time > 0:
                time.sleep(sleep_time)

    except Exception as e:
        log_queue.put(f"Критическая ошибка в sound_server: {e}")
    finally:
        tts_engine.release()
        stt_engine.release()
        print("🔊 [Звук] Устройства освобождены.")
