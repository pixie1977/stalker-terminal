import multiprocessing
import os
import sys
import time

import pygame

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

from app.core.behaviour.terminal import (
    FSMContext,
    AuthState,
    fsm_step,
    apply_video_source,
    _shutdown,
)
from app.core.queues import (
    CommandType,
    SystemCommand,
    face_detector_in_queue,
    face_detector_out_queue,
    log_queue,
    sound_command_queue,
    stt_data_queue,
    video_command_queue,
    video_frame_queue,
)
from app.core.sound.sound_server import run_sound_server
from app.core.video.camera_manager import CameraManager
from app.core.video.face_detector import run_face_detector_process
from app.core.video.lcd import LCDDisplay
from app.core.web.httpd import run_web_server_process
from app.db.loader import (
    ACCESS_DB_PATH,
    get_blocked_names,
    load_access_db,
    load_stalker_db,
)


def main() -> None:
    """Запуск системы."""
    print(f"DB_PATH = {ACCESS_DB_PATH}")
    print("[INIT] Loading encrypted biometrics database.dat...")

    known_encodings, known_names = load_stalker_db()
    if not known_names:
        if ACCESS_DB_PATH.exists():
            print("[WARN] Database loaded but empty. Run upgrade_db.py first!")
        else:
            print("[CRITICAL WARN] database.dat NOT FOUND! Run upgrade_db.py first!")

    stalker_db = load_access_db()
    if not stalker_db:
        print("[WARN] Access DB is empty — personnel access disabled")

    blocked_names = get_blocked_names(stalker_db)

    camera = CameraManager()
    display = LCDDisplay()

    ctx = FSMContext(
        camera=camera,
        video_frame_queue=video_frame_queue,
        video_command_queue=video_command_queue,
        face_detector_in_queue=face_detector_in_queue,
        face_detector_out_queue=face_detector_out_queue,
        display=display,
        stalker_db=stalker_db,
        blocked_names=blocked_names,
        log_queue=log_queue,
    )

    state = AuthState.INIT

    pygame.init()
    clock = pygame.time.Clock()
    print(f"[Управление] Pygame запущен на основном ядре (PID: {os.getpid()})")
    running = True

    web_server_process = multiprocessing.Process(
        target=run_web_server_process,
        args=(video_frame_queue, log_queue),
        daemon=True,
    )
    web_server_process.start()

    sound_server_process = multiprocessing.Process(
        target=run_sound_server,
        args=(stt_data_queue, sound_command_queue, log_queue),
        daemon=True,
    )
    sound_server_process.start()

    face_detector_process = multiprocessing.Process(
        target=run_face_detector_process,
        args=(known_encodings, known_names, face_detector_in_queue, face_detector_out_queue, log_queue),
        daemon=True,
    )
    face_detector_process.start()

    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        # Обработка команд переключения источника видео из REST API.
        try:
            while not video_command_queue.empty():
                cmd = video_command_queue.get_nowait()
                if isinstance(cmd, SystemCommand) and cmd.type == CommandType.SWITCH_VIDEO_SOURCE:
                    state = apply_video_source(ctx, cmd.payload.get("source_type", ""))
        except Exception as e:
            print(f"[ERROR] video_command_queue: {e}")

        try:
            state = fsm_step(state, ctx)
        except Exception as e:
            print(f"[ERROR] FSM: {e}")
            state = AuthState.SEARCHING

        # Очистка log_queue (неблокирующая)
        while not log_queue.empty():
            try:
                print(f"[LOG]: {log_queue.get_nowait()}")
            except Exception:
                break

        clock.tick(30)

    pygame.quit()

    print("[SHUTDOWN] Signaling child processes...")

    # Закрываем очереди — это сигнал для дочерних процессов завершиться
    for queue in (video_frame_queue, stt_data_queue, face_detector_in_queue, sound_command_queue):
        try:
            queue.put(None, timeout=0.5)
        except Exception:
            pass

    time.sleep(0.5)

    # Даем процессам завершиться (daemon=True, умрут с main)
    for proc in (face_detector_process, sound_server_process, web_server_process):
        try:
            proc.join(timeout=5)
        except Exception:
            pass

    _shutdown(camera)
    print("[SHUTDOWN] System halted.")


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
