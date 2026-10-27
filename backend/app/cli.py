"""Команды обслуживания сервера: `python -m app.cli <команда>` (рабочий каталог — backend/).

migrate                               применить миграции текущей редакции и синхронизировать справочники
seed --path ..\\seed                   загрузить демо-данные (идемпотентно)
create-demo-users --output <файл>     создать admin/expert/tourist со случайными паролями
export-schema                         JSON-схема ProfileInput → shared/profile.schema.json
backup                                резервная копия БД (pg_dump + AES-256-GCM)
restore --file <имя> [--yes]          восстановление из копии (pg_restore --clean --if-exists)
embeddings-rebuild [--only-stale|--all]  пересчитать векторы достопримечательностей через ИИ-сервис
"""

import argparse
import asyncio
import contextlib
import json
import sys
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path

from app.config import BACKEND_DIR, SHARED_DIR, get_settings


def _console_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]


def _run_async(fn: Callable[[], Awaitable[int]]) -> int:
    async def wrapper() -> int:
        from app.db import dispose_engine

        try:
            return await fn()
        finally:
            await dispose_engine()

    return asyncio.run(wrapper())


def alembic_config():
    from alembic.config import Config

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return cfg


def migration_target(edition: str) -> str:
    """Курсовая — только ветка coursework; диплом — все ветки (coursework + diploma)."""
    return "heads" if edition == "diploma" else "coursework@head"


def cmd_migrate(_: argparse.Namespace) -> int:
    from alembic import command

    edition = get_settings().edition
    target = migration_target(edition)
    print(f"Применение миграций (редакция {edition}, цель {target})…")
    command.upgrade(alembic_config(), target)

    async def sync() -> int:
        from app.db import get_session_factory
        from app.services.reference_sync import sync_reference

        async with get_session_factory()() as session:
            report = await sync_reference(session)
        print(
            f"Справочники синхронизированы: добавлено критериев {report.criteria_added}, "
            f"категорий {report.categories_added}, удобств {report.amenities_added}"
        )
        return 0

    return _run_async(sync)


def cmd_seed(args: argparse.Namespace) -> int:
    from app.services.seed import SeedError, load_seed, missing_files

    path = Path(args.path).resolve()
    if not path.is_dir() or len(missing_files(path)) == 5:
        print(
            f"Демо-данные не найдены в каталоге {path}: загрузка пропущена. "
            "Ожидаются файлы countries.json, cities.json, climate.json, hotels.json, attractions.json."
        )
        return 0
    missing = missing_files(path)
    if missing:
        print(f"Внимание: нет файлов {', '.join(missing)} — загружаю то, что есть.")

    async def run() -> int:
        from app.db import get_session_factory

        async with get_session_factory()() as session:
            try:
                report = await load_seed(session, path)
            except SeedError as exc:
                print(f"Ошибка в демо-данных: {exc}. Ничего не загружено.", file=sys.stderr)
                return 1
        kinds = ("countries", "cities", "climate", "scores", "hotels", "attractions")
        labels = {
            "countries": "страны",
            "cities": "города",
            "climate": "климат",
            "scores": "оценки",
            "hotels": "отели",
            "attractions": "достопримечательности",
        }
        print(
            "Демо-данные загружены. Добавлено: " + ", ".join(f"{labels[k]} {report.created.get(k, 0)}" for k in kinds)
        )
        skipped = sum(report.skipped.values())
        if skipped:
            print(f"Уже существовали и пропущены: {skipped} записей.")
        return 0

    return _run_async(run)


def cmd_create_demo_users(args: argparse.Namespace) -> int:
    output = Path(args.output).resolve()

    async def run() -> int:
        from app.db import get_session_factory
        from app.services.auth import create_demo_users

        async with get_session_factory()() as session:
            created = await create_demo_users(session)
        if not created:
            print("Демо-пользователи уже существуют — ничего не создано, файл не изменён.")
            return 0
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("a", encoding="utf-8") as f:
            f.write(f"# Демо-аккаунты ТурПодбор, созданы {datetime.now():%Y-%m-%d %H:%M}\n")
            for email, role, password in created:
                f.write(f"{role}\t{email}\t{password}\n")
        # Пароли в консоль не выводятся — только в файл.
        print(
            f"Создано пользователей: {len(created)} ({', '.join(e for e, _, _ in created)}). Пароли записаны в {output}"
        )
        return 0

    return _run_async(run)


def cmd_export_schema(_: argparse.Namespace) -> int:
    from app.schemas.profiles import ProfileInput

    target = SHARED_DIR / "profile.schema.json"
    schema = ProfileInput.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    target.write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"JSON-схема профиля записана: {target}")
    return 0


