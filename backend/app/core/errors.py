"""Einheitliches Fehlerformat. Meldungen sind deutsch und enthalten keine internen Details."""

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("app.errors")


class AppError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        field_errors: dict[str, str] | None = None,
        extra: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.field_errors = field_errors or {}
        self.extra = extra or {}


def not_found(message: str = "Der Eintrag wurde nicht gefunden oder Sie haben keinen Zugriff.") -> AppError:
    return AppError(404, "not_found", message)


def forbidden(message: str = "Für diese Aktion fehlt Ihnen die Berechtigung.") -> AppError:
    return AppError(403, "forbidden", message)


def conflict(
    message: str = "Der Eintrag wurde zwischenzeitlich geändert. Bitte laden Sie die Ansicht neu.",
    extra: dict | None = None,
) -> AppError:
    return AppError(409, "conflict", message, extra=extra)


def bad_request(message: str, field_errors: dict[str, str] | None = None, code: str = "invalid") -> AppError:
    return AppError(400, code, message, field_errors)


_FIELD_MESSAGES = {
    "missing": "Pflichtfeld",
    "string_too_short": "Eingabe zu kurz",
    "string_too_long": "Eingabe zu lang",
    "value_error": "Ungültiger Wert",
    "uuid_parsing": "Ungültige Kennung",
    "int_parsing": "Ganze Zahl erwartet",
    "bool_parsing": "Ja/Nein-Wert erwartet",
    "literal_error": "Unzulässiger Wert",
    "enum": "Unzulässiger Wert",
    "string_pattern_mismatch": "Ungültiges Format",
    "greater_than_equal": "Wert zu klein",
    "less_than_equal": "Wert zu groß",
}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        body = {"code": exc.code, "message": exc.message, "field_errors": exc.field_errors, **exc.extra}
        return JSONResponse(status_code=exc.status, content=body)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, str] = {}
        for err in exc.errors():
            loc = ".".join(str(p) for p in err.get("loc", []) if p not in ("body", "query", "path"))
            msg = err.get("ctx", {}).get("error") if err.get("type") == "value_error" else None
            fields[loc or "_"] = str(msg) if msg else _FIELD_MESSAGES.get(err.get("type", ""), "Ungültige Eingabe")
        return JSONResponse(
            status_code=422,
            content={
                "code": "validation_error",
                "message": "Bitte prüfen Sie die markierten Eingaben.",
                "field_errors": fields,
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        messages = {404: "Die angeforderte Ressource existiert nicht.", 405: "Methode nicht erlaubt."}
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": "http_error",
                "message": messages.get(exc.status_code, "Fehler"),
                "field_errors": {},
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        ref = uuid.uuid4().hex[:12]
        # Kein Request-Body, keine Parameter im Log – nur Typ und Stacktrace.
        log.exception("Unerwarteter Fehler (Referenz %s): %s", ref, type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={
                "code": "internal_error",
                "message": f"Ein interner Fehler ist aufgetreten. Fehlerreferenz: {ref}",
                "field_errors": {},
            },
        )
