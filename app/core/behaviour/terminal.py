# -*- coding: utf-8 -*-
"""Конечный автомат биометрического терминала."""
import random
import time
from dataclasses import dataclass, field
from enum import Enum
from multiprocessing.queues import Queue

import cv2
import numpy as np

from app.core.queues import CommandType, SystemCommand
from app.core.video.camera_manager import CameraManager
from app.core.video.lcd import LCDDisplay

# ── Состояния ──────────────────────────────────────────────────────────


class AuthState(str, Enum):
    INIT = "INIT"
    SEARCHING = "SEARCHING"
    DETECTING_FACE_RGB = "DETECTING_FACE_RGB"
    DETECTING_FACE_IR = "DETECTING_FACE_IR"
    SEARCHING_IR = "SEARCHING_IR"
    VERIFYING = "VERIFYING"
    VERIFYING_WAITING = "VERIFYING_WAITING"
    ANTI_SPOOF = "ANTI_SPOOF"
    BLOCKED = "BLOCKED"
    ALLOWED = "ALLOWED"
    UNKNOWN = "UNKNOWN"
    SHUTDOWN = "SHUTDOWN"

# ── Константы ─────────────────────────────────────────────────────────

_LUX_THRESHOLD = 25
_DETECT_TIMEOUT = 3.0
_IR_RGB_CHECK_INTERVAL = 5.0  # увеличено с 3 до 5 сек
_QUEUE_GET_TIMEOUT = 1.0      # таймаут для неблокирующего ожидания
_SCAN_INTERVAL = 0.4          # период между сканированиями кадров
_VERIFY_DURATION = 1.8        # длительность IR-сканирования
_ANTI_SPOOF_DURATION = 6.0
_BLOCKED_DURATION = 6.0
_UNKNOWN_DURATION = 6.0
_ALLOWED_DURATION = 8.0

# ── Контекст ──────────────────────────────────────────────────────────


@dataclass
class FSMContext:
    camera: CameraManager = field(default_factory=CameraManager)
    face_detector_in_queue: Queue | None = None
    face_detector_out_queue: Queue | None = None
    display: LCDDisplay = field(default_factory=LCDDisplay)
    video_frame_queue: Queue | None = None
    video_command_queue: Queue | None = None
    log_queue: Queue | None = None
    stalker_db: dict = field(default_factory=dict)
    blocked_names: set = field(default_factory=set)
    last_scan_time: float = 0.0
    current_lux: float = 0.0
    ir_search_start: float = 0.0
    action_timer: float = 0.0
    detected_name: str = ""
    last_frame: np.ndarray | None = None
    active_mode: str = "rgb"
    rgb_open: bool = False
    ir_open: bool = False


# ── Утилиты ───────────────────────────────────────────────────────────

def _check_liveness(frame: np.ndarray) -> bool:
    """Оценка живости через вариацию Laplacian."""
    if len(frame.shape) == 3:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    else:
        gray = frame
    variance = cv2.Laplacian(gray, cv2.CV_64F).var()
    return 8 <= variance <= 400


def _to_rgb(frame: np.ndarray) -> np.ndarray:
    """Конвертировать кадр в RGB для отображения/распознавания."""
    if len(frame.shape) == 2 or frame.shape[-1] == 1:
        return cv2.cvtColor(frame, cv2.COLOR_GRAY2RGB)
    return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)


def _frame_lux(frame: np.ndarray) -> float:
    """Оценить освещённость как среднюю яркость кадра."""
    if len(frame.shape) == 3:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    else:
        gray = frame
    return float(np.mean(gray))


def _push_frame_to_queue(queue: Queue | None, frame: np.ndarray) -> None:
    """Сжать кадр в JPEG и отправить в очередь (без блокировки)."""
    if queue is None:
        return
    ret, buf = cv2.imencode('.jpg', frame)
    if not ret:
        return
    try:
        if not queue.empty():
            queue.get_nowait()
    except Exception:
        pass
    try:
        queue.put_nowait(buf.tobytes())
    except Exception:
        pass


