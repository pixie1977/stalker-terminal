# -*- coding: utf-8 -*-
"""Преобразование текста в речь (TTS) на основе Silero."""
import os

import torch

from app.config.config import TTS_MODEL_PATH
from app.core.sound.sound_device_provider import play_sound
from app.utils.utils import Utils

SPEAKER_AIDAR = "aidar"
SPEAKER_BAYA = "baya"
SPEAKER_KSENIYA = "kseniya"
SPEAKER_XENIA = "xenia"
SPEAKER_RANDOM = "random"

DEVICE_CPU = "cpu"
DEVICE_CUDA = "cuda"

log = Utils.create_logger(__name__)


class Text2Speech:
    """TTS-движок на основе Silero."""

    def __init__(
        self,
        speaker: str = SPEAKER_KSENIYA,
        device: str = DEVICE_CPU,
        samplerate: int = 48000,
    ) -> None:
        self._speaker = speaker
        self._samplerate = samplerate
        self._device = torch.device(device)

        if not os.path.exists(TTS_MODEL_PATH):
            raise FileNotFoundError(f"Локальная модель не найдена: {TTS_MODEL_PATH}")
        log.info("Загружаем модель локально: %s", TTS_MODEL_PATH)
        model = torch.package.PackageImporter(TTS_MODEL_PATH).load_pickle(
            "tts_models", "model"
        )
        model.to(self._device)
        self._model = model
        self._audio_cache: dict[str, object] = {}

    def text_to_speech(self, text_in: str) -> None:
        """Преобразует текст в речь и воспроизводит звук."""
        audio = self._generate_audio(text_in)
        play_sound(audio, self._samplerate)

    def _generate_audio(self, text_in: str):
        """Генерирует аудио для текста с кэшированием."""
        if text_in in self._audio_cache:
            return self._audio_cache[text_in]

        if "<speak>" in text_in:
            generated_audio = self._model.apply_tts(
                ssml_text=text_in,
                speaker=self._speaker,
                sample_rate=self._samplerate,
            )
        else:
            generated_audio = self._model.apply_tts(
                text=text_in,
                speaker=self._speaker,
                sample_rate=self._samplerate,
            )
        self._audio_cache[text_in] = generated_audio
        return generated_audio

    def release(self) -> None:
        """Закрывает ресурсы (заглушка)."""
        pass


if __name__ == "__main__":
    sample_text = """
    <speak>
      <p>
          Когда я просыпаюсь, <prosody rate="x-slow">я говорю довольно медленно</prosody>.
          Потом я начинаю говорить своим обычным голосом,
          <prosody pitch="x-high"> а могу говорить тоном выше </prosody>,
          или <prosody pitch="x-low">наоборот, ниже</prosody>.
          Потом, если повезет – <prosody rate="fast">я могу говорить и довольно быстро.</prosody>
          А еще я умею делать паузы любой длины, например, две секунды <break time="2000ms"/>.
      </p>
    </speak>
    """
    tts = Text2Speech()
    tts.text_to_speech(sample_text)
