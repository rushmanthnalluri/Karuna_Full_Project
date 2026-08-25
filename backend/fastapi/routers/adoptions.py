from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import AdoptionApplication, Case, User
from schemas import (
    AdoptionApply,
    AdoptionCheckin,
    AdoptionCreate,
    AdoptionOut,
    AdoptionStatusChange,
    AdoptionUpdate,
)
from services.jwt_service import get_current_user, require_roles
from services.status_machines import adoption_can_transition

router = APIRouter(prefix="/adoptions", tags=["adoptions"])


def _norm(value: Optional[str]) -> Optional[str]:
    return value.strip().lower() if isinstance(value, str) else None


def _to_out(a: AdoptionApplication) -> AdoptionOut:
    return AdoptionOut(
        id=a.id,
        caseId=a.case_id,
        applicantName=a.applicant_name,
        contactEmail=a.contact_email or a.contact,
        reason=a.reason,
        status=a.status,
        notes=a.notes,
        createdAt=a.created_at,
    )


async def _load_application(adoption_id: int, db: AsyncSession) -> AdoptionApplication:
    result = await db.execute(
        select(AdoptionApplication).where(AdoptionApplication.id == adoption_id)
    )
    application = result.scalar_one_or_none()
    if application is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Adoption application not found")
    return application


def _is_manager(user: User) -> bool:
    return (user.role or "").upper() in {"ADMIN", "NGO"}


@router.get("", response_model=List[AdoptionOut])
async def list_applications(
    status_filter: Optional[str] = Query(None, alias="status"),
    caseId: Optional[int] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(AdoptionApplication)
    if status_filter:
        query = query.where(AdoptionApplication.status == _norm(status_filter))
    if caseId is not None:
        query = query.where(AdoptionApplication.case_id == caseId)
    if keyword:
        like = f"%{keyword}%"
        query = query.where(
            (AdoptionApplication.applicant_name.ilike(like)) | (AdoptionApplication.reason.ilike(like))
        )
    query = query.order_by(AdoptionApplication.created_at.desc()).offset(page * size).limit(size)
    return [_to_out(a) for a in (await db.execute(query)).scalars().all()]


@router.get("/search", response_model=List[AdoptionOut])
async def search_applications(
    keyword: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await list_applications(keyword=keyword, page=page, size=size, current_user=current_user, db=db)


@router.get("/case/{case_id}", response_model=List[AdoptionOut])
async def list_case_adoptions(
    case_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(AdoptionApplication)
        .where(AdoptionApplication.case_id == case_id)
        .order_by(AdoptionApplication.created_at.desc())
    )
    return [_to_out(a) for a in result.scalars().all()]


@router.post("/case/{case_id}/apply", response_model=AdoptionOut, status_code=status.HTTP_201_CREATED)
async def apply_for_adoption(
    case_id: int,
    body: AdoptionApply,
    db: AsyncSession = Depends(get_db),
):
    case_result = await db.execute(select(Case).where(Case.id == case_id, Case.active == True))
    if case_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    application = AdoptionApplication(
        case_id=case_id,
        applicant_name=body.applicantName,
        contact_email=body.contact,
        reason=body.reason,
        status="submitted",
    )
    db.add(application)
    await db.flush()
    return _to_out(application)


@router.post("", response_model=AdoptionOut, status_code=status.HTTP_201_CREATED)
async def create_application(
    body: AdoptionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    case_result = await db.execute(select(Case).where(Case.id == body.caseId, Case.active == True))
    if case_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    application = AdoptionApplication(
        case_id=body.caseId,
        applicant_id=current_user.id,
        applicant_name=body.applicantName or current_user.name,
        contact_email=body.contactEmail or current_user.email,
        reason=body.reason,
        notes=body.adopterIdUrl,
        status="submitted",
    )
    db.add(application)
    await db.flush()
    return _to_out(application)


@router.get("/{adoption_id}", response_model=AdoptionOut)
async def get_application(
    adoption_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    application = await _load_application(adoption_id, db)
    return _to_out(application)


@router.put("/{adoption_id}", response_model=AdoptionOut)
async def update_adoption(
    adoption_id: int,
    body: AdoptionUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    application = await _load_application(adoption_id, db)

    # Legacy behaviour: PUT with a status performs a validated transition.
    target = _norm(body.status)
    if target and target != application.status:
        if not _is_manager(current_user) and application.applicant_id not in (None, current_user.id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to update this application")
        if not adoption_can_transition(application.status, target):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot transition adoption application from {application.status} to {target}",
            )
        application.status = target
    await db.flush()
    return _to_out(application)


async def _transition(
    adoption_id: int,
    target: str,
    user: User,
    db: AsyncSession,
    require_manager: bool = False,
    require_applicant: bool = False,
) -> AdoptionApplication:
    application = await _load_application(adoption_id, db)
    if require_manager and not _is_manager(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Requires NGO or Admin role")
    if require_applicant and application.applicant_id not in (None, user.id) and not _is_manager(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the applicant may withdraw")

    new_status = _norm(target) or target.lower()
    if not adoption_can_transition(application.status, new_status):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot transition adoption application from {application.status} to {new_status}",
        )
    application.status = new_status
    await db.flush()
    return application


@router.patch("/{adoption_id}/status", response_model=AdoptionOut)
async def change_status(
    adoption_id: int,
    body: AdoptionStatusChange,
    current_user: User = Depends(require_roles("ADMIN", "NGO", "CITIZEN", "VOLUNTEER")),
    db: AsyncSession = Depends(get_db),
):
    application = await _transition(adoption_id, body.status, current_user, db)
    return _to_out(application)


@router.post("/{adoption_id}/approve", response_model=AdoptionOut)
async def approve(
    adoption_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    application = await _transition(adoption_id, "approved", current_user, db, require_manager=True)
    return _to_out(application)


@router.post("/{adoption_id}/reject", response_model=AdoptionOut)
async def reject(
    adoption_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    application = await _transition(adoption_id, "rejected", current_user, db, require_manager=True)
    return _to_out(application)


@router.post("/{adoption_id}/withdraw", response_model=AdoptionOut)
async def withdraw(
    adoption_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    application = await _transition(adoption_id, "withdrawn", current_user, db, require_applicant=True)
    return _to_out(application)


@router.post("/{adoption_id}/complete", response_model=AdoptionOut)
async def complete(
    adoption_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    application = await _transition(adoption_id, "completed", current_user, db, require_manager=True)
    return _to_out(application)


@router.post("/{adoption_id}/checkin", response_model=AdoptionOut)
async def checkin(
    adoption_id: int,
    body: AdoptionCheckin,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Flutter compatibility: append a welfare check-in note."""
    application = await _load_application(adoption_id, db)
    stamp = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    entry = f"[checkin {stamp}] {current_user.name}: {body.note or 'Checked in on the animal'}"
    application.notes = (application.notes + "\n" + entry).strip() if application.notes else entry
    await db.flush()
    return _to_out(application)


@router.delete("/{adoption_id}")
async def delete_adoption(
    adoption_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime as dt

    application = await _load_application(adoption_id, db)
    application.updated_at = dt.now(tz=timezone.utc)
    await db.delete(application)
    await db.flush()
    return {"message": f"Adoption application {adoption_id} deleted"}
