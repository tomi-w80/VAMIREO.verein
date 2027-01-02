"""FastAPI-Anwendung VAMIREO.verein."""

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.openapi.utils import get_openapi
from starlette.concurrency import run_in_threadpool

from app.api import health
from app.api.internal import (
    accounting,
    applications,
    auth,
    banking,
    billing,
    budgets,
    circulars,
    contribution_changes,
    contributions,
    dashboard,
    direct_debits,
    donations,
    dunning,
    finance,
    funding,
    member_details,
    member_imports,
    member_relations,
    members,
    migration,
    notifications,
    payment_matching,
    privacy,
    receipts,
    reports,
    revenues,
    statement_imports,
    statistics,
)
from app.api.internal.admin import (
    association,
    audit,
    fints,
    kerberos,
    ldap,
    letterhead,
    organization,
    roles,
    settings,
    smtp,
    system,
    templates,
    users,
)
from app.api.internal.admin import portal as portal_admin
from app.api.public import branding, portal
from app.authn.deps import require_system
from app.authz.principal import Principal
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.services import training
from app.version import PRODUCT_NAME, __version__

INTERNAL_PREFIX = "/api/internal/v1"
PUBLIC_PREFIX = "/api/public/v1"


def create_app() -> FastAPI:
    s = get_settings()
    configure_logging(s.log_level)
    app = FastAPI(title=f"{PRODUCT_NAME} API", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    install_error_handlers(app)

    public = APIRouter(prefix=PUBLIC_PREFIX)
    public.include_router(branding.router)
    public.include_router(portal.router)
    app.include_router(public)

    internal = APIRouter(prefix=INTERNAL_PREFIX)
    for module in (
        auth,
        notifications,
        dashboard,
        members,
        member_details,
        member_relations,
        member_imports,
        applications,
        contribution_changes,
        contributions,
        billing,
        revenues,
        finance,
        statement_imports,
        direct_debits,
        dunning,
        donations,
        circulars,
        payment_matching,
        banking,
        accounting,
        receipts,
        reports,
        budgets,
        statistics,
        funding,
        migration,
        privacy,
        users,
        roles,
        organization,
        letterhead,
        association,
        portal_admin,
        ldap,
        kerberos,
        settings,
        smtp,
        fints,
        templates,
        audit,
        system,
    ):
        internal.include_router(module.router)
    internal.include_router(budgets.tax_router)

    if s.api_docs_enabled:

        @internal.get("/openapi.json", include_in_schema=False)
        def openapi(_: Principal = Depends(require_system("system.api_docs.read"))) -> dict:
            return get_openapi(title=app.title, version=app.version, routes=app.routes)

    app.include_router(internal)
    app.include_router(health.router)

    if s.training_mode:

        @app.middleware("http")
        async def training_stamp(request: Request, call_next) -> Response:  # noqa: ANN001
            """Übungsinstallation (0.9.4, AB-2): jedes ausgelieferte PDF trägt den Stempel „ÜBUNG“."""
            response = await call_next(request)
            if not response.headers.get("content-type", "").startswith("application/pdf"):
                return response
            body = b"".join([chunk async for chunk in response.body_iterator])
            stamped = await run_in_threadpool(training.stamp_pdf, body)
            headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
            return Response(stamped, status_code=response.status_code, headers=headers)

    @app.middleware("http")
    async def security_headers(request: Request, call_next) -> Response:  # noqa: ANN001
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if request.url.path.startswith("/api/internal"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    return app


app = create_app()
