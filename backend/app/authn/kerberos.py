"""Windows-Anmeldung (Kerberos über SPNEGO/„Negotiate“) – ohne zusätzlichen Anmeldedienst.

Ablauf: Der Browser auf dem Terminalserver bzw. Domänen-PC holt sich beim Domänencontroller ein Ticket
für ``HTTP/<hostname der Anwendung>`` und sendet es im Header ``Authorization: Negotiate …``. Die
Anwendung prüft das Ticket mit der Schlüsseltabelle (Keytab) des Dienstkontos – ganz ohne Passwort.

Sicherheitsregeln:
- Nur Kerberos wird angenommen. NTLM ist abgeschaltet (kein gegenseitiger Nachweis, anfällig für Relay).
- Nur Benutzer aus dem konfigurierten Realm; Dienst-Prinzipale (mit „/“) werden abgewiesen.
- Jedes Ticket gilt nur einmal (eigene Wiederholungssperre, siehe services/kerberos).
- Gesperrt/abgelaufen/nicht in der Zugangsgruppe wird wie bei der Passwortanmeldung per LDAP geprüft.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

_NTLMSSP = b"NTLMSSP\x00"
_KRB5_OID = "1.2.840.113554.1.2.2"

# Verschlüsselungsarten (RFC 3961/8009); RC4 und DES gelten als unsicher.
ENCTYPES = {
    1: "des-cbc-crc",
    3: "des-cbc-md5",
    17: "aes128-cts-hmac-sha1-96",
    18: "aes256-cts-hmac-sha1-96",
    19: "aes128-cts-hmac-sha256-128",
    20: "aes256-cts-hmac-sha384-192",
    23: "arcfour-hmac (RC4)",
}
STRONG_ENCTYPES = {17, 18, 19, 20}


class KerberosRejected(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class AcceptResult:
    principal: str  # z. B. max.mustermann@FIRMA.LOCAL
    username: str  # Teil vor dem @
    realm: str
    output_token: bytes | None


@dataclass
class KeytabEntry:
    principal: str
    kvno: int
    enctype: int
    timestamp: datetime | None

    @property
    def enctype_name(self) -> str:
        return ENCTYPES.get(self.enctype, f"Typ {self.enctype}")


@dataclass
class KeytabInfo:
    present: bool
    readable: bool = True
    entries: list[KeytabEntry] = field(default_factory=list)
    error: str | None = None

    @property
    def principals(self) -> list[str]:
        return sorted({e.principal for e in self.entries})


def is_ntlm(token: bytes) -> bool:
    """NTLM-Token erkennen – direkt oder in SPNEGO eingebettet (NegTokenInit mit NTLM als erstem Verfahren)."""
    return token.startswith(_NTLMSSP) or _NTLMSSP in token[:200]


def read_keytab(path: Path) -> KeytabInfo:
    """Liest die Prinzipale aus einer MIT-Keytab (Format 0x0502). Schlüssel werden nie ausgegeben."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return KeytabInfo(present=False)
    except OSError:
        return KeytabInfo(present=True, readable=False, error="Die Keytab-Datei ist nicht lesbar.")
    if not data:
        return KeytabInfo(present=False)
    if data[:2] != b"\x05\x02":
        return KeytabInfo(present=True, error="Unbekanntes Keytab-Format (erwartet wird Version 0x0502).")
    entries: list[KeytabEntry] = []
    pos = 2
    try:
        while pos + 4 <= len(data):
            (size,) = struct.unpack_from(">i", data, pos)
            pos += 4
            if size < 0:  # gelöschter Eintrag
                pos += -size
                continue
            end = pos + size
            rec = data[pos:end]
            p = 0
            (n_comp,) = struct.unpack_from(">H", rec, p)
            p += 2
            (rlen,) = struct.unpack_from(">H", rec, p)
            p += 2
            realm = rec[p : p + rlen].decode()
            p += rlen
            comps = []
            for _ in range(n_comp):
                (clen,) = struct.unpack_from(">H", rec, p)
                p += 2
                comps.append(rec[p : p + clen].decode())
                p += clen
            p += 4  # name_type
            (ts,) = struct.unpack_from(">I", rec, p)
            p += 4
            kvno = rec[p]
            p += 1
            (enctype,) = struct.unpack_from(">H", rec, p)
            p += 2
            (klen,) = struct.unpack_from(">H", rec, p)
            p += 2 + klen
            if p + 4 <= len(rec):
                (kvno32,) = struct.unpack_from(">I", rec, p)
                if kvno32:
                    kvno = kvno32
            entries.append(
                KeytabEntry(
                    principal="/".join(comps) + "@" + realm,
                    kvno=kvno,
                    enctype=enctype,
                    timestamp=datetime.fromtimestamp(ts, UTC) if ts else None,
                )
            )
            pos = end
    except (struct.error, UnicodeDecodeError, IndexError):
        return KeytabInfo(present=True, entries=entries, error="Die Keytab-Datei ist beschädigt.")
    return KeytabInfo(present=True, entries=entries)


def accept(token: bytes, keytab: Path, service_principal: str, realm: str) -> AcceptResult:
    """Prüft ein SPNEGO-/Kerberos-Token. Wirft KerberosRejected mit einem Fehlercode."""
    if not token:
        raise KerberosRejected("empty_token")
    if is_ntlm(token):
        raise KerberosRejected("ntlm_not_allowed")
    import gssapi  # spät importieren: nur nötig, wenn die Windows-Anmeldung eingeschaltet ist
    from gssapi.exceptions import GSSError

    try:
        name = gssapi.Name(service_principal, gssapi.NameType.kerberos_principal) if service_principal else None
        creds = gssapi.Credentials(name=name, usage="accept", store={"keytab": str(keytab)})
        ctx = gssapi.SecurityContext(creds=creds, usage="accept")
        out = ctx.step(token)
        # gssapi meldet manche Fehler erst beim Zugriff auf die Eigenschaften – daher im selben try-Block.
        complete = ctx.complete
        mech = ctx.mech.dotted_form if ctx.mech is not None else ""
        principal = str(ctx.initiator_name) if complete else ""
    except GSSError as exc:
        raise KerberosRejected("replayed_ticket" if "replay" in str(exc).lower() else "invalid_ticket") from exc
    if not complete:
        # Mehrstufige Verfahren (z. B. NTLM-Aushandlung) werden nicht unterstützt.
        raise KerberosRejected("negotiation_incomplete")
    if mech != _KRB5_OID:
        raise KerberosRejected("ntlm_not_allowed")
    user, sep, user_realm = principal.rpartition("@")
    if not sep or not user or "/" in user:
        raise KerberosRejected("not_a_user_principal")
    if realm and user_realm.upper() != realm.upper():
        raise KerberosRejected("foreign_realm")
    return AcceptResult(principal=principal, username=user, realm=user_realm, output_token=out or None)
