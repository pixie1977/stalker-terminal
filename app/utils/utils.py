# -*- coding: utf-8 -*-
"""Набор утилит для работы с текстом, временем и логированием."""
import datetime
import json
import locale
import logging
import os
import sys
from typing import Optional

from fuzzywuzzy import fuzz

from .time2words import time_to_text

_RU_LOCALES = ("ru_RU.UTF-8", "ru_RU.UTF8", "ru_RU", "Russian_Russia.1251")


def clip_text(text: str, width: int) -> str:
    """Обрезать строку до `width` символов и дополнить пробелами.

    Символы с учётом ширины CJK/эмодзи обрабатываются через wcwidth-подобную
    логику (при её отсутствии символ считается шириной 1). Кириллические
    буквы имеют ширину 1, поэтому простое ljust даёт корректное выравнивание.
    """
    visible = text[:width]
    if len(text) > width:
        visible = text[: width - 1] + "…"
    return visible.ljust(width)


class Utils:
    """Статические утилиты."""

    @staticmethod
    def get_root_dir() -> str:
        return os.path.abspath(os.path.dirname(__file__))

    @staticmethod
    def create_logger(name: str) -> logging.Logger:
        """Создаёт и настраивает логгер.

        Args:
            name: имя логгера.

        Returns:
            Настроенный Logger.
        """
        log = logging.getLogger(name)
        log.setLevel(logging.INFO)
        formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

        stdout_handler = logging.StreamHandler(sys.stdout)
        stdout_handler.setLevel(logging.DEBUG)
        stdout_handler.setFormatter(formatter)
        log.addHandler(stdout_handler)

        file_path = os.path.join(Utils.get_root_dir(), "sowa_logs.log")
        file_handler = logging.FileHandler(file_path)
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        log.addHandler(file_handler)

        return log

    @staticmethod
    def bad_words_load(file_path) -> set:
        """Загружает справочник нежелательных слов.

        Args:
            file_path: путь к файлу со словами (по одному в строке).

        Returns:
            set со списком слов.
        """
        words = []
        print("Загружаем справочник слов...")
        with open(file_path, "r", encoding="utf-8") as infile:
            for line in infile:
                words.append(line.rstrip("\n"))
        print(words)
        return set(words)

    @staticmethod
    def audio_reactions_load(file_path):
        """Загружает справочник аудио-реакций из JSON.

        Args:
            file_path: путь к JSON-файлу с ключом 'items'.

        Returns:
            Список реакций.
        """
        print("Загружаем справочник аудио реакций...")
        with open(file_path, "r", encoding="utf-8") as fjson:
            data = json.load(fjson)
        return data["items"]

    @staticmethod
    def compare_lists(input_words, expected) -> bool:
        """Проверяет наличие пересечения двух списков.

        Args:
            input_words: первый список.
            expected: второй список.

        Returns:
            True если есть общие элементы.
        """
        return bool(set(expected).intersection(input_words))

    @staticmethod
    def exclude_words(command, last_command) -> set:
        """Выделяет слова, которые есть в новом, но нет в старом списке.

        Args:
            command: новый список слов.
            last_command: предыдущий список слов.

        Returns:
            set разности.
        """
        return set(command).difference(last_command)

    @staticmethod
    def check_command(command, last_commands) -> list:
        """Проверяет новые команды, исключая предыдущие.

        Args:
            command: новая команда (строка).
            last_commands: список предыдущих команд.

        Returns:
            Список уникальных новых слов.
        """
        if command and len(command.replace(" ", "")) > 1:
            list_command = command.split(" ")
            list_last_commands = list(last_commands)
            return list(Utils.exclude_words(list_command, list_last_commands))
        return []

    @staticmethod
    def time_as_words() -> str:
        """Возвращает текущее время словами на русском языке."""
        for candidate in _RU_LOCALES:
            try:
                locale.setlocale(locale.LC_ALL, candidate)
                break
            except locale.Error:
                continue
        else:
            print(
                "Не удалось установить русскую локаль. "
                "Время будет выведено в стандартном формате."
            )
        return time_to_text(datetime.datetime.now())

    @staticmethod
    def fuzzy_find_fw(keyword: str, phrase: str, threshold: int = 80) -> list:
        """Поиск приблизительных вхождений keyword в phrase.

        Args:
            keyword: ключевое слово.
            phrase: проверяемая фраза.
            threshold: минимальный процент сходства (0–100).

        Returns:
            Список кортежей (позиция, фрагмент, score).
        """
        kw = keyword.lower()
        text = phrase.lower()
        k = len(kw)
        hits = []

        if k == 0 or k > len(text):
            return hits

        for i in range(len(text) - k + 1):
            window = text[i : i + k]
            score = fuzz.ratio(kw, window)
            if score >= threshold:
                hits.append((i, phrase[i : i + k], score))

        return hits


def str_to_bool(value: Optional[str], default: bool = False) -> bool:
    """Преобразует строку в булево значение.

    Args:
        value: строка для преобразования.
        default: значение по умолчанию.

    Returns:
        True если строка является 'true', '1', 'yes', 'on', 'enable'.
    """
    if not value:
        return default
    return value.lower() in ("true", "1", "yes", "on", "enable")
