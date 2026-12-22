"""Lädt Prüfwerkzeug und Prüfkonfiguration der KoSIT beim Bau des Images und prüft die SHA-256-Prüfsummen
(0.3.8, ADR 0003). Zur Laufzeit hat der Dienst keinen Internetzugang."""

import hashlib
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

ca = Path("/run/secrets/extra_ca")
if ca.is_file() and ca.stat().st_size:
    os.environ["SSL_CERT_FILE"] = str(ca)


def fetch(url: str, sha256: str, target: Path) -> None:
    with urllib.request.urlopen(url, timeout=120) as response:  # noqa: S310 – feste HTTPS-Adresse
        data = response.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != sha256:
        sys.exit(f"Prüfsumme stimmt nicht: {url}\n  erwartet {sha256}\n  erhalten {digest}")
    target.mkdir(parents=True, exist_ok=True)
    archive = target / "download.zip"
    archive.write_bytes(data)
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            resolved = (target / name).resolve()
            if not str(resolved).startswith(str(target.resolve())):
                sys.exit(f"Unzulässiger Pfad im Archiv: {name}")
        z.extractall(target)
    archive.unlink()


fetch(os.environ["VALIDATOR_URL"], os.environ["VALIDATOR_SHA256"], Path("/opt/kosit/validator"))
fetch(os.environ["CONFIG_URL"], os.environ["CONFIG_SHA256"], Path("/opt/kosit/config"))
