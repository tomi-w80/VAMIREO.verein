"""Keytab-Auswertung und NTLM-Erkennung der Windows-Anmeldung (ohne Test-AD)."""

import struct

from app.authn.kerberos import is_ntlm, read_keytab
from app.services.kerberos import KerberosSettings, keytab_problems


def _entry(components: list[str], realm: str, enctype: int, kvno: int = 3) -> bytes:
    def counted(s: str) -> bytes:
        b = s.encode()
        return struct.pack(">H", len(b)) + b

    body = struct.pack(">H", len(components)) + counted(realm) + b"".join(counted(c) for c in components)
    body += struct.pack(">I", 1) + struct.pack(">I", 1_765_000_000) + bytes([kvno])
    body += struct.pack(">HH", enctype, 4) + b"\x00\x01\x02\x03" + struct.pack(">I", kvno)
    return struct.pack(">i", len(body)) + body


def test_reads_principals_without_keys(tmp_path):  # noqa: ANN001
    kt = tmp_path / "http.keytab"
    kt.write_bytes(
        b"\x05\x02"
        + _entry(["HTTP", "verein.firma.local"], "FIRMA.LOCAL", 18)
        + struct.pack(">i", -12)
        + b"\x00" * 12
        + _entry(["HTTP", "verein.firma.local"], "FIRMA.LOCAL", 17)
    )
    info = read_keytab(kt)
    assert info.present and info.error is None
    assert info.principals == ["HTTP/verein.firma.local@FIRMA.LOCAL"]
    assert [e.enctype_name for e in info.entries] == ["aes256-cts-hmac-sha1-96", "aes128-cts-hmac-sha1-96"]
    assert keytab_problems(info, "FIRMA.LOCAL") == []
    assert keytab_problems(info, "ANDERE.LOCAL")


def test_missing_empty_weak_and_broken_keytabs(tmp_path):  # noqa: ANN001
    assert read_keytab(tmp_path / "fehlt").present is False
    empty = tmp_path / "leer"
    empty.write_bytes(b"")
    assert keytab_problems(read_keytab(empty), "FIRMA.LOCAL")
    weak = tmp_path / "rc4"
    weak.write_bytes(b"\x05\x02" + _entry(["HTTP", "x.firma.local"], "FIRMA.LOCAL", 23))
    assert any("RC4" in p for p in keytab_problems(read_keytab(weak), "FIRMA.LOCAL"))
    broken = tmp_path / "kaputt"
    broken.write_bytes(b"\x05\x02\x00\x00\x00\x40\x00")
    assert read_keytab(broken).error
    user_only = tmp_path / "user"
    user_only.write_bytes(b"\x05\x02" + _entry(["max"], "FIRMA.LOCAL", 18))
    assert any("HTTP/" in p for p in keytab_problems(read_keytab(user_only), "FIRMA.LOCAL"))


def test_ntlm_detection():
    assert is_ntlm(b"NTLMSSP\x00\x01\x00\x00\x00")
    assert is_ntlm(b"\x60\x48\x06\x06\x2b\x06\x01\x05\x05\x02\xa0\x3e" + b"NTLMSSP\x00\x01")
    assert not is_ntlm(b"\x60\x82\x06\x88\x06\x06\x2b\x06\x01\x05\x05\x02")


def test_realm_is_normalised():
    assert KerberosSettings(realm=" firma.local ").realm == "FIRMA.LOCAL"
