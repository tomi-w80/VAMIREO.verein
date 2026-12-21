"""Formatierter Text (WYSIWYG) als bereinigtes HTML.

Der Editor im Browser erzeugt HTML. Gespeichert und ausgeliefert wird ausschließlich, was diese
Positivliste übrig lässt: Absätze, Zeilenumbrüche, fett/kursiv/unterstrichen, Zwischenüberschriften,
Listen, Zitate und Links (nur https, http und mailto). Skripte, Ereignisattribute, Stile, Bilder,
Tabellen und eingebettete Inhalte werden entfernt (Schutz vor XSS, ohne externe Ressourcen).
"""

import html
import re

import nh3

ALLOWED_TAGS = frozenset({"p", "br", "strong", "em", "u", "s", "h3", "h4", "ul", "ol", "li", "blockquote", "a"})
_ATTRIBUTES = {"a": {"href"}}
_URL_SCHEMES = frozenset({"https", "http", "mailto"})
_TAG = re.compile(r"<[^>]*>")
_EMPTY_P = re.compile(r"<p>(\s|<br\s*/?>)*</p>")


def sanitize(value: str) -> str:
    """Bereinigt HTML aus dem Editor. Leere Absätze am Anfang und Ende entfallen."""
    cleaned = nh3.clean(
        value,
        tags=set(ALLOWED_TAGS),
        attributes={k: set(v) for k, v in _ATTRIBUTES.items()},
        url_schemes=set(_URL_SCHEMES),
        link_rel="noopener noreferrer nofollow",
        strip_comments=True,
    ).strip()
    # Leere Absätze am Anfang/Ende entfernen, damit „leer“ auch leer bleibt
    while True:
        m = _EMPTY_P.match(cleaned)
        if not m:
            break
        cleaned = cleaned[m.end() :].lstrip()
    while True:
        m = re.search(_EMPTY_P.pattern + r"\s*$", cleaned)
        if not m:
            break
        cleaned = cleaned[: m.start()].rstrip()
    return cleaned


def text_content(value: str) -> str:
    """Reiner Text eines HTML-Fragments (für Längenprüfung und Vorschau)."""
    return html.unescape(_TAG.sub(" ", value)).replace("\xa0", " ").strip()


def plain_to_html(value: str) -> str:
    """Wandelt reinen Text (Absätze per Leerzeile, Zeilenumbrüche) in sicheres HTML um."""
    text = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return ""
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    return "".join("<p>" + html.escape(p.strip(), quote=False).replace("\n", "<br>") + "</p>" for p in paragraphs)


def sanitize_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = sanitize(value)
    return cleaned if text_content(cleaned) else None
