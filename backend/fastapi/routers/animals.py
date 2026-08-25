from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import Animal, Case, User
from schemas import AnimalCreate, AnimalOut, AnimalUpdate
from services.jwt_service import get_current_user, require_roles

router = APIRouter(prefix="/animals", tags=["animals"])

SPECIES = {"DOG", "CAT", "COW", "BIRD", "GOAT", "OTHER", "UNKNOWN"}
CONDITIONS = {"UNKNOWN", "STABLE", "INJURED", "CRITICAL", "RECOVERING", "HEALTHY", "DECEASED"}


def _norm(value: Optional[str]) -> Optional[str]:
    return value.strip().upper() if isinstance(value, str) else None


def _to_out(animal: Animal) -> AnimalOut:
    return AnimalOut(
        id=animal.id,
        name=animal.name,
        species=animal.species,
        breed=animal.breed,
        condition=animal.condition,
        color=animal.color,
        sex=animal.sex,
        estimatedAge=animal.estimated_age,
        lastKnownLocationId=animal.last_known_location_id,
        rescueCaseId=animal.rescue_case_id,
        createdAt=animal.created_at,
    )


async def _load_animal(animal_id: int, db: AsyncSession) -> Animal:
    result = await db.execute(select(Animal).where(Animal.id == animal_id, Animal.active == True))
    animal = result.scalar_one_or_none()
    if animal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Animal not found")
    return animal


@router.post("", response_model=AnimalOut, status_code=status.HTTP_201_CREATED)
async def create_animal(
    body: AnimalCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    species = _norm(body.species) or "UNKNOWN"
    condition = _norm(body.condition) or "UNKNOWN"
    if species not in SPECIES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid species: {body.species}")
    if condition not in CONDITIONS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid condition: {body.condition}")

    if body.rescueCaseId is not None:
        case_result = await db.execute(select(Case).where(Case.id == body.rescueCaseId))
        if case_result.scalar_one_or_none() is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rescue case not found")

    animal = Animal(
        name=body.name,
        species=species,
        breed=body.breed,
        condition=condition,
        color=body.color,
        sex=body.sex,
        estimated_age=body.estimatedAge,
        last_known_location_id=body.lastKnownLocationId,
        rescue_case_id=body.rescueCaseId,
        active=True,
    )
    db.add(animal)
    await db.flush()
    return _to_out(animal)


@router.get("", response_model=List[AnimalOut])
async def list_animals(
    species: Optional[str] = Query(None),
    condition: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Animal).where(Animal.active == True)
    if species:
        query = query.where(Animal.species == _norm(species))
    if condition:
        query = query.where(Animal.condition == _norm(condition))
    if keyword:
        like = f"%{keyword}%"
        query = query.where(
            (Animal.name.ilike(like)) | (Animal.breed.ilike(like)) | (Animal.color.ilike(like))
        )
    query = query.order_by(Animal.created_at.desc()).offset(page * size).limit(size)
    return [_to_out(a) for a in (await db.execute(query)).scalars().all()]


@router.get("/search", response_model=List[AnimalOut])
async def search_animals(
    keyword: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await list_animals(keyword=keyword, page=page, size=size, current_user=current_user, db=db)


@router.get("/{animal_id}", response_model=AnimalOut)
async def get_animal(
    animal_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    animal = await _load_animal(animal_id, db)
    return _to_out(animal)


@router.put("/{animal_id}", response_model=AnimalOut)
@router.patch("/{animal_id}", response_model=AnimalOut)
async def update_animal(
    animal_id: int,
    body: AnimalUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    animal = await _load_animal(animal_id, db)
    data = body.model_dump(exclude_unset=True)

    if data.get("species") is not None:
        species = _norm(data["species"]) or "UNKNOWN"
        if species not in SPECIES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid species: {data['species']}")
        animal.species = species
    if data.get("condition") is not None:
        condition = _norm(data["condition"]) or "UNKNOWN"
        if condition not in CONDITIONS:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid condition: {data['condition']}")
        animal.condition = condition
    for key in ("name", "breed", "color", "sex"):
        if data.get(key) is not None:
            setattr(animal, key, data[key])
    if data.get("estimatedAge") is not None:
        animal.estimated_age = data["estimatedAge"]
    if data.get("lastKnownLocationId") is not None:
        animal.last_known_location_id = data["lastKnownLocationId"]
    if data.get("rescueCaseId") is not None:
        animal.rescue_case_id = data["rescueCaseId"]
    await db.flush()
    return _to_out(animal)


@router.delete("/{animal_id}")
async def delete_animal(
    animal_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    animal = await _load_animal(animal_id, db)
    animal.active = False
    animal.deleted_at = datetime.now(tz=timezone.utc)
    await db.flush()
    return {"message": f"Animal {animal_id} deleted"}


@router.post("/{animal_id}/assign-case/{case_id}", response_model=AnimalOut)
async def assign_case(
    animal_id: int,
    case_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO", "VOLUNTEER", "VET")),
    db: AsyncSession = Depends(get_db),
):
    animal = await _load_animal(animal_id, db)
    case_result = await db.execute(select(Case).where(Case.id == case_id, Case.active == True))
    case = case_result.scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rescue case not found")
    animal.rescue_case_id = case_id
    await db.flush()
    return _to_out(animal)


@router.delete("/{animal_id}/assign-case")
async def unassign_case(
    animal_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO", "VOLUNTEER", "VET")),
    db: AsyncSession = Depends(get_db),
):
    animal = await _load_animal(animal_id, db)
    animal.rescue_case_id = None
    await db.flush()
    return _to_out(animal)
