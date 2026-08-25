from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import AdoptionApplication, Case, Donation, User, Volunteer
from schemas import (
    AdvanceRequest,
    AdoptionOut,
    AssignRequest,
    CaseCreate,
    CaseDetail,
    CaseStatusChange,
    CaseSummary,
    CaseUpdate,
    DonationOut,
    NoteRequest,
)
from services.jwt_service import get_current_user, require_roles
from services.status_machines import validate_case_transition
from services.ws_broadcaster import manager

router = APIRouter(prefix="/cases", tags=["cases"])

OPEN_STATUSES = {"reported"}


def _norm(value: Optional[str]) -> Optional[str]:
    return value.strip().lower() if isinstance(value, str) else None


def _build_summary(case: Case, reporter: Optional[User], responder: Optional[User]) -> CaseSummary:
    return CaseSummary(
        id=case.id,
        status=case.status,
        severity=case.severity,
        species=case.species,
        locationLabel=case.location_label,
        imageDataUrl=case.image_url,
        probableCondition=case.probable_condition,
        firstAidSteps=case.first_aid_steps,
        estimatedCostInr=case.estimated_cost_inr,
        donatedAmountInr=case.donated_amount_inr or 0,
        notes=case.notes,
        reporterId=case.reporter_id,
        reporterName=reporter.name if reporter else None,
        responderId=case.primary_volunteer_id,
        responderName=responder.name if responder else None,
        createdAt=case.created_at,
    )


async def _get_users_for_case(case: Case, db: AsyncSession):
    reporter = None
    responder = None
    if case.reporter_id:
        r = await db.execute(select(User).where(User.id == case.reporter_id))
        reporter = r.scalar_one_or_none()
    if case.primary_volunteer_id:
        r = await db.execute(select(User).where(User.id == case.primary_volunteer_id))
        responder = r.scalar_one_or_none()
    return reporter, responder


async def _notify():
    await manager.broadcast({"type": "case_update"})


async def _load_case(case_id: int, db: AsyncSession) -> Case:
    result = await db.execute(select(Case).where(Case.id == case_id, Case.active == True))
    case = result.scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return case


async def _summary_for(case: Case, db: AsyncSession) -> CaseSummary:
    reporter, responder = await _get_users_for_case(case, db)
    return _build_summary(case, reporter, responder)


@router.get("", response_model=List[CaseSummary])
async def list_cases(
    status_filter: Optional[str] = Query(None, alias="status"),
    severity: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Case).where(Case.active == True)
    if status_filter:
        query = query.where(Case.status == _norm(status_filter))
    if severity:
        query = query.where(Case.severity == _norm(severity))
    if search:
        like = f"%{search}%"
        query = query.where(
            (Case.title.ilike(like)) | (Case.description.ilike(like)) | (Case.species.ilike(like))
        )
    query = query.order_by(Case.created_at.desc()).offset(page * size).limit(size)

    cases = (await db.execute(query)).scalars().all()
    out = []
    for c in cases:
        out.append(await _summary_for(c, db))
    return out


@router.get("/open", response_model=List[CaseSummary])
async def list_open_cases(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Case)
        .where(Case.active == True, Case.status.in_(OPEN_STATUSES))
        .order_by(Case.created_at.desc())
    )
    cases = result.scalars().all()
    out = []
    for c in cases:
        out.append(await _summary_for(c, db))
    return out


