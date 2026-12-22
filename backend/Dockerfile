# syntax=docker/dockerfile:1
# Backend, Worker und Scheduler (gleiches Image). Build-Kontext: Repository-Wurzel.
# Optional hinter TLS-prüfendem Proxy: --secret id=extra_ca,src=/pfad/zur/ca.pem
FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
# Kerberos-Bibliothek zum Übersetzen von python-gssapi (Windows-Anmeldung)
RUN apt-get update --error-on=any \
 && apt-get install -y --no-install-recommends gcc libkrb5-dev \
 && rm -rf /var/lib/apt/lists/*
COPY backend/pyproject.toml ./
COPY backend/app ./app
COPY VERSION /VERSION
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    pip wheel --wheel-dir /wheels .

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
# Sicherheitsupdates der Systempakete des Basis-Images (Trivy-Prüfung in der CI)
RUN apt-get update --error-on=any \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get install -y --no-install-recommends libgssapi-krb5-2 \
    libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
# Wiederholungssperre der Kerberos-Bibliothek und Schriftenzwischenspeicher (Rechnungs-PDF, ADR 0003) im
# beschreibbaren /tmp (Dateisystem sonst schreibgeschützt)
ENV KRB5RCACHEDIR=/tmp XDG_CACHE_HOME=/tmp
RUN groupadd --system --gid 10001 verein \
 && useradd --system --uid 10001 --gid verein --home-dir /app --shell /usr/sbin/nologin verein
COPY --from=build /wheels /wheels
RUN pip install --no-index --find-links=/wheels vamireo-verein && rm -rf /wheels
WORKDIR /app
COPY VERSION /app/VERSION
# Quelle der Update-Mitteilungen per E-Mail (app/services/release_notes.py)
COPY CHANGELOG.md /app/CHANGELOG.md
COPY assets/branding /app/assets/branding
COPY backend/alembic.ini /app/alembic.ini
COPY backend/migrations /app/migrations
# Lesbar für den Laufzeitbenutzer, unabhängig von den Dateirechten im Checkout
RUN chmod -R u=rwX,go=rX /app
# Ablage der Bewerbungsunterlagen (benanntes Volume übernimmt Eigentümer und Rechte beim ersten Einhängen)
RUN mkdir -p /data/documents && chown verein:verein /data/documents \
    && chmod 0700 /data/documents
USER verein
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health/live', timeout=4).status == 200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
