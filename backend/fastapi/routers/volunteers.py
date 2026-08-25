from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import Case, NGO, User, Volunteer, ngo_volunteers
from schemas import (
    VolunteerAvailability,
    VolunteerCreate,
    VolunteerOut,
    VolunteerUpdate,
)
from services.jwt_service import get_current_user, require_roles
from services.ws_broadcaster import manager

router = APIRouter(prefix="/volunteers", tags=["volunteers"])

VALID_STATUSES = {"AVAILABLE", "BUSY", "OFFLINE", "SUSPENDED"}


async def _load_volunteer(volunteer_id: int, db: AsyncSession) -> Volunteer:
    result = await db.execute(
        select(Volunteer).where(Volunteer.id == volunteer_id, Volunteer.active == True)
    )
    volunteer = result.scalar_one_or_none()
    if volunteer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Volunteer not found")
    return volunteer


async def _to_out(volunteer: Volunteer, db: AsyncSession) -> VolunteerOut:
    user_result = await db.execute(select(User).where(User.id == volunteer.user_id))
    user = user_result.scalar_one_or_none()

    ngo_rows = await db.execute(
        select(ngo_volunteers.c.ngo_id).where(ngo_volunteers.c.volunteer_id == volunteer.id)
    )
    ngo_ids = [row[0] for row in ngo_rows.all()]

    case_count = (
        await db.execute(
            select(func.count(Case.id)).where(
                Case.primary_volunteer_id == volunteer.user_id, Case.active == True
            )
        )
    ).scalar_one()

    return VolunteerOut(
        id=volunteer.id,
        userId=volunteer.user_id,
        userName=user.name if user else None,
        userEmail=user.email if user else None,
        phoneNumber=volunteer.phone_number,
        status=volunteer.status,
        skills=volunteer.skills,
        serviceLocationId=volunteer.service_location_id,
        ngoIds=ngo_ids,
        assignedCaseCount=case_count,
        createdAt=volunteer.created_at,
    )


@router.post("", response_model=VolunteerOut, status_code=status.HTTP_201_CREATED)
async def create_volunteer(
    body: VolunteerCreate,
    current_user: User = Depends(require_roles("ADMIN", "VOLUNTEER")),
    db: AsyncSession = Depends(get_db),
):
    user_result = await db.execute(select(User).where(User.id == body.userId, User.active == True))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    existing = await db.execute(select(Volunteer).where(Volunteer.user_id == body.userId))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Volunteer already exists for user")

    volunteer_status = (body.status or "AVAILABLE").upper()
    if volunteer_status not in VALID_STATUSES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid status: {body.status}")

    volunteer = Volunteer(
        user_id=body.userId,
        phone_number=body.phoneNumber or user.phone_number,
        status=volunteer_status,
        skills=body.skills,
        service_location_id=body.serviceLocationId,
        active=True,
    )
    db.add(volunteer)
    await db.flush()

    for ngo_id in body.ngoIds or []:
        ngo_result = await db.execute(select(NGO).where(NGO.id == ngo_id, NGO.active == True))
        if ngo_result.scalar_one_or_none() is not None:
            await db.execute(
                ngo_volunteers.insert().values(volunteer_id=volunteer.id, ngo_id=ngo_id)
            )
    await db.flush()
    return await _to_out(volunteer, db)


@router.get("", response_model=List[VolunteerOut])
async def list_volunteers(
    status_filter: Optional[str] = Query(None, alias="status"),
    locationId: Optional[int] = Query(None),
    ngoId: Optional[int] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Volunteer).where(Volunteer.active == True)
    if status_filter:
        query = query.where(Volunteer.status == status_filter.upper())
    if locationId is not None:
        query = query.where(Volunteer.service_location_id == locationId)
    if keyword:
        like = f"%{keyword}%"
        user_ids = select(User.id).where((User.name.ilike(like)) | (User.email.ilike(like)))
        query = query.where(Volunteer.user_id.in_(user_ids))
    if ngoId is not None:
        query = query.join(ngo_volunteers, ngo_volunteers.c.volunteer_id == Volunteer.id).where(
            ngo_volunteers.c.ngo_id == ngoId
        )
    query = query.order_by(Volunteer.created_at.desc()).offset(page * size).limit(size)

    volunteers = (await db.execute(query)).scalars().all()
    return [await _to_out(v, db) for v in volunteers]


