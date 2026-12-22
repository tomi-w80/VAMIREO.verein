"""Sys → Anbindungen → E-Mail-Versand: Vorlagen mit Platzhaltern und Vorschau (TA-M05)."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authn.deps import require_any_system, require_system
from app.authz.principal import Principal
from app.core.errors import conflict, not_found
from app.db.session import get_db
from app.models import EmailTemplate
from app.services import audit, templates

router = APIRouter(prefix="/admin", tags=["Administration: E-Mail-Vorlagen"])
_templates = require_system("config.templates.manage")
_templates_view = require_any_system("config.templates.read", "config.templates.manage")


class TemplateOut(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    audience: str
    subject: str
    body_text: str
    required_placeholders: list[str]
    updated_at: datetime
    version: int


class TemplateIn(BaseModel):
    version: int
    subject: str = Field(min_length=3, max_length=300)
    body_text: str = Field(min_length=10, max_length=20000)


class TemplateCatalog(BaseModel):
    templates: list[TemplateOut]
    placeholders: dict[str, str]


@router.get("/email-templates", response_model=TemplateCatalog)
def list_templates(_: Principal = Depends(_templates_view), db: Session = Depends(get_db)) -> TemplateCatalog:
    rows = db.execute(select(EmailTemplate).order_by(EmailTemplate.name)).scalars()
    return TemplateCatalog(
        templates=[TemplateOut.model_validate(t, from_attributes=True) for t in rows],
        placeholders=templates.PLACEHOLDERS,
    )


class TemplatePreviewIn(BaseModel):
    subject: str = Field(min_length=1, max_length=300)
    body_text: str = Field(min_length=1, max_length=20000)


class TemplatePreviewOut(BaseModel):
    subject: str
    body: str


@router.post("/email-templates/{template_id}/preview", response_model=TemplatePreviewOut)
def preview_template(
    template_id: uuid.UUID,
    body: TemplatePreviewIn,
    _: Principal = Depends(_templates_view),
    db: Session = Depends(get_db),
) -> TemplatePreviewOut:
    """Vorschau des bearbeiteten Texts mit fiktiven Beispieldaten; prüft dieselben Regeln wie das Speichern."""
    t = db.get(EmailTemplate, template_id)
    if t is None:
        raise not_found()
    templates.validate_template(body.subject, body.body_text, t.required_placeholders, t.audience)
    subject, text = templates.preview_text(body.subject, body.body_text)
    return TemplatePreviewOut(subject=subject, body=text)


@router.put("/email-templates/{template_id}", response_model=TemplateOut)
def update_template(
    template_id: uuid.UUID, body: TemplateIn, actor: Principal = Depends(_templates), db: Session = Depends(get_db)
) -> TemplateOut:
    t = db.get(EmailTemplate, template_id)
    if t is None:
        raise not_found()
    if t.version != body.version:
        raise conflict()
    templates.validate_template(body.subject, body.body_text, t.required_placeholders, t.audience)
    t.subject, t.body_text, t.updated_by = body.subject.strip(), body.body_text, actor.user.id
    db.flush()
    audit.record(
        db, "config.template.updated", actor.actor, object_type="email_template", object_id=t.id, details={"key": t.key}
    )
    db.commit()
    return TemplateOut.model_validate(t, from_attributes=True)