def _get_from_queue(queue: Queue | None, timeout: float = _QUEUE_GET_TIMEOUT):
    """Чтение из очереди с таймаутом. Возвращает (cmd, timed_out)."""
    if queue is None:
        return None, True
    try:
        return queue.get(timeout=timeout), False
    except Exception:
        return None, True


def _return_to_searching(ctx: FSMContext) -> AuthState:
    return AuthState.SEARCHING if ctx.active_mode == "rgb" else AuthState.SEARCHING_IR


def apply_video_source(ctx: FSMContext, source_type: str) -> AuthState:
    """Переключить источник видеозахвата по команде из REST API.

    RGB и IR нельзя открывать одновременно, поэтому перед переключением
    закрываем текущую камеру и сбрасываем флаги состояния.
    """
    source_type = (source_type or "").lower()
    if source_type == "rgb":
        ctx.camera.close_ir()
        ctx.ir_open = False
        ctx.rgb_open = False
        ctx.active_mode = "rgb"
        return AuthState.SEARCHING
    if source_type == "ir":
        ctx.camera.close_rgb()
        ctx.rgb_open = False
        ctx.ir_open = False
        ctx.active_mode = "ir"
        return AuthState.SEARCHING_IR
    return _return_to_searching(ctx)


# ── FSM: dispatch ────────────────────────────────────────────────────

_STEP_MAP: dict[AuthState, callable] = {}


def fsm_step(state: AuthState, ctx: FSMContext) -> AuthState:
    handler = _STEP_MAP.get(state)
    return handler(ctx) if handler else AuthState.SHUTDOWN


# ── FSM: шаги ────────────────────────────────────────────────────────

def _step_init(ctx: FSMContext) -> AuthState:
    ctx.display.display(
        "== NII 'BIOMED' ==", "SYS VERSION: 6.20a",
        "HYBRID SHUTTER: OK", "INIT COMPLETED...",
    )
    time.sleep(2.0)
    return AuthState.SEARCHING


def _step_searching(ctx: FSMContext) -> AuthState:
    if not ctx.camera.is_rgb_opened():
        ctx.rgb_open = ctx.camera.open_rgb()
        if not ctx.rgb_open:
            return AuthState.SEARCHING

    success, frame_rgb = ctx.camera.read_rgb()
    if not success or frame_rgb is None:
        return AuthState.SEARCHING

    ctx.last_frame = frame_rgb.copy()
    _push_frame_to_queue(ctx.video_frame_queue, frame_rgb)

    ctx.display.display(
        "BUNKER SEC. SYSTEM", "STATUS: MONITORING",
        f"RAD: {random.uniform(14.1, 15.6):.1f} uR/h", "SCAN COLOR PERIMETER",
    )

    if time.time() - ctx.last_scan_time <= _SCAN_INTERVAL:
        return AuthState.SEARCHING

    ctx.last_scan_time = time.time()
    ctx.current_lux = _frame_lux(frame_rgb)

    if ctx.current_lux < _LUX_THRESHOLD:
        ctx.ir_search_start = time.time()
        ctx.camera.close_rgb()
        ctx.rgb_open = False
        ctx.active_mode = "ir"
        return AuthState.SEARCHING_IR

    ctx.face_detector_in_queue.put_nowait(SystemCommand(
        type=CommandType.DETECT, payload={"frame": frame_rgb}, sender="FaceDetector",
    ))
    return AuthState.DETECTING_FACE_RGB


def _step_detecting_face_rgb(ctx: FSMContext) -> AuthState:
    return _step_detecting_face(ctx, AuthState.DETECTING_FACE_RGB, AuthState.SEARCHING)


def _step_detecting_face_ir(ctx: FSMContext) -> AuthState:
    return _step_detecting_face(ctx, AuthState.DETECTING_FACE_IR, AuthState.SEARCHING_IR)


