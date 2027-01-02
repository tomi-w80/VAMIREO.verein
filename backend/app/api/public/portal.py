"""Öffentliche Schnittstelle des Mitgliederportals (0.6.0, V-P-01, OE-07).

Erreichbar ohne Anmeldung unter ``/api/public/v1/portal``. Die Endpunkte lesen keine Sitzung der internen Anwendung,
geben keine internen Kennungen und keine Mitgliederdaten aus. Ist das Portal ausgeschaltet, liefert ``/info`` nur
„nicht verfügbar“; alle anderen Endpunkte antworten mit 503. Ab 0.6.1 nimmt das Portal Aufnahmeanträge entgegen
(V-P-02): Formular mit Formular-Token, verstecktem Feld und Anfragebegrenzung; der Absender erhält immer dieselbe
Antwort, auch wenn der Antrag verworfen wurde (Spam, Grenzwert für E-Mails). Ab 0.6.2 Beitragsänderung (V-P-03):
Einmallink an die hinterlegte E-Mail-Adresse eines Mitglieds (W-9); die Antwort ist immer gleich, ob Mitgliedsnummer
und Adresse passen oder nicht.
"""

import json
import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.authn.deps import client_ip
from app.core.errors import AppError, bad_request, not_found
from app.db.session import get_db
from app.models import BrandingAsset
from app.models.portal import LEGAL_KIND_LABELS, LEGAL_KINDS
from app.services import applications, contribution_changes, organization, training
from app.services import portal as svc

router = APIRouter(prefix="/portal", tags=["Öffentlich: Mitgliederportal"])

_NO_STORE = {"Cache-Control": "no-store"}
UNAVAILABLE = "Das Portal ist derzeit nicht verfügbar."


def _require_enabled(db: Session) -> None:
    if not svc.is_enabled(db):
        raise AppError(503, "portal_disabled", UNAVAILABLE)


class PublicDocument(BaseModel):
    kind: str
    label: str
    version_label: str
    valid_from: str
    url: str


class PortalInfo(BaseModel):
    enabled: bool
    name: str
    message: str | None = None
    intro_text: str = ""
    #: nur, wenn der Verein ein eigenes Logo hinterlegt hat (TA-O03); sonst zeigt das Portal nur den Namen
    logo_url: str | None = None
    documents: list[PublicDocument] = []
    #: Übungsinstallation (0.9.4): Kennzeichnung auf jeder Seite
    training: bool = False


class ImprintOut(BaseModel):
    name: str
    street: str | None
    postal_code: str | None
    city: str | None
    phone: str | None
    email: str | None
    website: str | None
    register_court: str | None
    register_number: str | None
    representatives: list[dict[str, str]]
    vat_id: str | None
    extra: str


@router.get("/info", response_model=PortalInfo)
def info(response: Response, db: Session = Depends(get_db)) -> PortalInfo:
    response.headers.update(_NO_STORE)
    org = organization.get_organization(db)
    if not svc.is_enabled(db):
        return PortalInfo(enabled=False, name=org.name, message=UNAVAILABLE, training=training.active())
    cfg = svc.get_settings(db)
    docs = []
    for kind in LEGAL_KINDS:
        doc = svc.current_document(db, kind)
        if doc is not None:
            docs.append(
                PublicDocument(
                    kind=kind,
                    label=LEGAL_KIND_LABELS[kind],
                    version_label=doc.version_label,
                    valid_from=doc.valid_from.isoformat(),
                    url=f"/api/public/v1/portal/documents/{kind}?v={doc.sha256[:12]}",
                )
            )
    asset = db.get(BrandingAsset, "logo")
    return PortalInfo(
        training=training.active(),
        enabled=True,
        name=org.name,
        intro_text=cfg.intro_text,
        logo_url=f"/api/public/v1/branding/logo?v={asset.sha256[:12]}" if asset else None,
        documents=docs,
    )


@router.get("/imprint", response_model=ImprintOut)
def imprint(response: Response, db: Session = Depends(get_db)) -> ImprintOut:
    """Impressum aus Sys → Organisation (TA-O01) und der Ergänzung aus den Portal-Einstellungen."""
    _require_enabled(db)
    response.headers.update(_NO_STORE)
    org = organization.get_organization(db)
    return ImprintOut(
        name=org.name,
        street=org.street,
        postal_code=org.postal_code,
        city=org.city,
        phone=org.phone,
        email=str(org.email) if org.email else None,
        website=org.website,
        register_court=org.register_court,
        register_number=org.register_number,
        representatives=[{"name": r.name, "function": r.function} for r in org.representatives],
        vat_id=org.vat_id,
        extra=svc.get_settings(db).imprint_extra,
    )


@router.get("/documents/{kind}")
def document(kind: str, db: Session = Depends(get_db)) -> Response:
    """Gültige Fassung eines Rechtstexts als PDF (Satzung, Beitragsordnung, Datenschutzhinweise)."""
    _require_enabled(db)
    if kind not in LEGAL_KINDS:
        raise not_found("Dieses Dokument gibt es nicht.")
    doc = svc.current_document(db, kind)
    if doc is None:
        raise not_found("Dieses Dokument gibt es nicht.")
    return Response(
        doc.content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{doc.filename}"',
            "Cache-Control": "public, max-age=300",
        },
    )


