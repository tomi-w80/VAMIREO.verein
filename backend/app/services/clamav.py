"""Client für clamd (INSTREAM-Protokoll). Dateien werden gestreamt, nicht über Pfade geteilt."""

import socket
import struct
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings

_CHUNK = 64 * 1024


class ScannerUnavailable(Exception):
    pass


@dataclass(frozen=True)
class ScanResult:
    clean: bool
    signature: str | None = None


def scan_file(path: Path) -> ScanResult:
    with path.open("rb") as fh:
        return _scan(iter(lambda: fh.read(_CHUNK), b""))


def scan_bytes(data: bytes) -> ScanResult:
    """Prüft Daten im Speicher, z. B. ein hochgeladenes Briefpapier (wird nie als Datei abgelegt)."""
    return _scan(data[i : i + _CHUNK] for i in range(0, len(data), _CHUNK))


def _scan(chunks: Iterator[bytes]) -> ScanResult:
    s = get_settings()
    try:
        with socket.create_connection((s.clamav_host, s.clamav_port), timeout=s.clamav_timeout) as sock:
            sock.sendall(b"zINSTREAM\0")
            for chunk in chunks:
                sock.sendall(struct.pack("!L", len(chunk)) + chunk)
            sock.sendall(struct.pack("!L", 0))
            reply = b""
            while not reply.endswith(b"\0"):
                part = sock.recv(4096)
                if not part:
                    break
                reply += part
    except OSError as exc:
        raise ScannerUnavailable(type(exc).__name__) from None
    text = reply.rstrip(b"\0").decode(errors="replace").strip()
    if text.endswith(" OK"):
        return ScanResult(True)
    if text.endswith(" FOUND"):
        signature = text.removeprefix("stream:").removesuffix("FOUND").strip()
        return ScanResult(False, signature[:200])
    raise ScannerUnavailable("Unerwartete Antwort des Virenscanners")


def ping() -> bool:
    s = get_settings()
    try:
        with socket.create_connection((s.clamav_host, s.clamav_port), timeout=5) as sock:
            sock.sendall(b"zPING\0")
            return sock.recv(16).startswith(b"PONG")
    except OSError:
        return False