def _step_detecting_face(ctx: FSMContext, current: AuthState, fallback: AuthState) -> AuthState:
    """Ожидание результата обнаружения лица из очереди face_detector."""
    if ctx.face_detector_out_queue.empty():
        # Таймаут без ответа детектора — возврат к поиску.
        if time.time() - ctx.last_scan_time > _DETECT_TIMEOUT:
            ctx.last_scan_time = time.time()
            return fallback
        return current

    cmd, timed_out = _get_from_queue(ctx.face_detector_out_queue)
    if timed_out or cmd is None:
        return current

    if cmd.type == CommandType.DETECT_COMPLETED and cmd.payload.get("face_locations"):
        return AuthState.VERIFYING

    return fallback


def _step_searching_ir(ctx: FSMContext) -> AuthState:
    if not ctx.camera.is_ir_opened():
        ctx.ir_open = ctx.camera.open_ir()
        if not ctx.ir_open:
            return AuthState.SEARCHING_IR

    success, frame_ir = ctx.camera.read_ir()
    if not success or frame_ir is None:
        return AuthState.SEARCHING_IR

    ctx.last_frame = frame_ir.copy()
    _push_frame_to_queue(ctx.video_frame_queue, frame_ir)

    ctx.display.display(
        "BUNKER SEC. SYSTEM", "STATUS: NIGHT VISION",
        f"RAD: {random.uniform(14.1, 15.6):.1f} uR/h", "SCAN IR PERIMETER",
    )

    # Проверка RGB — не включился ли свет (каждые 5 сек)
    if time.time() - ctx.ir_search_start > _IR_RGB_CHECK_INTERVAL:
        ctx.ir_search_start = time.time()
        if ctx.camera.open_rgb():
            ctx.rgb_open = True
            success, frame_rgb = ctx.camera.read_rgb()
            if success and frame_rgb is not None:
                if _frame_lux(frame_rgb) >= _LUX_THRESHOLD:
                    ctx.camera.close_rgb()
                    ctx.rgb_open = False
                    ctx.active_mode = "rgb"
                    return AuthState.SEARCHING
            ctx.camera.close_rgb()
            ctx.rgb_open = False

        ctx.camera.open_ir()
        ctx.ir_open = True

    ctx.face_detector_in_queue.put_nowait(SystemCommand(
        type=CommandType.DETECT, payload={"frame": frame_ir}, sender="FaceDetector",
    ))
    return AuthState.DETECTING_FACE_IR


def _step_verifying(ctx: FSMContext) -> AuthState:
    if not ctx.camera.is_ir_opened():
        if not ctx.camera.open_ir():
            return AuthState.SEARCHING

    start = time.time()
    while time.time() - start < _VERIFY_DURATION:
        success, frame_ir = ctx.camera.read_ir()
        if not success or frame_ir is None:
            continue
        if _frame_lux(frame_ir) < 12:
            continue

        progress = int(((time.time() - start) / _VERIFY_DURATION) * 100)
        ctx.display.display(
            "!! OBJECT FOUND !!", "ANALYZING BIOMETRY",
            "SCANNING IR MATRIX", f"PROGRESS: {min(progress, 100)}%",
        )

        if not _check_liveness(frame_ir):
            return AuthState.ANTI_SPOOF

        ctx.face_detector_in_queue.put_nowait(SystemCommand(
            type=CommandType.RECOGNIZE, payload={"frame": frame_ir}, sender="_step_verifying",
        ))
        return AuthState.VERIFYING_WAITING

    return AuthState.SEARCHING