@router.get("/my", response_model=List[CaseSummary])
async def list_my_cases(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    volunteer_link = select(Volunteer.id).where(Volunteer.user_id == current_user.id)
    result = await db.execute(
        select(Case)
        .where(
            Case.active == True,
            (Case.reporter_id == current_user.id)
            | (Case.primary_volunteer_id == current_user.id),
        )
        .order_by(Case.created_at.desc())
    )
    cases = result.scalars().all()
    out = []
    for c in cases:
        out.append(await _summary_for(c, db))
    return out


@router.get("/{case_id}", response_model=CaseDetail)
async def get_case(
    case_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    case = await _load_case(case_id, db)
    summary = await _summary_for(case, db)

    d_result = await db.execute(
        select(Donation).where(Donation.case_id == case_id).order_by(Donation.created_at.desc())
    )
    donations = [
        DonationOut(
            id=d.id,
            caseId=d.case_id,
            donorName=d.donor_name,
            amountInr=d.amount_inr,
            message=d.message,
            currency=d.currency,
            status=d.status,
            createdAt=d.created_at,
        )
        for d in d_result.scalars().all()
    ]

    a_result = await db.execute(
        select(AdoptionApplication)
        .where(AdoptionApplication.case_id == case_id)
        .order_by(AdoptionApplication.created_at.desc())
    )
    adoptions = [
        AdoptionOut(
            id=a.id,
            caseId=a.case_id,
            applicantName=a.applicant_name,
            contactEmail=a.contact_email,
            reason=a.reason,
            status=a.status,
            notes=a.notes,
            createdAt=a.created_at,
        )
        for a in a_result.scalars().all()
    ]

    return CaseDetail(**summary.model_dump(), donations=donations, adoptions=adoptions)


@router.post("", response_model=CaseSummary, status_code=status.HTTP_201_CREATED)
async def create_case(
    body: CaseCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    case = Case(
        title=body.title,
        description=body.description,
        species=_norm(body.species) or body.species,
        location_label=body.locationLabel,
        image_url=body.imageDataUrl,
        severity=_norm(body.severity) or "mild",
        probable_condition=body.probableCondition,
        first_aid_steps=body.firstAidSteps,
        estimated_cost_inr=body.estimatedCostInr,
        notes=body.notes,
        latitude=body.latitude,
        longitude=body.longitude,
        reporter_id=current_user.id,
        status="reported",
        active=True,
        donated_amount_inr=0,
    )
    db.add(case)
    await db.flush()
    await _notify()
    return await _summary_for(case, db)


@router.post("/{case_id}/assign", response_model=CaseSummary)
async def assign_case(
    case_id: int,
    body: AssignRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    case = await _load_case(case_id, db)

    resp_result = await db.execute(select(User).where(User.id == body.responderId, User.active == True))
    responder = resp_result.scalar_one_or_none()
    if responder is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Responder not found")

    validate_case_transition(case.status, "assigned")
    case.primary_volunteer_id = body.responderId
    if case.status == "reported":
        case.status = "assigned"
    await db.flush()
    await _notify()
    return await _summary_for(case, db)


async def _accept_case(case_id: int, current_user: User, db: AsyncSession) -> CaseSummary:
    """Volunteer accepts an open case — mirrors RescueCaseController.accept."""
    case = await _load_case(case_id, db)
    vol_result = await db.execute(
        select(Volunteer).where(Volunteer.user_id == current_user.id, Volunteer.active == True)
    )
    volunteer = vol_result.scalar_one_or_none()

    if volunteer is not None:
        case.primary_volunteer_id = current_user.id
    if case.status == "reported":
        case.status = "assigned"
    await db.flush()
    await _notify()
    return await _summary_for(case, db)


@router.post("/{case_id}/accept", response_model=CaseSummary)
async def accept_case(
    case_id: int,
    current_user: User = Depends(require_roles("ADMIN", "VOLUNTEER", "VET", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    return await _accept_case(case_id, current_user, db)


@router.put("/{case_id}/accept", response_model=CaseSummary)
async def accept_case_put(
    case_id: int,
    current_user: User = Depends(require_roles("ADMIN", "VOLUNTEER", "VET", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    # Flutter compatibility: PUT variant of accept.
    return await _accept_case(case_id, current_user, db)


async def _change_status(case_id: int, target: Optional[str], db: AsyncSession) -> CaseSummary:
    if not target:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="status is required")
    case = await _load_case(case_id, db)
    new_status = _norm(target) or target.lower()
    try:
        validate_case_transition(case.status, new_status)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    case.status = new_status
    await db.flush()
    await _notify()
    return await _summary_for(case, db)


@router.post("/{case_id}/status", response_model=CaseSummary)
async def change_status_post(
    case_id: int,
    body: CaseStatusChange,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _change_status(case_id, body.resolve(), db)


@router.put("/{case_id}/status", response_model=CaseSummary)
async def change_status_put(
    case_id: int,
    body: CaseStatusChange,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Flutter compatibility: PUT variant.
    return await _change_status(case_id, body.resolve(), db)


@router.post("/{case_id}/advance", response_model=CaseSummary)
async def advance_case(
    case_id: int,
    body: AdvanceRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _change_status(case_id, body.event, db)


@router.put("/{case_id}", response_model=CaseSummary)
@router.patch("/{case_id}", response_model=CaseSummary)
async def update_case(
    case_id: int,
    body: CaseUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    case = await _load_case(case_id, db)
    data = body.model_dump(exclude_unset=True)
    mapping = {
        "title": "title",
        "description": "description",
        "species": "species",
        "locationLabel": "location_label",
        "severity": "severity",
        "probableCondition": "probable_condition",
        "firstAidSteps": "first_aid_steps",
        "estimatedCostInr": "estimated_cost_inr",
        "notes": "notes",
        "latitude": "latitude",
        "longitude": "longitude",
    }
    for key, column in mapping.items():
        if key in data and data[key] is not None:
            setattr(case, column, data[key])
    await db.flush()
    await _notify()
    return await _summary_for(case, db)


@router.delete("/{case_id}", response_model=dict)
async def delete_case(
    case_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, timezone

    case = await _load_case(case_id, db)
    case.active = False
    case.deleted_at = datetime.now(tz=timezone.utc)
    await db.flush()
    await _notify()
    return {"message": f"Rescue case {case_id} deleted"}


@router.post("/{case_id}/notes", response_model=CaseSummary)
async def add_note(
    case_id: int,
    body: NoteRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    case = await _load_case(case_id, db)
    existing = case.notes or ""
    case.notes = (existing + "\n" + body.text).strip() if existing else body.text
    await db.flush()
    await _notify()
    return await _summary_for(case, db)
