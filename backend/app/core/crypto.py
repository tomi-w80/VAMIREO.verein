"""Verschlüsselung von Geheimnissen (AES-256-GCM) und abgeleitete Schlüssel.

Aus dem Master-Key werden per HKDF zweckgebundene Teilschlüssel abgeleitet. Geheimnisse
(LDAP-Bind-Passwort, MFA-Secrets, später SMTP) werden nur verschlüsselt gespeichert.
"""

import base64
import hashlib
import hmac
import os
from functools import lru_cache

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import get_settings

_FORMAT = b"v1"


class CryptoConfigError(RuntimeError):
    pass


@lru_cache
def _master_key() -> bytes:
    secret = get_settings().master_key
    if secret is None:
        raise CryptoConfigError(
            "VEREIN_MASTER_KEY fehlt (Docker-Secret verein_master_key). Siehe scripts/generate-secrets.sh."
        )
    try:
        key = base64.b64decode(secret.get_secret_value().strip(), validate=True)
    except ValueError as exc:
        raise CryptoConfigError("VEREIN_MASTER_KEY ist kein gültiges Base64.") from exc
    if len(key) != 32:
        raise CryptoConfigError("VEREIN_MASTER_KEY muss genau 32 Byte lang sein.")
    return key


@lru_cache
def derive_key(purpose: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=purpose.encode()).derive(_master_key())


def encrypt_secret(plaintext: str, context: str) -> bytes:
    nonce = os.urandom(12)
    ct = AESGCM(derive_key("secret-encryption")).encrypt(nonce, plaintext.encode(), context.encode())
    return _FORMAT + nonce + ct


def decrypt_secret(blob: bytes, context: str) -> str:
    if not blob.startswith(_FORMAT):
        raise CryptoConfigError("Unbekanntes Format eines verschlüsselten Werts.")
    nonce, ct = blob[2:14], blob[14:]
    return AESGCM(derive_key("secret-encryption")).decrypt(nonce, ct, context.encode()).decode()


def encrypt_bytes(data: bytes, context: str, purpose: str = "document-encryption") -> bytes:
    """Binärdaten (z. B. Belegdateien) mit einem zweckgebundenen Schlüssel verschlüsseln; ``context`` als AAD."""
    nonce = os.urandom(12)
    return _FORMAT + nonce + AESGCM(derive_key(purpose)).encrypt(nonce, data, context.encode())


def decrypt_bytes(blob: bytes, context: str, purpose: str = "document-encryption") -> bytes:
    if not blob.startswith(_FORMAT):
        raise CryptoConfigError("Unbekanntes Format eines verschlüsselten Werts.")
    return AESGCM(derive_key(purpose)).decrypt(blob[2:14], blob[14:], context.encode())


def hmac_hex(purpose: str, value: str) -> str:
    return hmac.new(derive_key(purpose), value.encode(), hashlib.sha256).hexdigest()


def sha256_bytes(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()
