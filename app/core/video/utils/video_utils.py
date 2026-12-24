# -*- coding: utf-8 -*-
"""Генератор MJPEG-потока из очереди кадров."""
import time

import cv2
import numpy as np


def create_mjpeg_generator(video_queue):
    """Создаёт генератор MJPEG-потока из очереди.

    Args:
        video_queue: очередь с JPEG-байтами кадров.

    Returns:
        Генератор, отдающий multipart-фреймы.
    """
    placeholder_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    cv2.putText(
        placeholder_frame,
        "CONNECTING TO CAMERA CORE...",
        (90, 250),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (20, 255, 20),
        2,
        cv2.LINE_AA,
    )
    _, placeholder_buffer = cv2.imencode(".jpg", placeholder_frame)
    placeholder_bytes = placeholder_buffer.tobytes()

    last_good_frame = placeholder_bytes

    def generator():
        nonlocal last_good_frame
        while True:
            try:
                if video_queue is not None and not video_queue.empty():
                    last_good_frame = video_queue.get_nowait()

                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n"
                    + last_good_frame
                    + b"\r\n"
                )
                time.sleep(0.03)

            except Exception:
                time.sleep(0.01)

    return generator
