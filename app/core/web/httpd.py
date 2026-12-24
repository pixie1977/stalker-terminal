#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FastAPI-сервер веб-интерфейса терминала."""
import asyncio
import collections
import json
import os
import time
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Form
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.config.config import ST_HOST, ST_LOG_LEVEL, ST_PORT
from app.core.queues import CommandType, SystemCommand, video_command_queue

app = FastAPI()

BASE_DIR = Path(__file__).resolve().parents[2]
ACCESS_DB_PATH = BASE_DIR / "db" / "access_db.json"
CONTENT_DIR = BASE_DIR / "content"

_video_queue = None
_log_queue = None
web_logs_history = collections.deque(maxlen=50)


def send_to_terminal_log(text: str):
    global _log_queue
    if _log_queue is not None:
        _log_queue.put(text)
    timestamp = time.strftime("%H:%M:%S")
    web_logs_history.append(f"[{timestamp}] {text}")


# ===================== MJPEG STREAM =====================


def _get_frame_from_queue():
    """Неблокирующее чтение кадра из multiprocessing.Queue."""
    global _video_queue
    if _video_queue is None:
        return None
    try:
        return _video_queue.get_nowait()
    except Exception:
        return None


@app.get("/video_feed")
async def video_feed():
    """MJPEG поток — каждый клиент читает напрямую из очереди."""
    return StreamingResponse(
        _mjpeg_frame_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


async def _mjpeg_frame_generator():
    """Генератор MJPEG: читает напрямую из multiprocessing.Queue."""
    while True:
        try:
            frame = await asyncio.to_thread(_get_frame_from_queue)
            if frame is not None and len(frame) > 0:
                # Гарантируем bytes — multiprocessing.Queue может вернуть numpy.array
                if not isinstance(frame, bytes):
                    frame = bytes(frame)
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n"
                    + frame
                    + b"\r\n"
                )
            else:
                await asyncio.sleep(0.033)  # ~30 FPS idle
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"[MJPEG] Generator error: {e}")
            await asyncio.sleep(0.1)


# ===================== LOGS =====================


@app.get("/api/logs")
def get_web_logs():
    return {"logs": list(web_logs_history)}


@app.post("/log")
def add_log(message: str = Form(...)):
    send_to_terminal_log(f"[WEB API] {message}")
    return {"status": "sent"}


# ===================== VIDEO CONTROLS =====================


class VideoSourceRequest(BaseModel):
    source_type: str = Field(..., description="'rgb' или 'ir'")


@app.post("/api/video/source")
def switch_video_source(req: VideoSourceRequest):
    supported = {"rgb", "ir"}
    if req.source_type not in supported:
        return {
            "status": "error",
            "message": f"Доступно: {', '.join(supported)}",
        }

    try:
        cmd = SystemCommand(
            type=CommandType.SWITCH_VIDEO_SOURCE,
            payload={"source_type": req.source_type},
            sender="web_api",
        )
        video_command_queue.put_nowait(cmd)
        return {"status": "ok", "message": f"Переключение на '{req.source_type}'"}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


# ===================== ACCESS DATABASE =====================


class AccessUpdateRequest(BaseModel):
    name: str
    l2: str = ""
    l3: str = ""
    l4: str = ""
    locked: bool = False


def _read_access_db():
    if not ACCESS_DB_PATH.exists():
        return None, "access_db.json не найден"
    try:
        with open(ACCESS_DB_PATH, "r", encoding="utf-8") as f:
            return json.load(f), None
    except json.JSONDecodeError:
        return None, "Ошибка парсинга access_db.json"


def _write_access_db(data: dict):
    with open(ACCESS_DB_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)


@app.get("/api/access")
def get_access_db():
    data, error = _read_access_db()
    if error:
        return {"status": "error", "message": error}
    return {"status": "ok", "data": [
        {"name": n, **info} for n, info in data.items()
    ]}


@app.post("/api/access")
def update_access_db(req: AccessUpdateRequest):
    data, error = _read_access_db()
    if error:
        return {"status": "error", "message": error}
    data[req.name] = {"l2": req.l2, "l3": req.l3, "l4": req.l4, "locked": req.locked}
    _write_access_db(data)
    return {"status": "ok", "message": f"Обновлена запись '{req.name}'"}


@app.post("/api/access/new")
def add_new_access(req: AccessUpdateRequest):
    data, error = _read_access_db()
    if error:
        return {"status": "error", "message": error}
    if req.name in data:
        return {"status": "error", "message": f"Пользователь '{req.name}' уже существует"}
    data[req.name] = {"l2": req.l2, "l3": req.l3, "l4": req.l4, "locked": req.locked}
    _write_access_db(data)
    return {"status": "ok", "message": f"Добавлен пользователь '{req.name}'"}


@app.delete("/api/access/{name}")
def delete_access_entry(name: str):
    data, error = _read_access_db()
    if error:
        return {"status": "error", "message": error}
    if name not in data:
        return {"status": "error", "message": f"Пользователь '{name}' не найден"}
    del data[name]
    _write_access_db(data)
    return {"status": "ok", "message": f"Удалён пользователь '{name}'"}


# ===================== SERVER STARTUP =====================


def run_web_server_process(video_queue, log_queue):
    global _video_queue, _log_queue
    _video_queue = video_queue
    _log_queue = log_queue

    print(f"[Управление] Веб-сервер запущен (PID: {os.getpid()})...")
    uvicorn.run(app, host=ST_HOST, port=ST_PORT, log_level=ST_LOG_LEVEL)


# ===================== STATIC FILE ROUTES =====================


@app.get("/")
async def root():
    return FileResponse(str(CONTENT_DIR / "index.html"))


@app.get("/access")
async def access_page():
    return FileResponse(str(CONTENT_DIR / "access.html"))
