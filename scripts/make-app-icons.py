#!/usr/bin/env python3
"""Erzeugt die App-Symbole (PWA) aus dem Original-Logo in assets/branding/.

Verwendet wird die Bildmarke „V“ aus dem Original-Logo: ausgeschnitten und auf eine weiße Fläche gesetzt,
ohne Farben oder Formen zu verändern (CLAUDE.md Regel 8, OE-53). Die Ergebnisse liegen versioniert in
frontend/public/icons/ und werden nur neu erzeugt, wenn sich das Original-Logo ändert.

Aufruf: python3 scripts/make-app-icons.py   (benötigt Pillow)
"""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets/branding/vamireo-verein-logo-original.webp"
TARGET = ROOT / "frontend/public/icons"
WHITE_THRESHOLD = 720  # Summe R+G+B; darüber gilt ein Pixel als Hintergrund


def mark_box(im: Image.Image) -> tuple[int, int, int, int]:
    """Begrenzungsrahmen der Bildmarke: erster zusammenhängender Block nicht-weißer Spalten von links."""
    px = im.load()
    w, h = im.size
    ink = [x for x in range(w) if any(sum(px[x, y]) < WHITE_THRESHOLD for y in range(h))]
    x0 = x1 = ink[0]
    for x in ink[1:]:
        if x != x1 + 1:
            break
        x1 = x
    rows = [y for y in range(h) if any(sum(px[x, y]) < WHITE_THRESHOLD for x in range(x0, x1 + 1))]
    return x0, rows[0], x1 + 1, rows[-1] + 1


def icon(mark: Image.Image, size: int, fill: float) -> Image.Image:
    """Bildmarke zentriert auf weißem Quadrat; fill = Anteil der Kantenlänge, den die Marke einnimmt."""
    canvas = Image.new("RGB", (size, size), "white")
    scale = fill * size / max(mark.size)
    resized = mark.resize((round(mark.width * scale), round(mark.height * scale)), Image.Resampling.LANCZOS)
    canvas.paste(resized, ((size - resized.width) // 2, (size - resized.height) // 2))
    return canvas


def main() -> None:
    im = Image.open(SOURCE).convert("RGB")
    box = mark_box(im)
    pad = 6  # Kantenglättung der Marke nicht abschneiden
    mark = im.crop((box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad))
    TARGET.mkdir(parents=True, exist_ok=True)
    outputs = {
        "icon-192.png": (192, 0.78),
        "icon-512.png": (512, 0.78),
        # „maskable“: Android schneidet bis zu 20 % am Rand ab – Marke im sicheren Kreis halten
        "icon-maskable-512.png": (512, 0.56),
        "apple-touch-icon.png": (180, 0.72),
        "favicon-32.png": (32, 0.92),
    }
    for name, (size, fill) in outputs.items():
        icon(mark, size, fill).save(TARGET / name, optimize=True)
        print("erzeugt:", TARGET.relative_to(ROOT) / name)


if __name__ == "__main__":
    main()