def cmd_backup(_: argparse.Namespace) -> int:
    async def run() -> int:
        from app.db import get_session_factory
        from app.services.backup import create_backup

        async with get_session_factory()() as session:
            record = await create_backup(session)
        if record.status != "ok":
            print(f"Ошибка резервного копирования: {record.error_text}", file=sys.stderr)
            return 1
        print(f"Резервная копия создана: {get_settings().backups_dir / record.file_name} ({record.size_bytes} байт)")
        return 0

    return _run_async(run)


def cmd_restore(args: argparse.Namespace) -> int:
    from app.security.crypto import CryptoError
    from app.services.backup import BackupError, restore_from_file

    settings = get_settings()
    file = Path(args.file)
    if not file.is_file():
        file = settings.backups_dir / args.file
    if not file.is_file():
        print(f"Файл резервной копии не найден: {args.file}", file=sys.stderr)
        return 1
    if not args.yes:
        print("Восстановление заменит текущие данные. Остановите сервер и клиентов перед продолжением.")
        if input("Продолжить? (да/нет): ").strip().lower() not in {"да", "д", "yes", "y"}:
            print("Отменено.")
            return 1
    try:
        restore_from_file(settings, file)
    except (BackupError, CryptoError) as exc:
        print(f"Ошибка восстановления: {exc}", file=sys.stderr)
        return 1
    print(f"База данных восстановлена из {file.name}")
    return 0


def cmd_embeddings_rebuild(args: argparse.Namespace) -> int:
    settings = get_settings()

    async def run() -> int:
        from app.ai_client import AIClient, AIServiceError
        from app.db import get_session_factory
        from app.services.embeddings import rebuild_embeddings

        factory = get_session_factory()
        ai = AIClient.from_settings(settings, factory)
        try:
            health = await ai.health()
            if health is None:
                print(f"ИИ-сервис недоступен по адресу {settings.ai_service_url} — векторы не пересчитаны.")
                return 1
            if not (health.get("embeddings") or {}).get("available", True):
                print("Модель эмбеддингов недоступна — векторы не пересчитаны, повторите позже.")
                return 1
            async with factory() as session:
                try:
                    report = await rebuild_embeddings(session, ai, only_stale=not args.all)
                except AIServiceError as exc:
                    print(f"Не удалось получить векторы от ИИ-сервиса: {exc}")
                    return 1
        finally:
            await ai.aclose()
        print(
            f"Векторы достопримечательностей: обработано {report.processed}, "
            f"пропущено (актуальны) {report.skipped}, ошибок {report.failed}"
        )
        return 1 if report.failed and not report.processed else 0

    return _run_async(run)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Обслуживание сервера «ТурПодбор»")
    sub = parser.add_subparsers(dest="command", required=True, metavar="команда")

    sub.add_parser("migrate", help="применить миграции и синхронизировать справочники").set_defaults(func=cmd_migrate)

    p = sub.add_parser("seed", help="загрузить демо-данные")
    p.add_argument("--path", default=str(BACKEND_DIR.parent / "seed"), help="каталог с JSON-файлами")
    p.set_defaults(func=cmd_seed)

    p = sub.add_parser("create-demo-users", help="создать демо-аккаунты")
    p.add_argument("--output", default=str(BACKEND_DIR.parent / "runtime" / "demo-accounts.txt"))
    p.set_defaults(func=cmd_create_demo_users)

    sub.add_parser("export-schema", help="экспорт JSON-схемы профиля").set_defaults(func=cmd_export_schema)
    sub.add_parser("backup", help="создать резервную копию").set_defaults(func=cmd_backup)

    p = sub.add_parser("restore", help="восстановить из резервной копии")
    p.add_argument("--file", required=True, help="имя файла в каталоге backups или путь к нему")
    p.add_argument("--yes", action="store_true", help="не спрашивать подтверждение")
    p.set_defaults(func=cmd_restore)

    p = sub.add_parser("embeddings-rebuild", help="пересчитать векторы достопримечательностей")
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--only-stale", action="store_true", default=True, help="только отсутствующие и устаревшие (по умолчанию)"
    )
    group.add_argument("--all", action="store_true", help="пересчитать все")
    p.set_defaults(func=cmd_embeddings_rebuild)
    return parser


def main(argv: list[str] | None = None) -> int:
    _console_utf8()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("Прервано.")
        return 130
    except Exception as exc:  # понятное сообщение вместо трассировки
        print(f"Ошибка: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
