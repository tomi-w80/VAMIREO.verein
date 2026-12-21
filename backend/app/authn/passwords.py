"""Passwortspeicherung lokaler Konten (Argon2id) und Passwortrichtlinie."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()  # Argon2id mit den Standardparametern von argon2-cffi (RFC 9106, Profil 2)
# Konstanter Hash für nicht existierende Konten, damit die Antwortzeit keine Rückschlüsse erlaubt.
_DUMMY_HASH = _hasher.hash("vamireo-verein-dummy-password")

MIN_LENGTH = 12
_COMMON = {
    "passwort1234",
    "password1234",
    "123456789012",
    "qwertzuiop12",
    "willkommen123",
    "sommer2026!!",
    "lebenshilfe123",
    "vamireo12345",
    "administrator",
    "hallo1234567",
}


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def policy_violations(password: str, username: str) -> list[str]:
    problems: list[str] = []
    if len(password) < MIN_LENGTH:
        problems.append(f"Das Passwort muss mindestens {MIN_LENGTH} Zeichen lang sein.")
    if len(password) > 256:
        problems.append("Das Passwort darf höchstens 256 Zeichen lang sein.")
    if password.lower() in _COMMON:
        problems.append("Dieses Passwort ist zu verbreitet.")
    if username and username.lower() in password.lower():
        problems.append("Das Passwort darf den Benutzernamen nicht enthalten.")
    if len(set(password)) < 5:
        problems.append("Das Passwort enthält zu wenige unterschiedliche Zeichen.")
    return problems
