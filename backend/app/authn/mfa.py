"""TOTP-basierte Mehr-Faktor-Authentifizierung (RFC 6238) mit Wiederherstellungscodes."""

import secrets
import time

import pyotp
import segno

from app.authn.passwords import hash_password, verify_password
from app.core.crypto import decrypt_secret, encrypt_secret
from app.models import User
from app.version import PRODUCT_NAME

_CTX = "user.mfa_secret"


def new_secret() -> str:
    return pyotp.random_base32()


def provisioning(user: User, secret: str) -> tuple[str, str]:
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.username, issuer_name=PRODUCT_NAME)
    svg = segno.make(uri, error="m").svg_inline(scale=5, dark="#0b2d5b", light="#ffffff")
    return uri, svg


def encrypt(secret: str) -> bytes:
    return encrypt_secret(secret, _CTX)


def decrypt(blob: bytes) -> str:
    return decrypt_secret(blob, _CTX)


def verify_code(secret: str, code: str, user: User | None = None) -> bool:
    """Prüft einen TOTP-Code (±1 Zeitschritt). Mit ``user`` wird jeder Code nur einmal akzeptiert."""
    code = code.replace(" ", "")
    if not (code.isdigit() and len(code) == 6):
        return False
    totp = pyotp.TOTP(secret)
    now = int(time.time())
    for offset in (0, -1, 1):
        step = now // totp.interval + offset
        if secrets.compare_digest(totp.at(step * totp.interval), code):
            if user is not None:
                if user.mfa_last_step is not None and step <= user.mfa_last_step:
                    return False
                user.mfa_last_step = step
            return True
    return False


def new_recovery_codes(count: int = 8) -> tuple[list[str], list[str]]:
    codes = [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}" for _ in range(count)]
    return codes, [hash_password(c) for c in codes]


def consume_recovery_code(user: User, code: str) -> bool:
    remaining = list(user.mfa_recovery_hashes or [])
    for i, h in enumerate(remaining):
        if verify_password(h, code.strip().lower()):
            del remaining[i]
            user.mfa_recovery_hashes = remaining
            return True
    return False
