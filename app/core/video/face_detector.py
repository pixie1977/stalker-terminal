# -*- coding: utf-8 -*-
"""Обёртка над face_recognition для обнаружения и распознавания лиц."""
import time

import cv2
import face_recognition
import numpy as np

from app.core.queues import CommandType, SystemCommand


class FaceDetector:
    """Обнаружение и распознавание лиц в кадре."""

    TOLERANCE = 0.55

    def __init__(self, known_encodings: list, known_names: list) -> None:
        self._known_encodings: list = list(known_encodings)
        self._known_names: list = list(known_names)

    @property
    def known_count(self) -> int:
        return len(self._known_names)

    def detect_faces(self, frame: np.ndarray) -> list:
        """Вернуть список локаций лиц [top, right, bottom, left]."""
        # face_recognition ожидает RGB
        rgb_frame = self._to_rgb(frame)
        return face_recognition.face_locations(rgb_frame)

    def recognize(
        self,
        frame: np.ndarray,
        face_locations: list | None = None,
    ) -> str | None:
        """Распознать лицо в кадре. Имя или None."""
        rgb_frame = self._to_rgb(frame)

        if face_locations is None:
            face_locations = self.detect_faces(frame)

        if not face_locations:
            return None

        if not self._known_encodings:
            return None

        encodings = face_recognition.face_encodings(rgb_frame, face_locations)
        if not encodings:
            return None

        matches = face_recognition.compare_faces(
            self._known_encodings, encodings[0], tolerance=self.TOLERANCE
        )
        if True in matches:
            first_match_index = matches.index(True)
            return self._known_names[first_match_index]

        return None

    @staticmethod
    def _to_rgb(frame: np.ndarray) -> np.ndarray:
        """Конвертировать кадр в RGB (BGR или GRAY)."""
        if len(frame.shape) == 2 or frame.shape[-1] == 1:
            return cv2.cvtColor(frame, cv2.COLOR_GRAY2RGB)
        return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)


def run_face_detector_process(known_encodings, known_names, in_queue, out_queue, log_queue):
    """Цикл процесса-детектора: принимает DETECT/RECOGNIZE и возвращает результат."""
    detector = FaceDetector(known_encodings, known_names)
    if detector.known_count == 0:
        # Нет известных лиц — распознавание бессмысленно, но обнаружение работает.
        pass

    try:
        while True:
            if in_queue is None or in_queue.empty():
                time.sleep(0.05)
                continue

            cmd = in_queue.get_nowait()
            if cmd is None:
                break
            if cmd.type == CommandType.DETECT:
                frame = cmd.payload.get("frame")
                face_locations = detector.detect_faces(frame)
                out_queue.put_nowait(SystemCommand(
                    type=CommandType.DETECT_COMPLETED,
                    payload={"face_locations": face_locations},
                    sender="FaceDetector",
                ))
            elif cmd.type == CommandType.RECOGNIZE:
                frame = cmd.payload.get("frame")
                face_locations = detector.detect_faces(frame)
                if face_locations:
                    detected_name = detector.recognize(frame, face_locations)
                    out_queue.put_nowait(SystemCommand(
                        type=CommandType.RECOGNIZE_COMPLETED,
                        payload={"detected_name": detected_name},
                        sender="FaceDetector",
                    ))
    except Exception as e:
        log_queue.put(f"Критическая ошибка в FaceDetector: {e}")
