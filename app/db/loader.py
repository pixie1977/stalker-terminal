# -*- coding: utf-8 -*-
"""Загрузка и валидация баз биометрических данных и доступа."""
import json
import pickle
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / "db" / "db.dat"
ACCESS_DB_PATH = BASE_DIR / "db" / "access_db.json"


def load_stalker_db() -> tuple[list, list]:
    """Безопасная загрузка pickle-базы с валидацией формата.

    Returns:
        Кортеж (encodings, names) — списки encoding-в и имён.
    """
    if not DB_PATH.exists():
        return [], []

    try:
        with open(DB_PATH, "rb") as f:
            db_data = pickle.load(f)
    except (EOFError, pickle.UnpicklingError) as exc:
        print(f"[CRITICAL] Database corrupted ({exc}). Safe exit.")
        sys.exit(1)
    except Exception as exc:
        print(f"[CRITICAL] Unexpected DB error ({exc}). Safe exit.")
        sys.exit(1)

    if not isinstance(db_data, dict):
        print(f"[CRITICAL] Expected dict, got {type(db_data).__name__}. Safe exit.")
        sys.exit(1)

    encodings = db_data.get("encodings", [])
    names = db_data.get("names", [])

    if not (isinstance(encodings, list) and isinstance(names, list)):
        print("[CRITICAL] encodings/names must be lists. Safe exit.")
        sys.exit(1)

    if len(encodings) != len(names):
        print("[WARN] encodings/names length mismatch — truncating to min")
        mini = min(len(encodings), len(names))
        return encodings[:mini], names[:mini]

    return encodings, names


def load_access_db() -> dict:
    """Загрузка базы доступа персонала из JSON.

    Returns:
        Словарь доступа или пустой словарь при ошибке.
    """
    if not ACCESS_DB_PATH.exists():
        print(f"[WARN] Access DB not found: {ACCESS_DB_PATH}")
        return {}

    try:
        with open(ACCESS_DB_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            print(f"[CRITICAL] Access DB format error: expected dict, got {type(data).__name__}")
            return {}
        return data
    except json.JSONDecodeError as exc:
        print(f"[CRITICAL] Access DB corrupted ({exc}).")
        return {}
    except Exception as exc:
        print(f"[CRITICAL] Unexpected access DB error ({exc}).")
        return {}


def get_blocked_names(access_db: dict) -> set:
    """Вернуть набор имён с locked = True."""
    return {
        name
        for name, info in access_db.items()
        if isinstance(info, dict) and info.get("locked", False)
    }
