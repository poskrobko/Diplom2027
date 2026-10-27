"""Резервное копирование: pg_dump -Fc → AES-256-GCM → backups/tourpodbor_<ГГГГММДД_ЧЧММСС>.dump.enc.

Пароль БД передаётся pg_dump через переменную окружения PGPASSWORD, а не в командной строке.
"""

import asyncio
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.models import Backup
from app.security.crypto import backup_cipher, decrypt_bytes, encrypt_bytes

FILE_RE = re.compile(r"^tourpodbor_\d{8}_\d{6}\.dump\.enc$")
DUMP_TIMEOUT_S = 600


class BackupError(Exception):
    pass


@dataclass
class PgTarget:
    host: str
    port: int
    database: str
    user: str
    password: str

    def env(self) -> dict[str, str]:
        return {**os.environ, "PGPASSWORD": self.password}

    def args(self) -> list[str]:
        return ["-h", self.host, "-p", str(self.port), "-U", self.user]


def pg_target(database_url: str) -> PgTarget:
    url = make_url(database_url)
    return PgTarget(
        url.host or "127.0.0.1", url.port or 5432, url.database or "", url.username or "", url.password or ""
    )


def pg_tool(settings: Settings, name: str) -> str:
    base = os.environ.get("PG_BIN") or settings.pg_bin
    exe = Path(base) / f"{name}.exe"
    if exe.exists():
        return str(exe)
    candidate = Path(base) / name
    return str(candidate) if candidate.exists() else name  # иначе — из PATH


def _run(cmd: list[str], env: dict[str, str]) -> None:
    try:
        proc = subprocess.run(cmd, env=env, capture_output=True, timeout=DUMP_TIMEOUT_S, check=False)
    except FileNotFoundError as exc:
        raise BackupError(f"Не найдена программа {Path(cmd[0]).name}: укажите каталог PostgreSQL в PG_BIN") from exc
    except subprocess.TimeoutExpired as exc:
        raise BackupError(f"{Path(cmd[0]).name}: превышено время ожидания") from exc
    if proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", errors="replace").strip().splitlines()
        raise BackupError(f"{Path(cmd[0]).name} завершился с ошибкой: {stderr[-1] if stderr else proc.returncode}")


def dump_to_encrypted_file(settings: Settings, target_dir: Path, now: datetime | None = None) -> Path:
    """Синхронная часть: pg_dump во временный файл, шифрование, запись в каталог копий."""
    target = pg_target(settings.database_url)
    target_dir.mkdir(parents=True, exist_ok=True)
    name = f"tourpodbor_{(now or datetime.now()).strftime('%Y%m%d_%H%M%S')}.dump.enc"
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "dump.bin"
        _run([pg_tool(settings, "pg_dump"), *target.args(), "-Fc", "-f", str(raw), target.database], target.env())
        data = encrypt_bytes(raw.read_bytes(), backup_cipher())
    path = target_dir / name
    path.write_bytes(data)
    return path


def rotate(target_dir: Path, keep: int) -> list[str]:
    """Оставляет `keep` последних копий; возвращает имена удалённых файлов."""
    files = sorted(
        (p for p in target_dir.glob("tourpodbor_*.dump.enc") if FILE_RE.match(p.name)),
        key=lambda p: p.name,
        reverse=True,
    )
    removed = []
    for old in files[keep:]:
        old.unlink(missing_ok=True)
        removed.append(old.name)
    return removed


async def create_backup(session: AsyncSession, user_id: int | None = None, target_dir: Path | None = None) -> Backup:
    """Создаёт копию и запись в таблице backups (в том числе при ошибке — со статусом error)."""
    settings = get_settings()
    target_dir = target_dir or settings.backups_dir
    try:
        path = await asyncio.to_thread(dump_to_encrypted_file, settings, target_dir)
    except Exception as exc:
        record = Backup(file_name="—", size_bytes=None, status="error", created_by=user_id, error_text=str(exc))
        session.add(record)
        await session.commit()
        return record
    record = Backup(file_name=path.name, size_bytes=path.stat().st_size, status="ok", created_by=user_id)
    session.add(record)
    removed = rotate(target_dir, settings.backups_keep)
    if removed:
        await session.execute(delete(Backup).where(Backup.file_name.in_(removed)))
    await session.commit()
    return record


def restore_from_file(settings: Settings, file: Path) -> None:
    """Расшифровка и pg_restore --clean --if-exists. Клиенты должны быть отключены."""
    target = pg_target(settings.database_url)
    data = decrypt_bytes(file.read_bytes(), backup_cipher())
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "dump.bin"
        raw.write_bytes(data)
        _run(
            [
                pg_tool(settings, "pg_restore"),
                *target.args(),
                "--clean",
                "--if-exists",
                "--no-owner",
                "-d",
                target.database,
                str(raw),
            ],
            target.env(),
        )


async def list_backups(session: AsyncSession) -> list[Backup]:
    return list((await session.scalars(select(Backup).order_by(Backup.created_at.desc(), Backup.id.desc()))).all())