# ------------------------------------------------------------------------------- Aufnahmeantrag (0.6.1)

RECEIVED = (
    "Vielen Dank. Wir haben Ihnen eine E-Mail mit einem Bestätigungslink geschickt. Erst nach der Bestätigung "
    "bearbeiten wir den Antrag. Bitte sehen Sie auch im Spam-Ordner nach."
)
LINK_INVALID = "Der Link ist ungültig, abgelaufen oder wurde bereits verwendet."


class OfferOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    amount: str
    interval_label: str
    proof: bool


class EntryOut(BaseModel):
    earliest: date
    latest: date
    default: date


class FormDocument(PublicDocument):
    id: uuid.UUID


class FormOut(BaseModel):
    form_token: str
    offers: list[OfferOut]
    entry: EntryOut
    documents: list[FormDocument]
    adult_age: int
    max_proof_mb: int


@router.get("/application/form", response_model=FormOut)
def application_form(response: Response, db: Session = Depends(get_db)) -> FormOut:
    """Angaben für das Antragsformular: wählbare Beiträge (W-3), Eintrittsfenster (W-8), gültige Rechtstexte (W-7)."""
    _require_enabled(db)
    response.headers.update(_NO_STORE)
    w = applications.entry_window()
    docs = []
    for kind, doc in applications.current_documents(db, w.earliest).items():
        docs.append(
            FormDocument(
                id=doc.id,
                kind=kind,
                label=LEGAL_KIND_LABELS[kind],
                version_label=doc.version_label,
                valid_from=doc.valid_from.isoformat(),
                url=f"/api/public/v1/portal/documents/{kind}?v={doc.sha256[:12]}",
            )
        )
    return FormOut(
        form_token=svc.issue_form_token(),
        offers=[
            OfferOut(
                id=o.id,
                name=o.name,
                description=o.description,
                amount=f"{o.amount:.2f}",
                interval_label=o.interval_label,
                proof=o.proof,
            )
            for o in applications.offers(db)
        ],
        entry=EntryOut(earliest=w.earliest, latest=w.latest, default=w.default),
        documents=docs,
        adult_age=applications.ADULT_AGE,
        max_proof_mb=applications.MAX_PROOF_BYTES // 1_000_000,
    )


class MessageOut(BaseModel):
    message: str


@router.post("/application", status_code=202, response_model=MessageOut)
async def submit_application(
    request: Request,
    data: str = Form(..., max_length=20_000),
    proof: UploadFile | None = File(None),
    db: Session = Depends(get_db),
) -> MessageOut:
    """Aufnahmeantrag stellen (V-P-02). Eingabefehler: 400 mit Feldern; sonst immer dieselbe Antwort (202)."""
    _require_enabled(db)
    try:
        body = applications.ApplicationIn.model_validate(json.loads(data))
    except (ValueError, ValidationError):
        raise bad_request("Die Angaben konnten nicht gelesen werden. Bitte laden Sie die Seite neu.") from None
    upload: tuple[bytes, str] | None = None
    if proof is not None and proof.filename:
        content = await proof.read(applications.MAX_PROOF_BYTES + 1)
        if content:
            upload = (content, proof.filename)
    result = applications.submit(db, body, upload, client_ip(request))
    db.commit()  # auch verworfene Versände zählen für den Grenzwert je IP
    if result.reason == "rate_ip":
        raise AppError(429, "rate_limited", "Zu viele Anträge in kurzer Zeit. Bitte versuchen Sie es später erneut.")
    return MessageOut(message=RECEIVED)


class TokenIn(BaseModel):
    token: str = Field(max_length=200)


class ConfirmOut(BaseModel):
    reference: str
    message: str


@router.post("/application/confirm", response_model=ConfirmOut)
def confirm_application(body: TokenIn, db: Session = Depends(get_db)) -> ConfirmOut:
    """Bestätigungslink einlösen (Double-Opt-in). Danach gilt der Antrag als eingegangen."""
    _require_enabled(db)
    app = applications.confirm(db, body.token)
    if app is None:
        db.rollback()
        raise bad_request(LINK_INVALID, code="link_invalid")
    db.commit()
    return ConfirmOut(
        reference=app.reference,
        message=f"Vielen Dank, Ihr Antrag ist eingegangen. Ihre Referenz lautet {app.reference}. Wir melden uns bei "
        "Ihnen.",
    )


class QuestionOut(BaseModel):
    reference: str
    question: str


@router.post("/application/question", response_model=QuestionOut)
def read_question(body: TokenIn, db: Session = Depends(get_db)) -> QuestionOut:
    """Rückfrage zu einem Antwortlink anzeigen, ohne den Link zu verbrauchen (Aufnahmeantrag oder Beitragsänderung)."""
    _require_enabled(db)
    found = applications.question_for(db, body.token) or contribution_changes.question_for(db, body.token)
    if found is None:
        raise bad_request(LINK_INVALID, code="link_invalid")
    req, text = found
    return QuestionOut(reference=req.reference, question=text)


