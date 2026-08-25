from datetime import datetime, timezone
from typing import List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import User, Veterinarian
from schemas import VeterinarianCreate, VeterinarianOut, VeterinarianUpdate
from services.jwt_service import get_current_user, require_roles

router = APIRouter(prefix="/veterinarians", tags=["veterinarians"])

FDA_API_URL = "https://api.fda.gov/animalandveterinary/event.json"


def _to_out(vet: Veterinarian, user: Optional[User] = None) -> VeterinarianOut:
    return VeterinarianOut(
        id=vet.id,
        userId=vet.user_id,
        userName=user.name if user else None,
        userEmail=user.email if user else None,
        licenseNumber=vet.license_number,
        clinicName=vet.clinic_name,
        specialization=vet.specialization,
        email=vet.email,
        phoneNumber=vet.phone_number,
        clinicLocationId=vet.clinic_location_id,
        createdAt=vet.created_at,
    )


async def _load_vet(vet_id: int, db: AsyncSession) -> Veterinarian:
    result = await db.execute(
        select(Veterinarian).where(Veterinarian.id == vet_id, Veterinarian.active == True)
    )
    veterinarian = result.scalar_one_or_none()
    if veterinarian is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Veterinarian not found")
    return veterinarian


async def _to_out_with_user(vet: Veterinarian, db: AsyncSession) -> VeterinarianOut:
    user_result = await db.execute(select(User).where(User.id == vet.user_id))
    user = user_result.scalar_one_or_none()
    return _to_out(vet, user)


@router.post("", response_model=VeterinarianOut, status_code=status.HTTP_201_CREATED)
async def create_veterinarian(
    body: VeterinarianCreate,
    current_user: User = Depends(require_roles("ADMIN", "VET")),
    db: AsyncSession = Depends(get_db),
):
    user_result = await db.execute(select(User).where(User.id == body.userId, User.active == True))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    existing = await db.execute(
        select(Veterinarian).where(
            (Veterinarian.user_id == body.userId) | (Veterinarian.license_number == body.licenseNumber)
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Veterinarian already exists for this user or license number",
        )

    veterinarian = Veterinarian(
        user_id=body.userId,
        license_number=body.licenseNumber,
        clinic_name=body.clinicName,
        specialization=body.specialization,
        email=body.email or user.email,
        phone_number=body.phoneNumber or user.phone_number,
        clinic_location_id=body.clinicLocationId,
        active=True,
    )
    db.add(veterinarian)
    await db.flush()
    return _to_out(veterinarian, user)


@router.get("", response_model=List[VeterinarianOut])
async def list_veterinarians(
    specialization: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Veterinarian).where(Veterinarian.active == True)
    if specialization:
        query = query.where(Veterinarian.specialization.ilike(f"%{specialization}%"))
    if keyword:
        like = f"%{keyword}%"
        query = query.where(
            (Veterinarian.clinic_name.ilike(like))
            | (Veterinarian.license_number.ilike(like))
            | (Veterinarian.email.ilike(like))
        )
    query = query.order_by(Veterinarian.created_at.desc()).offset(page * size).limit(size)

    vets = (await db.execute(query)).scalars().all()
    return [await _to_out_with_user(v, db) for v in vets]


@router.get("/search", response_model=List[VeterinarianOut])
async def search_veterinarians(
    keyword: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await list_veterinarians(keyword=keyword, page=page, size=size, current_user=current_user, db=db)


@router.get("/drugs")
async def search_drugs(
    query: str = Query(..., min_length=2),
    current_user: User = Depends(get_current_user),
):
    """Search veterinary drugs via the openFDA animal & veterinary API.

    Ported from com.karuna.service.VetDrugService.
    """
    clean_query = query.strip().replace('"', "")
    if not clean_query:
        return []

    search_param = (
        f'drug.active_ingredients.name:"{clean_query}" OR drug.brand_name:"{clean_query}"'
    )
    url = f"{FDA_API_URL}?search={httpx.QueryParams({'search': search_param})['search']}&limit=15"

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(url)
            response.raise_for_status()
            body = response.json()
    except Exception:
        return []

    results = body.get("results") or []
    unique_drugs: dict = {}
    for event in results:
        reactions = [
            r.get("veddra_term_name")
            for r in (event.get("reaction") or [])
            if r.get("veddra_term_name")
        ]
        for drug in event.get("drug") or []:
            brand_name = drug.get("brand_name")
            if not brand_name or brand_name in unique_drugs:
                continue
            unique_drugs[brand_name] = {
                "brandName": brand_name,
                "activeIngredients": [
                    i.get("name") for i in (drug.get("active_ingredients") or []) if i.get("name")
                ],
                "dosageForm": drug.get("dosage_form"),
                "route": drug.get("route"),
                "reportedReactions": reactions[:5],
            }
    return list(unique_drugs.values())


@router.get("/{vet_id}", response_model=VeterinarianOut)
async def get_veterinarian(
    vet_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    veterinarian = await _load_vet(vet_id, db)
    return await _to_out_with_user(veterinarian, db)


@router.put("/{vet_id}", response_model=VeterinarianOut)
@router.patch("/{vet_id}", response_model=VeterinarianOut)
async def update_veterinarian(
    vet_id: int,
    body: VeterinarianUpdate,
    current_user: User = Depends(require_roles("ADMIN", "VET")),
    db: AsyncSession = Depends(get_db),
):
    veterinarian = await _load_vet(vet_id, db)
    data = body.model_dump(exclude_unset=True)
    if data.get("clinicName") is not None:
        veterinarian.clinic_name = data["clinicName"]
    if data.get("specialization") is not None:
        veterinarian.specialization = data["specialization"]
    if data.get("email") is not None:
        veterinarian.email = data["email"]
    if data.get("phoneNumber") is not None:
        veterinarian.phone_number = data["phoneNumber"]
    if data.get("clinicLocationId") is not None:
        veterinarian.clinic_location_id = data["clinicLocationId"]
    await db.flush()
    return await _to_out_with_user(veterinarian, db)


@router.delete("/{vet_id}")
async def delete_veterinarian(
    vet_id: int,
    current_user: User = Depends(require_roles("ADMIN")),
    db: AsyncSession = Depends(get_db),
):
    veterinarian = await _load_vet(vet_id, db)
    veterinarian.active = False
    veterinarian.deleted_at = datetime.now(tz=timezone.utc)
    await db.flush()
    return {"message": f"Veterinarian {vet_id} deleted"}


@router.post("/{vet_id}/assign-case/{case_id}", response_model=dict)
async def assign_case(
    vet_id: int,
    case_id: int,
    current_user: User = Depends(require_roles("ADMIN", "VET", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    veterinarian = await _load_vet(vet_id, db)
    from models import Case

    case_result = await db.execute(select(Case).where(Case.id == case_id, Case.active == True))
    case = case_result.scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rescue case not found")

    tag = f"[vet:{veterinarian.id}]"
    notes = case.notes or ""
    if tag not in notes:
        case.notes = (notes + "\n" + tag).strip() if notes else tag
    await db.flush()
    return {"message": f"Veterinarian {vet_id} assigned to case {case_id}"}
