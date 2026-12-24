# -*- coding: utf-8 -*-
"""Очереди и команды для межпроцессного взаимодействия."""
import multiprocessing
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

video_frame_queue = multiprocessing.Queue(maxsize=1)
video_command_queue = multiprocessing.Queue()
biometric_result_queue = multiprocessing.Queue(maxsize=1)
log_queue = multiprocessing.Queue()
stt_data_queue = multiprocessing.Queue()
sound_command_queue = multiprocessing.Queue()
face_detector_in_queue = multiprocessing.Queue()
face_detector_out_queue = multiprocessing.Queue()


class CommandType(str, Enum):
    """Типы команд между процессами."""

    STT_TEXT = "STT_TEXT"
    UPDATE_SETTINGS = "UPDATE_SETTINGS"
    PLAY_SOUND = "PLAY_SOUND"
    SAY_TEXT = "SAY_TEXT"
    TERMINAL_LOG = "TERMINAL_LOG"
    SWITCH_VIDEO_SOURCE = "SWITCH_VIDEO_SOURCE"
    SET_CAMERA_MODE = "SET_CAMERA_MODE"
    BIOMETRIC_SCAN_REQUEST = "BIOMETRIC_SCAN_REQUEST"
    BIOMETRIC_SCAN_RESULT = "BIOMETRIC_SCAN_RESULT"
    SHUTDOWN = "SHUTDOWN"
    RECOGNIZE = "RECOGNIZE"
    RECOGNIZE_COMPLETED = "RECOGNIZE_COMPLETED"
    DETECT_COMPLETED = "DETECT_COMPLETED"
    DETECT = "DETECT"


@dataclass
class SystemCommand:
    """Универсальный контейнер команд между процессами."""

    type: CommandType

    payload: dict[str, Any] = field(default_factory=dict)
    sender: str = "unknown"
