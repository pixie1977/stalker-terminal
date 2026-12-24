#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт инициализации/обновления базы данных биометрии.

Берёт фотографии персонала из директории faces/, векторизует их
с помощью face_recognition и сохраняет в database.dat.
Оригинальные фотографии удаляются после успешной обработки.

Usage:
    python -m app.db.upgrade_db                  # Обработка фото из faces/
    python -m app.db.upgrade_db --dry-run        # Показ что будет сделано
    python -m app.db.upgrade_db --init-empty     # Создать пустую базу
    python -m app.db.upgrade_db --force          # Пересоздать базу без подтверждения
"""

import json
import os
import pickle
import re
import sys
from pathlib import Path
from typing import Optional

import face_recognition

BASE_DIR = Path(__file__).parent.parent.resolve()
DB_PATH = BASE_DIR / "db" / "db.dat"
ACCESS_DB_PATH = BASE_DIR / "db" / "access_db.json"
FACES_DIR = BASE_DIR / "faces"

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"}


def load_access_data() -> dict:
    """Загрузить access_db.json."""
    if not ACCESS_DB_PATH.exists():
        print(f"[WARN] access_db.json not found: {ACCESS_DB_PATH}")
        return {}
    with open(ACCESS_DB_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_existing_db() -> Optional[dict]:
    """Загрузить существующую базу, если она есть."""
    if DB_PATH.exists():
        try:
            with open(DB_PATH, "rb") as f:
                return pickle.load(f)
        except Exception as e:
            print(f"[WARN] Could not read existing DB: {e}")
    return None


def get_photo_files() -> list[tuple[str, str, Path]]:
    """Найти все фотографии в директории faces/.

    Возвращает список (базовое_имя_персонажа, полное_имя_файла, путь_к_файлу).
    Имя извлекается из имени файла — первые 2-3 слова или цифры отсекаются:
      eugen-1.jpg       -> eugen
      eugen_2.jpg       -> eugen
      eugen.3.jpg       -> eugen
      kruglov.jpg       -> kruglov
    """
    if not FACES_DIR.exists():
        print(f"[WARN] Faces directory not found: {FACES_DIR}")
        return []

    photos = []
    for file_path in sorted(FACES_DIR.iterdir()):
        if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_EXTENSIONS:
            stem = file_path.stem.lower()
            person_name = _extract_person_name(stem)
            photos.append((person_name, file_path.name, file_path))

    return photos


def _extract_person_name(stem: str) -> str:
    """Извлечь базовое имя персоны из имени файла.

    Примеры:
        eugen-1.jpg       -> eugen
        eugen_2.jpg       -> eugen
        eugen.3.jpg       -> eugen
        eugen_extra.jpg   -> eugen
        kruglov.jpg       -> kruglov
        strelok_v2.jpg    -> strelok
        john_doe_5.jpg    -> john_doe
    """
    # Убираем суффикс-номер (вида -1, _2, .3, -v2, _v2, -extra) и приводим к нижнему
    # регистру. Разделители — '-', '_' или '.'.
    name = stem.lower()

    # Убираем цифровой/буквенный суффикс у последнего сегмента.
    # Примеры: "eugen-1" -> "eugen", "strelok_v2" -> "strelok",
    #          "john_doe_5" -> "john_doe".
    suffix_re = re.compile(r'([-_\.])(v?\d+|extra|final|copy|photo|img)\d*$')
    name = suffix_re.sub('', name)

    # Отсекаем ведущие/хвостовые цифры и нормализуем разделители.
    name = re.sub(r'^[\d_-]+|[\d_-]+$', '', name)
    return name or stem.lower()


def encode_face(image_path: Path, name: str) -> Optional[list[float]]:
    """Векторизовать лицо на фотографии.

    Args:
        image_path: Путь к файлу фотографии.
        name: Имя персоны (для логирования).

    Returns:
        face_encoding как list[float] или None если лицо не найдено.
    """
    try:
        image = face_recognition.load_image_file(str(image_path))
    except Exception as e:
        print(f"  [ERROR] Could not load image: {image_path.name} ({e})")
        return None

    encodings = face_recognition.face_encodings(image)
    if not encodings:
        print(f"  [WARN] No face detected in: {image_path.name}")
        return None

    # Берём первое найденное лицо (предполагаем одно лицо на фото)
    return encodings[0].tolist()


def upgrade_db(dry_run: bool = False, force: bool = False) -> bool:
    """Обновить/создать базу данных биометрии.

    Args:
        dry_run: Если True — только показать что будет сделано.
        force: Если True — пересоздать базу без подтверждения.

    Returns:
        True если база обновлена или уже актуальна.
    """
    access_data = load_access_data()
    photo_files = get_photo_files()
    existing_db = load_existing_db()

    # --- Логирование ---
    print("=" * 60)
    print("  NII 'BIOMED' — Database Upgrade Utility v1.0")
    print("=" * 60)
    print()

    if not access_data:
        print("[WARN] access_db.json is empty")
    else:
        print(f"[INFO] Personnel in access_db.json: {len(access_data)}")
        for name, info in access_data.items():
            locked = " [BLOCKED]" if info.get("locked") else ""
            print(f"  - {name}: {info.get('l2', 'N/A')}{locked}")
        print()

    if not photo_files:
        print("[WARN] No photo files found in faces/")
        print("[INFO] Supported formats: " + ", ".join(sorted(SUPPORTED_EXTENSIONS)))
        print("[INFO] Place face photos with names matching access_db.json entries")
        print("       (e.g., 'eugen.jpg', 'strelok.png')")
        if dry_run:
            print("[DRY-RUN] No changes made.")
            return False

        # Создаём empty базу если нет фото
        if not existing_db:
            _create_empty_db()
        return True

    print(f"[INFO] Found {len(photo_files)} photo(s) in faces/:")
    for person_name, filename, photo_path in photo_files:
        access_info = ""
        if person_name in access_data:
            locked = " [BLOCKED]" if access_data[person_name].get("locked") else ""
            access_info = f"  -> {access_data[person_name].get('l2', 'N/A')}{locked}"
        print(f"  - {filename} ({person_name}){access_info}")
    print()

    if dry_run:
        print("[DRY-RUN] Would process the above photos and delete originals.")
        print("[DRY-RUN] No changes made.")
        return True

    # --- Подтверждение ---
    if not force:
        print("[CONFIRM] This will:")
        print(f"  1. Encode {len(photo_files)} face(s) into database.dat")
        print(f"  2. DELETE original photo(s) from faces/")
        print()
        answer = input("Proceed? [y/N]: ").strip().lower()
        if answer not in ("y", "yes"):
            print("[ABORT] Operation cancelled.")
            return False
        print()

    # --- Обработка ---
    encodings = []
    names = []
    deleted = []
    errors = []

    for person_name, filename, photo_path in photo_files:
        print(f"[PROCESS] {filename} ({person_name})...", end=" ")

        encoding = encode_face(photo_path, person_name)
        if encoding is None:
            errors.append((person_name, filename, "face not detected"))
            print("SKIPPED")
            continue

        encodings.append(encoding)
        names.append(person_name)
        deleted.append(photo_path)

        # Удаляем оригинал
        try:
            photo_path.unlink()
            print(f"OK [{len(encoding)}D] deleted")
        except Exception as e:
            print(f"OK [{len(encoding)}D] ERROR deleting: {e}")

    if not encodings:
        print("\n[ERROR] No faces were successfully encoded.")
        if errors:
            print("[ERRORS]")
            for name, filename, reason in errors:
                print(f"  - {filename} ({name}): {reason}")
        return False

    # --- Сохранение базы ---
    db_data = {
        "encodings": encodings,
        "names": names,
        "version": "1.0",
        "updated": "2026-08-22",
        "photo_count": len(encodings),
    }

    if existing_db:
        print(f"\n[UPDATE] Overwriting existing database ({len(names)} records)")
    else:
        print(f"\n[CREATE] Creating new database ({len(names)} records)")

    with open(DB_PATH, "wb") as f:
        pickle.dump(db_data, f)

    print(f"[OK] Database saved: {DB_PATH}")
    print(f"[OK] Total records: {len(names)}")
    print(f"[OK] Deleted {len(deleted)} photo(s): {[p.name for p in deleted]}")

    if errors:
        print(f"\n[WARN] {len(errors)} photo(s) failed:")
        for name, filename, reason in errors:
            print(f"  - {filename} ({name}): {reason}")
        print("[INFO] Original photos NOT deleted for failed entries.")
        return True

    return True


def _create_empty_db() -> None:
    """Создать пустую базу данных."""
    db_data = {
        "encodings": [],
        "names": [],
        "version": "1.0",
        "updated": "2026-08-22",
    }
    with open(DB_PATH, "wb") as f:
        pickle.dump(db_data, f)
    print(f"[OK] Empty database created: {DB_PATH}")


def main():
    """Точка входа."""
    args = sys.argv[1:]
    dry_run = "--dry-run" in args
    init_empty_flag = "--init-empty" in args
    force = "--force" in args

    if init_empty_flag:
        _create_empty_db()
        return

    upgrade_db(dry_run=dry_run, force=force)


if __name__ == "__main__":
    main()
