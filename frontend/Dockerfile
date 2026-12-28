# syntax=docker/dockerfile:1
# Frontend-Build und Auslieferung über den projekteigenen Nginx (Dienst "proxy").
# Optional hinter TLS-prüfendem Proxy: --secret id=extra_ca,src=/pfad/zur/ca.pem
FROM node:22-alpine AS build
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/extra_ca; fi; \
    npm ci --no-audit --no-fund
# Software-Info und Handbuch werden beim Build aus diesen Dateien erzeugt (sys → Info)
COPY CHANGELOG.md VERSION /src/
COPY docs/BENUTZERHANDBUCH.md docs/ADMINISTRATION.md docs/ENTWICKLUNGSPLAN.md /src/docs/
COPY frontend/ ./
RUN npm run build

FROM nginx:1.30-alpine
# Sicherheitsupdates der Systempakete des Basis-Images (Trivy-Prüfung in der CI)
RUN apk upgrade --no-cache
RUN rm -f /etc/nginx/conf.d/default.conf
COPY deploy/nginx/verein.conf.template /etc/nginx/templates/verein.conf.template
RUN mkdir -p /etc/nginx/snippets
COPY deploy/nginx/proxy_params.inc /etc/nginx/snippets/proxy_params.inc
COPY deploy/nginx/security_headers.inc /etc/nginx/snippets/security_headers.inc
COPY --from=build /src/frontend/dist /usr/share/nginx/html/app
ENV VEREIN_TRUSTED_PROXIES=127.0.0.1/32 \
    VEREIN_BACKEND=backend:8000 \
    NGINX_ENVSUBST_FILTER=^VEREIN_
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD wget -qO- http://127.0.0.1:8080/healthz >/dev/null || exit 1
