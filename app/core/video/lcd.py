# -*- coding: utf-8 -*-
"""Кроссплатформенный LCD вывод на консоль."""
import shutil
import sys

from app.utils.utils import clip_text

FRAME_WIDTH = 22
INNER_WIDTH = FRAME_WIDTH - 2


class LCDDisplay:
    """Рендерит стилизованный LCD-экран в терминал."""

    @staticmethod
    def display(l1: str, l2: str = "", l3: str = "", l4: str = "") -> None:
        """Очистить консоль и вывести LCD-рамку с 4 строками."""
        # Очистка терминала: ANSI-коды не работают в некоторых обёртках,
        # поэтому предпочитаем безопасную кросс-платформенную очистку.
        if sys.platform == "win32":
            print("\033[H\033[J", end="")
        else:
            print("\033c", end="")

        horizontal = "─" * FRAME_WIDTH
        print("┌" + horizontal + "┐")
        for line in (l1, l2, l3, l4):
            print("│" + clip_text(line, INNER_WIDTH) + "│")
        print("└" + horizontal + "┘")
