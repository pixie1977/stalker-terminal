# -*- coding: utf-8 -*-
"""Воспроизведение аудио через Pygame с поддержкой многопоточности."""
import io
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pygame
import pygame._sdl2.audio as sdl2_audio
from pygame import mixer
from scipy.io import wavfile

from app.config.config import SOUND_DIR, TTS_SOUND_DEVICE_NAME

_mixer_lock = threading.Lock()

FREQUENCY = 48000
SIZE = -16
CHANNELS = 2
BUFFER = 2048
_AMBIENT_FILE = Path("ambient") / "zone_sound.mp3"


def _reconfigure_stdout() -> None:
    """Настраивает UTF-8 вывод на Windows."""
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")


def _initialize_mixer() -> None:
    """Инициализирует SDL и Pygame mixer с выбором аудиоустройства."""
    pygame.display.init()
    pygame.init()

    names = sdl2_audio.get_audio_device_names(False)

    if not names:
        print("⚠️ Не найдено ни одного аудиоустройства.")
        mixer.pre_init(FREQUENCY, SIZE, CHANNELS, BUFFER)
        mixer.init()
        print("✅ Mixer инициализирован с устройством по умолчанию.")
        return

    print(f"🎧 Доступные аудиоустройства: {names}")
    device_name = TTS_SOUND_DEVICE_NAME if TTS_SOUND_DEVICE_NAME != "default" else names[0]
    print(f"🔊 Используем устройство: {device_name}")

    mixer.pre_init(FREQUENCY, SIZE, CHANNELS, BUFFER)
    try:
        mixer.init(devicename=device_name)
        print(f"✅ Mixer инициализирован с устройством: {device_name}")
    except Exception as e:
        print(f"❌ Ошибка при инициализации с устройством '{device_name}': {e}")
        print("🔧 Пытаемся с дефолтным устройством...")
        mixer.pre_init(FREQUENCY, SIZE, CHANNELS, BUFFER)
        mixer.init()
        print("✅ Mixer инициализирован с дефолтным устройством.")


_reconfigure_stdout()
_initialize_mixer()


def play_sound(audio, samplerate):
    """Преобразует аудио в .wav и передаёт на воспроизведение.

    Args:
        audio: Аудиоданные (Tensor).
        samplerate: Частота дискретизации.
    """
    try:
        wav_data = (audio * 32767).numpy().astype(np.int16)
        buffer = io.BytesIO()
        wavfile.write(buffer, rate=samplerate, data=wav_data)
        buffer.seek(0)
        play_sound_mixer(buffer)
    except Exception as e:
        print(f"❌ Ошибка в play_sound: {e}")


def play_backround_ambient():
    """Воспроизводит фоновый ambient-звук."""
    ambient_sound_path = SOUND_DIR / _AMBIENT_FILE
    if ambient_sound_path.exists():
        pygame.mixer.music.load(str(ambient_sound_path))
        pygame.mixer.music.play(-1)
        pygame.mixer.music.set_volume(0.3)


def play_sound_mixer(audio_bytes):
    """Воспроизводит аудио из байтового потока.

    Args:
        audio_bytes: Байтовый поток .wav.
    """
    thread_name = threading.current_thread().name
    with _mixer_lock:
        try:
            sound = pygame.mixer.Sound(audio_bytes)
            channel_1 = pygame.mixer.Channel(1)
            channel_1.set_volume(1.0)
            channel_1.play(sound)
            while channel_1.get_busy():
                time.sleep(0.1)
        except Exception as e:
            print(f"❌ Ошибка при воспроизведении: {e}")
    print(f"🟢 {thread_name} освободил аудио")
