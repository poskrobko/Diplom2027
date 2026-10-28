"""Чтение файла импорта: CSV (UTF-8, разделитель «;» или «,») или JSON в формате seed/*.json."""

import csv
import io
import json
import re
from typing import Any

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000
_DECIMAL_COMMA = re.compile(r"^-?\d+,\d+$")


class ImportFileError(Exception):
    """Файл нельзя прочитать целиком (формат, кодировка, размер) — текст на русском."""


def detect_format(file_name: str, content: bytes) -> str:
    name = file_name.lower()
    if name.endswith(".json"):
        return "json"
    if name.endswith(".csv") or name.endswith(".txt"):
        return "csv"
    return "json" if content.lstrip(b"\xef\xbb\xbf \r\n\t")[:1] in (b"[", b"{") else "csv"


def _decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportFileError("Файл должен быть в кодировке UTF-8") from None


def _csv_value(value: str | None) -> Any:
    if value is None:
        return None
    value = value.strip()
    if value == "":
        return None
    if _DECIMAL_COMMA.match(value):  # «3,5» — десятичная запятая
        return value.replace(",", ".")
    return value


def read_rows(file_name: str, content: bytes) -> list[tuple[int, dict[str, Any]]]:
    """Строки файла с номерами: для CSV — номер строки файла (заголовок — строка 1), для JSON — номер записи."""
    if len(content) > MAX_BYTES:
        raise ImportFileError("Файл слишком большой (не более 5 МБ)")
    if not content.strip():
        raise ImportFileError("Файл пуст")
    text = _decode(content)
    rows: list[tuple[int, dict[str, Any]]]
    if detect_format(file_name, content) == "json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ImportFileError(f"Некорректный JSON (строка {exc.lineno})") from None
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list):
            raise ImportFileError("Ожидается массив объектов JSON")
        rows = []
        for i, item in enumerate(data, start=1):
            rows.append((i, item if isinstance(item, dict) else {"__invalid__": True}))
    else:
        header_line = text.splitlines()[0] if text.splitlines() else ""
        delimiter = ";" if header_line.count(";") >= header_line.count(",") else ","
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        try:
            header = [h.strip().lower() for h in next(reader)]
        except StopIteration:
            raise ImportFileError("Файл пуст") from None
        if len(set(header)) != len(header):
            raise ImportFileError("В заголовке CSV повторяются столбцы")
        rows = []
        try:
            for values in reader:
                if not any(v.strip() for v in values):
                    continue
                row_no = reader.line_num
                record: dict[str, Any] = {}
                for key, value in zip(header, values, strict=False):
                    parsed = _csv_value(value)
                    if key and parsed is not None:
                        record[key] = parsed
                if len(values) > len(header):
                    record["__extra__"] = True
                rows.append((row_no, record))
        except csv.Error as exc:
            raise ImportFileError(f"Некорректный CSV (строка {reader.line_num}): {exc}") from None
    if not rows:
        raise ImportFileError("В файле нет записей")
    if len(rows) > MAX_ROWS:
        raise ImportFileError(f"Слишком много записей (не более {MAX_ROWS})")
    return rows
