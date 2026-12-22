# syntax=docker/dockerfile:1
# Prüfwerkzeug der KoSIT für E-Rechnungen (XRechnung, ZUGFeRD EN 16931) als Daemon im internen Netz (0.3.8, ADR 0003).
# Build-Kontext: deploy/einvoice-validator. Optional hinter TLS-prüfendem Proxy: --secret id=extra_ca,src=/pfad/ca.pem
# Versionen und Prüfsummen: docs/adr/0003-rechnungs-pdf-und-e-rechnung.md. Aktualisieren = neue Werte hier eintragen.
ARG JAVA_IMAGE=eclipse-temurin:21-jre-noble

FROM python:3.12-slim AS fetch
ARG VALIDATOR_URL=https://github.com/itplr-kosit/validator/releases/download/v1.6.3/validator-1.6.3.zip
ARG VALIDATOR_SHA256=95d5a399ff5186dae5ddb7edd9a14a9c8352610159a90bfa27d4739a8bc37822
ARG CONFIG_URL=https://github.com/itplr-kosit/validator-configuration-xrechnung/releases/download/v2026-08-31/xrechnung-3.0.2-validator-configuration-2026-08-31.zip
ARG CONFIG_SHA256=2530cd107c414511c5d0462ec10f886910395abfca820db82e83d70bf01221a8
COPY fetch.py /fetch.py
RUN --mount=type=secret,id=extra_ca,required=false \
    VALIDATOR_URL="$VALIDATOR_URL" VALIDATOR_SHA256="$VALIDATOR_SHA256" \
    CONFIG_URL="$CONFIG_URL" CONFIG_SHA256="$CONFIG_SHA256" python /fetch.py \
 && ls /opt/kosit/validator/validator-*.jar /opt/kosit/config/scenarios.xml

FROM ${JAVA_IMAGE}
# Sicherheitsupdates der Systempakete des Basis-Images (Trivy-Prüfung in der CI)
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10002 kosit \
 && useradd --system --uid 10002 --gid kosit --home-dir /opt/kosit --shell /usr/sbin/nologin kosit
COPY --from=fetch --chown=root:root /opt/kosit /opt/kosit
USER kosit
WORKDIR /opt/kosit
ENV JAVA_TOOL_OPTIONS="-XX:MaxRAMPercentage=75 -Djava.io.tmpdir=/tmp"
EXPOSE 8080
# Nur im internen Netz des Stacks erreichbar; die Weboberfläche des Prüfwerkzeugs ist abgeschaltet.
CMD ["sh", "-c", "exec java -cp '/opt/kosit/validator/*:/opt/kosit/validator/libs/*' de.kosit.validationtool.cmd.CommandLineApplication -s /opt/kosit/config/scenarios.xml -r /opt/kosit/config -D -H 0.0.0.0 -P 8080 --disable-gui"]
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
  CMD ["bash", "-c", "exec 3<>/dev/tcp/127.0.0.1/8080 && printf 'GET /server/health HTTP/1.0\\r\\n\\r\\n' >&3 && head -n1 <&3 | grep -q ' 200'"]
