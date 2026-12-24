# -*- coding: utf-8 -*-
"""Управление RGB и IR камерами."""
import cv2

from app.config.config import IR_CAM_INDEX, RGB_CAM_INDEX


class CameraManager:
    """Управление захватом с RGB и IR камер."""

    def __init__(self) -> None:
        self._rgb_cap: cv2.VideoCapture | None = None
        self._ir_cap: cv2.VideoCapture | None = None

    def open_rgb(self) -> bool:
        """Открыть RGB-камеру. IR автоматически закрывается.

        Важно: RGB и IR камеры нельзя открывать одновременно —
        это вешает железо. При открытии одной вторая закрывается.
        """
        self.close_ir()  # гарантированно закрываем IR
        self._rgb_cap = cv2.VideoCapture(RGB_CAM_INDEX, cv2.CAP_DSHOW)
        return self.is_rgb_opened()

    def open_ir(self) -> bool:
        """Открыть IR-камеру. RGB автоматически закрывается.

        Важно: RGB и IR камеры нельзя открывать одновременно —
        это вешает железо. При открытии одной другая закрывается.
        """
        self.close_rgb()  # гарантированно закрываем RGB
        self._ir_cap = cv2.VideoCapture(IR_CAM_INDEX, cv2.CAP_DSHOW)
        return self.is_ir_opened()

    def read_rgb(self) -> tuple[bool, object | None]:
        """Считать кадр с RGB-камеры. (success, frame)."""
        if not self.is_rgb_opened():
            return False, None
        return self._rgb_cap.read()

    def read_ir(self) -> tuple[bool, object | None]:
        """Считать кадр с IR-камеры. (success, frame)."""
        if not self.is_ir_opened():
            return False, None
        return self._ir_cap.read()

    def read_current(self) -> tuple[bool, object | None]:
        """Считать кадр с активной камеры (IR в приоритете)."""
        if self.is_ir_opened():
            return self._ir_cap.read()
        if self.is_rgb_opened():
            return self._rgb_cap.read()
        return False, None

    def close_rgb(self) -> None:
        """Закрыть RGB-камеру."""
        if self.is_rgb_opened():
            self._rgb_cap.release()
        self._rgb_cap = None

    def close_ir(self) -> None:
        """Закрыть IR-камеру."""
        if self.is_ir_opened():
            self._ir_cap.release()
        self._ir_cap = None

    def close_all(self) -> None:
        """Закрыть все камеры."""
        self.close_rgb()
        self.close_ir()

    def is_rgb_opened(self) -> bool:
        return self._rgb_cap is not None and self._rgb_cap.isOpened()

    def is_ir_opened(self) -> bool:
        return self._ir_cap is not None and self._ir_cap.isOpened()