def _step_verifying_waiting(ctx: FSMContext) -> AuthState:
    cmd, timed_out = _get_from_queue(ctx.face_detector_out_queue, timeout=2.0)
    if timed_out or cmd is None:
        return AuthState.VERIFYING_WAITING

    if cmd.type != CommandType.RECOGNIZE_COMPLETED:
        return AuthState.SEARCHING

    # Переключаемся на RGB: open_rgb() сам закроет IR (аппаратное ограничение),
    # поэтому синхронизируем флаги состояния с реальной камерой.
    if ctx.camera.open_rgb():
        ctx.rgb_open = True
        ctx.ir_open = False
    else:
        ctx.rgb_open = False
    detected_name = cmd.payload.get("detected_name")
    ctx.detected_name = detected_name or ""

    if detected_name is None:
        if ctx.current_lux > _LUX_THRESHOLD:
            return AuthState.ANTI_SPOOF
        return AuthState.UNKNOWN
    if detected_name in ctx.blocked_names:
        return AuthState.BLOCKED
    if detected_name in ctx.stalker_db:
        return AuthState.ALLOWED
    return AuthState.UNKNOWN


def _step_timed(
    ctx: FSMContext,
    state: AuthState,
    display_title: str,
    display_lines: tuple[str, str],
    duration: float = 6.0,
) -> AuthState:
    if time.time() - ctx.action_timer >= duration:
        ctx.action_timer = time.time()
        return _return_to_searching(ctx)

    ctx.display.display(display_title, display_lines[0], display_lines[1],
                        f"TIMEOUT: {int(duration - (time.time() - ctx.action_timer))}s")
    return state


def _step_timed_access(ctx: FSMContext, duration: float = _ALLOWED_DURATION) -> AuthState:
    if time.time() - ctx.action_timer >= duration:
        ctx.action_timer = time.time()
        return _return_to_searching(ctx)

    stalker_data = ctx.stalker_db.get(ctx.detected_name, {})
    ctx.display.display(
        f"== WELCOME, {ctx.detected_name.upper()} =",
        stalker_data.get("l2", ""),
        "SCANNING HANDS/ITEMS",
        f"TIMEOUT: {int(duration - (time.time() - ctx.action_timer))}s",
    )
    return AuthState.ALLOWED


# ── Регистрация шагов в dispatch-таблице ─────────────────────────────

_STEP_MAP[AuthState.INIT] = _step_init
_STEP_MAP[AuthState.SEARCHING] = _step_searching
_STEP_MAP[AuthState.DETECTING_FACE_RGB] = _step_detecting_face_rgb
_STEP_MAP[AuthState.SEARCHING_IR] = _step_searching_ir
_STEP_MAP[AuthState.DETECTING_FACE_IR] = _step_detecting_face_ir
_STEP_MAP[AuthState.VERIFYING] = _step_verifying
_STEP_MAP[AuthState.VERIFYING_WAITING] = _step_verifying_waiting
_STEP_MAP[AuthState.ANTI_SPOOF] = lambda ctx: _step_timed(ctx, AuthState.ANTI_SPOOF,
    "!! ANTI-SPOOF ALERT !!", ("MIMICRY DETECTED", "PHOTO / PHONE BLOCK"),
    duration=_ANTI_SPOOF_DURATION)
_STEP_MAP[AuthState.BLOCKED] = lambda ctx: _step_timed(ctx, AuthState.BLOCKED,
    "!!!! WARNING !!!!", ("ACCESS DENIED", f"SUBJECT: {ctx.detected_name.upper() or 'UNKNOWN'}"),
    duration=_BLOCKED_DURATION)
_STEP_MAP[AuthState.ALLOWED] = _step_timed_access
_STEP_MAP[AuthState.UNKNOWN] = lambda ctx: _step_timed(ctx, AuthState.UNKNOWN,
    "== UNKNOWN OBJECT =", ("ACCESS RESTRICTED", "REPORT SENT TO GUARD"),
    duration=_UNKNOWN_DURATION)

# ── Shutdown ──────────────────────────────────────────────────────────


def _shutdown(camera: CameraManager) -> None:
    print("\n[SHUTDOWN] Releasing camera streams...")
    camera.close_all()
    cv2.destroyAllWindows()
    print("[SHUTDOWN] System halted.")