@router.get("/search", response_model=List[VolunteerOut])
async def search_volunteers(
    status_filter: Optional[str] = Query(None, alias="status"),
    keyword: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await list_volunteers(
        status_filter=status_filter,
        keyword=keyword,
        page=page,
        size=size,
        current_user=current_user,
        db=db,
    )


@router.get("/{volunteer_id}", response_model=VolunteerOut)
async def get_volunteer(
    volunteer_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    volunteer = await _load_volunteer(volunteer_id, db)
    return await _to_out(volunteer, db)


@router.put("/{volunteer_id}", response_model=VolunteerOut)
@router.patch("/{volunteer_id}", response_model=VolunteerOut)
async def update_volunteer(
    volunteer_id: int,
    body: VolunteerUpdate,
    current_user: User = Depends(require_roles("ADMIN", "VOLUNTEER")),
    db: AsyncSession = Depends(get_db),
):
    volunteer = await _load_volunteer(volunteer_id, db)
    data = body.model_dump(exclude_unset=True)

    if data.get("phoneNumber") is not None:
        volunteer.phone_number = data["phoneNumber"]
    if data.get("skills") is not None:
        volunteer.skills = data["skills"]
    if data.get("serviceLocationId") is not None:
        volunteer.service_location_id = data["serviceLocationId"]
    if data.get("status") is not None:
        new_status = data["status"].upper()
        if new_status not in VALID_STATUSES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid status: {data['status']}")
        volunteer.status = new_status
    if data.get("ngoIds") is not None:
        await db.execute(ngo_volunteers.delete().where(ngo_volunteers.c.volunteer_id == volunteer.id))
        for ngo_id in data["ngoIds"]:
            await db.execute(
                ngo_volunteers.insert().values(volunteer_id=volunteer.id, ngo_id=ngo_id)
            )
    await db.flush()
    return await _to_out(volunteer, db)


@router.delete("/{volunteer_id}")
async def delete_volunteer(
    volunteer_id: int,
    current_user: User = Depends(require_roles("ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    volunteer = await _load_volunteer(volunteer_id, db)
    volunteer.active = False
    volunteer.deleted_at = datetime.now(tz=timezone.utc)
    await db.flush()
    return {"message": f"Volunteer {volunteer_id} deleted"}


async def _set_availability(volunteer_id: int, new_status: str, db: AsyncSession) -> VolunteerOut:
    volunteer = await _load_volunteer(volunteer_id, db)
    normalized = (new_status or "").upper()
    if normalized not in VALID_STATUSES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid availability status: {new_status}")
    volunteer.status = normalized
    await db.flush()
    await manager.broadcast({"type": "volunteer_update", "volunteerId": volunteer_id, "status": normalized})
    return await _to_out(volunteer, db)


@router.patch("/{volunteer_id}/availability", response_model=VolunteerOut)
async def set_availability(
    volunteer_id: int,
    body: VolunteerAvailability,
    current_user: User = Depends(require_roles("ADMIN", "VOLUNTEER")),
    db: AsyncSession = Depends(get_db),
):
    return await _set_availability(volunteer_id, body.status, db)


@router.put("/{volunteer_id}/availability", response_model=VolunteerOut)
async def set_availability_put(
    volunteer_id: int,
    body: dict,
    current_user: User = Depends(require_roles("ADMIN", "VOLUNTEER")),
    db: AsyncSession = Depends(get_db),
):
    # Flutter compatibility: PUT with {"available": true|false}
    if isinstance(body, dict) and "available" in body and "status" not in body:
        available = bool(body.get("available"))
        new_status = "AVAILABLE" if available else "BUSY"
    else:
        new_status = str(body.get("status", ""))
    return await _set_availability(volunteer_id, new_status, db)


@router.post("/{volunteer_id}/assign-case/{case_id}", response_model=VolunteerOut)
async def assign_case(
    volunteer_id: int,
    case_id: int,
    current_user: User = Depends(require_roles("ADMIN", "VOLUNTEER")),
    db: AsyncSession = Depends(get_db),
):
    volunteer = await _load_volunteer(volunteer_id, db)
    if volunteer.status != "AVAILABLE":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Volunteer is not available")

    case_result = await db.execute(select(Case).where(Case.id == case_id, Case.active == True))
    case = case_result.scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rescue case not found")

    case.primary_volunteer_id = volunteer.user_id
    if case.status == "reported":
        case.status = "assigned"
    volunteer.status = "BUSY"
    await db.flush()
    await manager.broadcast({"type": "case_update"})
    return await _to_out(volunteer, db)
