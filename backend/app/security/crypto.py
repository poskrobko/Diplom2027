"""Шифрование полей и файлов AES-256-GCM (06-security.md §3).

Формат значения: version (1 байт) || nonce (12 байт) || ciphertext + tag (16 байт).
"""

import base64
import binascii
import os
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings

FORMAT_VERSION = 1
NONCE_SIZE = 12


class CryptoError(Exception):
    pass


def decode_key(value: str, name: str) -> bytes:
    try:
        key = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise CryptoError(f"{name}: ключ должен быть в base64") from exc
    if len(key) != 32:
        raise CryptoError(f"{name}: ключ должен иметь длину 32 байта")
    return key


@lru_cache
def _data_cipher() -> AESGCM:
    return AESGCM(decode_key(get_settings().data_encryption_key, "DATA_ENCRYPTION_KEY"))


def encrypt_bytes(data: bytes, cipher: AESGCM) -> bytes:
    nonce = os.urandom(NONCE_SIZE)
    return bytes([FORMAT_VERSION]) + nonce + cipher.encrypt(nonce, data, None)


def decrypt_bytes(blob: bytes, cipher: AESGCM) -> bytes:
    if len(blob) < 1 + NONCE_SIZE + 16 or blob[0] != FORMAT_VERSION:
        raise CryptoError("Неизвестный формат зашифрованных данных")
    nonce = blob[1 : 1 + NONCE_SIZE]
    try:
        return cipher.decrypt(nonce, blob[1 + NONCE_SIZE :], None)
    except Exception as exc:  # InvalidTag — подмена данных или чужой ключ
        raise CryptoError("Не удалось расшифровать данные") from exc


def encrypt_str(value: str) -> bytes:
    return encrypt_bytes(value.encode("utf-8"), _data_cipher())


def decrypt_str(blob: bytes) -> str:
    return decrypt_bytes(bytes(blob), _data_cipher()).decode("utf-8")


def encrypt_optional(value: str | None) -> bytes | None:
    return encrypt_str(value) if value else None


def decrypt_optional(blob: bytes | None) -> str:
    return decrypt_str(blob) if blob else ""


def backup_cipher() -> AESGCM:
    return AESGCM(decode_key(get_settings().backup_encryption_key, "BACKUP_ENCRYPTION_KEY"))