@router.post("/application/answer", response_model=MessageOut)
def answer_question(body: applications.AnswerIn, db: Session = Depends(get_db)) -> MessageOut:
    """Antwort auf eine Rückfrage senden oder den Antrag zurückziehen (Link einmal nutzbar)."""
    _require_enabled(db)
    found = applications.answer(db, body) or contribution_changes.answer(db, body)
    if found is None:
        db.rollback()
        raise bad_request(LINK_INVALID, code="link_invalid")
    db.commit()
    if body.withdraw:
        return MessageOut(message=f"Ihr Antrag {found.reference} wurde zurückgezogen.")
    return MessageOut(message=f"Vielen Dank, Ihre Antwort zum Antrag {found.reference} ist eingegangen.")


# ------------------------------------------------------------------------- Beitragsänderung (0.6.2, V-P-03)

LINK_SENT = (
    "Wenn Mitgliedsnummer und E-Mail-Adresse zu einer Mitgliedschaft passen, haben wir Ihnen einen Link an die bei uns "
    "hinterlegte E-Mail-Adresse geschickt. Er ist 30 Minuten gültig. Bitte sehen Sie auch im Spam-Ordner nach. Ist "
    "keine oder eine andere Adresse hinterlegt, wenden Sie sich bitte schriftlich an den Verein."
)


class StartOut(BaseModel):
    form_token: str


@router.get("/change/start", response_model=StartOut)
def change_start(response: Response, db: Session = Depends(get_db)) -> StartOut:
    """Formular-Token für die Anforderung des Einmallinks."""
    _require_enabled(db)
    response.headers.update(_NO_STORE)
    return StartOut(form_token=svc.issue_form_token())


@router.post("/change/link", status_code=202, response_model=MessageOut)
def change_link(body: contribution_changes.IdentifyIn, request: Request, db: Session = Depends(get_db)) -> MessageOut:
    """Einmallink anfordern (W-9). Immer dieselbe Antwort; nur zu viele Anfragen je IP werden gemeldet."""
    _require_enabled(db)
    result = contribution_changes.request_link(db, body, client_ip(request))
    db.commit()  # auch verworfene Anfragen zählen für den Grenzwert je IP
    if result == "rate_ip":
        raise AppError(429, "rate_limited", "Zu viele Anfragen in kurzer Zeit. Bitte versuchen Sie es später erneut.")
    return MessageOut(message=LINK_SENT)


class CurrentOut(BaseModel):
    name: str | None
    amount: str | None
    additional_amount: str
    interval_label: str | None


class ChangeFormOut(BaseModel):
    member_name: str
    member_number: str | None
    current: CurrentOut
    offers: list[OfferOut]
    current_type_id: uuid.UUID | None
    earliest: date
    latest: date
    open_reference: str | None


@router.post("/change/form", response_model=ChangeFormOut)
def change_form(body: TokenIn, response: Response, db: Session = Depends(get_db)) -> ChangeFormOut:
    """Angaben zum Einmallink: aktueller Beitrag, wählbare Beiträge, frühester Termin (W-10). Verbraucht den Link
    nicht."""
    _require_enabled(db)
    response.headers.update(_NO_STORE)
    form = contribution_changes.form_for(db, body.token)
    if form is None:
        raise bad_request(LINK_INVALID, code="link_invalid")
    cur = form.current
    return ChangeFormOut(
        member_name=contribution_changes.contact_name(form.contact),
        member_number=form.contact.number,
        current=CurrentOut(
            name=cur.name,
            amount=f"{cur.amount:.2f}" if cur.amount is not None else None,
            additional_amount=f"{cur.additional_amount:.2f}",
            interval_label=cur.interval_label,
        ),
        offers=[
            OfferOut(
                id=o.id,
                name=o.name,
                description=o.description,
                amount=f"{o.amount:.2f}",
                interval_label=o.interval_label,
                proof=False,
            )
            for o in form.offers
        ],
        current_type_id=cur.assignment.contribution_type_id if cur.assignment else None,
        earliest=form.earliest,
        latest=form.latest,
        open_reference=form.open_reference,
    )


@router.post("/change", response_model=ConfirmOut)
def submit_change(body: contribution_changes.ChangeIn, db: Session = Depends(get_db)) -> ConfirmOut:
    """Antrag auf Beitragsänderung stellen (Einmallink wird verbraucht)."""
    _require_enabled(db)
    req = contribution_changes.submit(db, body)
    if req is None:
        db.rollback()
        raise bad_request(LINK_INVALID, code="link_invalid")
    db.commit()
    return ConfirmOut(
        reference=req.reference,
        message=f"Vielen Dank, Ihr Antrag auf Beitragsänderung ist eingegangen. Ihre Referenz lautet {req.reference}. "
        "Wir melden uns bei Ihnen.",
    )
