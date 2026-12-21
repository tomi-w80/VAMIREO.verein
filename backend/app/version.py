"""Versionsinformation. Die maßgebliche Version steht in der Datei VERSION im Repository-Wurzelverzeichnis."""

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def _read_version() -> str:
    for candidate in (Path(__file__).resolve().parents[2] / "VERSION", Path("/app/VERSION")):
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8").strip()
    try:
        return version("vamireo-verein")
    except PackageNotFoundError:
        return "0.0.0"


__version__ = _read_version()
PRODUCT_NAME = "VAMIREO.verein"
