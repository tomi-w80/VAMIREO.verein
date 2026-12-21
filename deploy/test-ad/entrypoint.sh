#!/bin/bash
# Provisioniert eine fiktive Test-Domäne und startet Samba im Vordergrund.
set -euo pipefail

REALM="${TEST_AD_REALM:-TESTAD.VAMIREO.TEST}"
DOMAIN="${TEST_AD_DOMAIN:-TESTAD}"
ADMINPASS="${TEST_AD_ADMIN_PASSWORD:-Admin-Test-2026!}"
USERPASS="${TEST_AD_USER_PASSWORD:-Test-Passwort-2026!}"
# Samba verlangt einen Schlüssel im Besitz von root mit Modus 0600 (CVE-2013-4476). Die eingebundenen
# Dateien gehören je nach Umgebung einem anderen Benutzer (z. B. CI-Runner) – daher intern kopieren.
CERTS=/var/lib/samba/test-tls
install -d -m 700 "$CERTS"
install -m 600 /certs/server.key "$CERTS/server.key"
install -m 644 /certs/server.crt /certs/ca.crt "$CERTS/"

if [ ! -f /var/lib/samba/private/sam.ldb ]; then
  samba-tool domain provision \
    --server-role=dc --use-rfc2307 --dns-backend=NONE \
    --realm="$REALM" --domain="$DOMAIN" --adminpass="$ADMINPASS" \
    --option="tls enabled = yes" \
    --option="tls keyfile = $CERTS/server.key" \
    --option="tls certfile = $CERTS/server.crt" \
    --option="tls cafile = $CERTS/ca.crt" \
    --option="ldap server require strong auth = yes" \
    --option="server services = -dns" \
    --option="dns update command = /bin/true"

  # Passwortrichtlinie nur für die Testdomäne lockern (Konten werden in Tests häufig neu gesetzt).
  samba-tool domain passwordsettings set --history-length=0 --min-pwd-age=0 \
    --account-lockout-threshold=0 >/dev/null

  # Fiktive Organisationseinheit und Gruppen
  samba-tool ou add "OU=Mitarbeitende"
  samba-tool group add VAMIREO-verein
  samba-tool group add Verein-Untergruppe
  samba-tool group add Andere-Anwendung
  samba-tool group addmembers VAMIREO-verein Verein-Untergruppe

  create_user() {  # benutzername vorname nachname
    samba-tool user create "$1" "$USERPASS" --given-name="$2" --surname="$3" \
      --mail-address="$1@testad.vamireo.test" --userou="OU=Mitarbeitende"
  }
  create_user erika.musterfrau Erika Musterfrau
  create_user max.mustermann Max Mustermann
  create_user lena.beispiel Lena Beispiel
  create_user ohne.gruppe Otto Ohnegruppe
  create_user gesperrt.konto Gerd Gesperrt
  create_user verschachtelt.konto Vera Verschachtelt

  samba-tool group addmembers VAMIREO-verein erika.musterfrau,max.mustermann,lena.beispiel,gesperrt.konto
  samba-tool group addmembers Verein-Untergruppe verschachtelt.konto
  samba-tool group addmembers Andere-Anwendung ohne.gruppe
  samba-tool user disable gesperrt.konto

  # Dienstkonto für Suche und Revalidierung (Bind-DN)
  samba-tool user create svc-verein "$USERPASS" --userou="OU=Mitarbeitende" \
    --given-name=Dienst --surname=Verein
  touch /var/lib/samba/.provisioned
fi

# Windows-Anmeldung (Kerberos, 0.5.5): Dienstkonto mit SPN und Keytab für die Anwendung.
# Idempotent, damit auch bereits provisionierte Testcontainer das Konto erhalten.
SPN_HOST="${TEST_AD_HTTP_HOST:-verein.testad.vamireo.test}"
if ! samba-tool user show svc-verein-http >/dev/null 2>&1; then
  samba-tool user create svc-verein-http --random-password --userou="OU=Mitarbeitende" \
    --use-username-as-cn --given-name=Dienst --surname=Webanmeldung >/dev/null
  samba-tool spn add "HTTP/$SPN_HOST" svc-verein-http
  # Nur AES (wie in der Installationsanleitung für das echte AD gefordert), danach neue Schlüssel erzeugen
  ldbmodify -H /var/lib/samba/private/sam.ldb >/dev/null <<LDIF
dn: CN=svc-verein-http,OU=Mitarbeitende,DC=${REALM//./,DC=}
changetype: modify
replace: msDS-SupportedEncryptionTypes
msDS-SupportedEncryptionTypes: 24
LDIF
  samba-tool user setpassword svc-verein-http --random-password >/dev/null
fi
rm -f /var/lib/samba/http.keytab
samba-tool domain exportkeytab /var/lib/samba/http.keytab --principal="HTTP/$SPN_HOST" >/dev/null
chmod 644 /var/lib/samba/http.keytab

exec samba --foreground --no-process-group --debug-stdout -d 1
