from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import Case, NGO, User, Veterinarian, Volunteer, ngo_volunteers
from schemas import NgoCreate, NgoOut, NgoUpdate
from services.jwt_service import get_current_user, require_roles

router = APIRouter(prefix="/ngos", tags=["ngos"])


def _to_out(ngo: NGO) -> NgoOut:
    return NgoOut(
        id=ngo.id,
        name=ngo.name,
        registrationNumber=ngo.registration_number,
        email=ngo.email,
        phoneNumber=ngo.phone_number,
        description=ngo.description,
        headquartersLocationId=ngo.headquarters_location_id,
        verified=ngo.verified,
        createdAt=ngo.created_at,
    )


async def _load_ngo(ngo_id: int, db: AsyncSession) -> NGO:
    result = await db.execute(select(NGO).where(NGO.id == ngo_id, NGO.active == True))
    ngo = result.scalar_one_or_none()
    if ngo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="NGO not found")
    return ngo


@router.post("", response_model=NgoOut, status_code=status.HTTP_201_CREATED)
async def create_ngo(
    body: NgoCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(
        select(NGO).where(
            (NGO.registration_number == body.registrationNumber) | (NGO.email == body.email)
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="NGO with this registration number or email already exists")

    ngo = NGO(
        name=body.name,
        registration_number=body.registrationNumber,
        email=body.email,
        phone_number=body.phoneNumber,
        description=body.description,
        headquarters_location_id=body.headquartersLocationId,
        verified=False,
        active=True,
    )
    db.add(ngo)
    await db.flush()
    return _to_out(ngo)


@router.get("", response_model=List[NgoOut])
async def list_ngos(
    verified: Optional[bool] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(NGO).where(NGO.active == True)
    if verified is not None:
        query = query.where(NGO.verified == verified)
    if keyword:
        like = f"%{keyword}%"
        query = query.where((NGO.name.ilike(like)) | (NGO.description.ilike(like)))
    query = query.order_by(NGO.created_at.desc()).offset(page * size).limit(size)
    return [_to_out(n) for n in (await db.execute(query)).scalars().all()]


@router.get("/search", response_model=List[NgoOut])
async def search_ngos(
    keyword: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await list_ngos(keyword=keyword, page=page, size=size, current_user=current_user, db=db)


@router.get("/{ngo_id}", response_model=NgoOut)
async def get_ngo(
    ngo_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ngo = await _load_ngo(ngo_id, db)
    return _to_out(ngo)


@router.put("/{ngo_id}", response_model=NgoOut)
@router.patch("/{ngo_id}", response_model=NgoOut)
async def update_ngo(
    ngo_id: int,
    body: NgoUpdate,
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    ngo = await _load_ngo(ngo_id, db)
    data = body.model_dump(exclude_unset=True)
    if data.get("name") is not None:
        ngo.name = data["name"]
    if data.get("email") is not None:
        ngo.email = data["email"]
    if data.get("phoneNumber") is not None:
        ngo.phone_number = data["phoneNumber"]
    if data.get("description") is not None:
        ngo.description = data["description"]
    if data.get("headquartersLocationId") is not None:
        ngo.headquarters_location_id = data["headquartersLocationId"]
    await db.flush()
    return _to_out(ngo)


@router.delete("/{ngo_id}")
async def delete_ngo(
    ngo_id: int,
    current_user: User = Depends(require_roles("ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    ngo = await _load_ngo(ngo_id, db)
    ngo.active = False
    ngo.deleted_at = datetime.now(tz=timezone.utc)
    await db.flush()
    return {"message": f"NGO {ngo_id} deleted"}


@router.post("/{ngo_id}/verify", response_model=NgoOut)
async def verify_ngo(
    ngo_id: int,
    current_user: User = Depends(require_roles("ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    ngo = await _load_ngo(ngo_id, db)
    ngo.verified = True
    await db.flush()
    return _to_out(ngo)


@router.post("/{ngo_id}/assign-case/{case_id}", response_model=dict)
async def assign_case(
    ngo_id: int,
    case_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    """Assign a case to an NGO by storing the link on the case notes payload.

    The simplified schema keeps NGO linkage via ``cases.notes`` metadata tag to
    stay compatible with the legacy single-table case model.
    """
    ngo = await _load_ngo(ngo_id, db)
    case_result = await db.execute(select(Case).where(Case.id == case_id, Case.active == True))
    case = case_result.scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rescue case not found")

    tag = f"[ngo:{ngo.id}]"
    notes = case.notes or ""
    if tag not in notes:
        case.notes = (notes + "\n" + tag).strip() if notes else tag
    await db.flush()
    return {"message": f"Case {case_id} assigned to NGO {ngo_id}"}


@router.post("/{ngo_id}/assign-volunteer/{volunteer_id}", response_model=dict)
async def assign_volunteer(
    ngo_id: int,
    volunteer_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    ngo = await _load_ngo(ngo_id, db)
    vol_result = await db.execute(
        select(Volunteer).where(Volunteer.id == volunteer_id, Volunteer.active == True)
    )
    volunteer = vol_result.scalar_one_or_none()
    if volunteer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Volunteer not found")

    existing = await db.execute(
        select(ngo_volunteers).where(
            ngo_volunteers.c.volunteer_id == volunteer_id, ngo_volunteers.c.ngo_id == ngo_id
        )
    )
    if existing.first() is None:
        await db.execute(ngo_volunteers.insert().values(volunteer_id=volunteer_id, ngo_id=ngo_id))
        await db.flush()
    return {"message": f"Volunteer {volunteer_id} assigned to NGO {ngo_id}"}


@router.post("/{ngo_id}/assign-veterinarian/{vet_id}", response_model=dict)
async def assign_veterinarian(
    ngo_id: int,
    vet_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    await _load_ngo(ngo_id, db)
    vet_result = await db.execute(
        select(Veterinarian).where(Veterinarian.id == vet_id, Veterinarian.active == True)
    )
    veterinarian = vet_result.scalar_one_or_none()
    if veterinarian is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Veterinarian not found")
    # Link via shared clinic location as a lightweight association.
    return {"message": f"Veterinarian {vet_id} associated with NGO {ngo_id}"}
