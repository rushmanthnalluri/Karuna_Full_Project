from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import (
    AdoptionApplication,
    Animal,
    Case,
    Donation,
    NGO,
    User,
    Veterinarian,
    Volunteer,
)
from services.jwt_service import get_current_user

router = APIRouter(prefix="/analytics", tags=["analytics"])

OPEN_CASE_STATUSES = {"reported", "assigned", "collected", "at_clinic", "in_treatment"}
CLOSED_CASE_STATUSES = {"discharged", "adopted", "released", "cancelled"}


async def _count(db: AsyncSession, model, column=None):
    query = select(func.count(model.id))
    if column is not None:
        query = query.where(column)
    return (await db.execute(query)).scalar_one()


async def _group_count(db: AsyncSession, column, where=None) -> dict:
    query = select(column, func.count()).group_by(column)
    if where is not None:
        query = query.where(where)
    rows = (await db.execute(query)).all()
    return {str(key): count for key, count in rows if key is not None}


async def _monthly_counts(db: AsyncSession, model, date_column):
    """Group rows by YYYY-MM in Python — dialect-neutral (works on PG & SQLite)."""
    rows = (await db.execute(select(date_column))).scalars().all()
    counts: dict = {}
    for created in rows:
        if created is None:
            continue
        key = f"{created.year:04d}-{created.month:02d}"
        counts[key] = counts.get(key, 0) + 1
    return [{"month": m, "count": c} for m, c in sorted(counts.items())]


async def _monthly_amounts(db: AsyncSession):
    rows = (await db.execute(select(Donation.created_at, Donation.amount_inr))).all()
    buckets: dict = {}
    for created, amount in rows:
        if created is None:
            continue
        key = f"{created.year:04d}-{created.month:02d}"
        count, total = buckets.get(key, (0, 0))
        buckets[key] = (count + 1, total + int(amount or 0))
    return [
        {"month": m, "count": c, "totalAmount": t}
        for m, (c, t) in sorted(buckets.items())
    ]


@router.get("/dashboard")
async def dashboard(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    total_cases = await _count(db, Case, Case.active == True)
    total_animals = await _count(db, Animal, Animal.active == True)
    total_ngos = await _count(db, NGO, NGO.active == True)
    total_volunteers = await _count(db, Volunteer, Volunteer.active == True)
    total_veterinarians = await _count(db, Veterinarian, Veterinarian.active == True)
    total_donations = await _count(db, Donation)
    total_adoptions = await _count(db, AdoptionApplication)

    return {
        "totalCases": total_cases,
        "totalAnimals": total_animals,
        "totalNgos": total_ngos,
        "totalVolunteers": total_volunteers,
        "totalVeterinarians": total_veterinarians,
        "totalDonations": total_donations,
        "totalAdoptions": total_adoptions,
        "casesByStatus": await _group_count(db, Case.status, Case.active == True),
        "casesByPriority": await _group_count(db, Case.severity, Case.active == True),
        "animalsBySpecies": await _group_count(db, Animal.species, Animal.active == True),
        "animalsByCondition": await _group_count(db, Animal.condition, Animal.active == True),
        "adoptionsByStatus": await _group_count(db, AdoptionApplication.status),
    }


@router.get("/cases")
async def case_analytics(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    by_status = await _group_count(db, Case.status, Case.active == True)
    open_cases = sum(by_status.get(s, 0) for s in OPEN_CASE_STATUSES)
    closed_cases = sum(by_status.get(s, 0) for s in CLOSED_CASE_STATUSES)

    month_rows = await _monthly_counts(db, Case, Case.created_at)

    location_rows = (
        await db.execute(
            select(Case.location_label, func.count())
            .where(Case.active == True, Case.location_label.isnot(None))
            .group_by(Case.location_label)
        )
    ).all()

    volunteer_rows = (
        await db.execute(
            select(Case.primary_volunteer_id, func.count())
            .where(Case.active == True, Case.primary_volunteer_id.isnot(None))
            .group_by(Case.primary_volunteer_id)
        )
    ).all()

    return {
        "totalCases": sum(by_status.values()),
        "openCases": open_cases,
        "closedCases": closed_cases,
        "casesByStatus": by_status,
        "casesBySeverity": await _group_count(db, Case.severity, Case.active == True),
        "monthlyCounts": month_rows,
        "byLocation": [{"label": l, "count": c} for l, c in location_rows],
        "byVolunteer": [{"volunteerId": v, "count": c} for v, c in volunteer_rows],
    }


@router.get("/animals")
async def animal_analytics(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    species_distribution = await _group_count(db, Animal.species, Animal.active == True)
    condition_distribution = await _group_count(db, Animal.condition, Animal.active == True)
    case_rows = (
        await db.execute(
            select(Animal.rescue_case_id, func.count())
            .where(Animal.active == True, Animal.rescue_case_id.isnot(None))
            .group_by(Animal.rescue_case_id)
        )
    ).all()
    return {
        "totalAnimals": sum(species_distribution.values()),
        "speciesDistribution": species_distribution,
        "conditionDistribution": condition_distribution,
        "byCase": [{"caseId": c, "count": n} for c, n in case_rows],
    }


@router.get("/donations")
async def donation_analytics(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    currency_rows = (
        await db.execute(
            select(Donation.currency, func.count(), func.coalesce(func.sum(Donation.amount_inr), 0))
            .group_by(Donation.currency)
        )
    ).all()

    by_month = await _monthly_amounts(db)

    status_distribution = await _group_count(db, Donation.status)

    total_amount = sum(int(total) for _, _, total in currency_rows)
    return {
        "totalDonations": sum(c for _, c, _ in currency_rows),
        "totalAmountInr": total_amount,
        "statusDistribution": status_distribution,
        "byCurrency": [
            {"currency": cur, "count": cnt, "totalAmount": int(total)}
            for cur, cnt, total in currency_rows
        ],
        "byMonth": by_month,
    }


@router.get("/adoptions")
async def adoption_analytics(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    by_status = await _group_count(db, AdoptionApplication.status)
    animal_rows = (
        await db.execute(
            select(AdoptionApplication.case_id, func.count())
            .group_by(AdoptionApplication.case_id)
        )
    ).all()
    return {
        "totalApplications": sum(by_status.values()),
        "applicationsByStatus": by_status,
        "byCase": [{"caseId": c, "count": n} for c, n in animal_rows],
    }


@router.get("/volunteers")
async def volunteer_analytics(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    by_status = await _group_count(db, Volunteer.status, Volunteer.active == True)
    case_rows = (
        await db.execute(
            select(Case.primary_volunteer_id, func.count())
            .where(Case.active == True, Case.primary_volunteer_id.isnot(None))
            .group_by(Case.primary_volunteer_id)
        )
    ).all()
    return {
        "totalVolunteers": sum(by_status.values()),
        "volunteersByStatus": by_status,
        "byCaseLoad": [{"volunteerId": v, "count": c} for v, c in case_rows],
    }


@router.get("/veterinarians")
async def veterinarian_analytics(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    specialization_rows = (
        await db.execute(
            select(Veterinarian.specialization, func.count())
            .where(Veterinarian.active == True, Veterinarian.specialization.isnot(None))
            .group_by(Veterinarian.specialization)
        )
    ).all()
    return {
        "totalVeterinarians": await _count(db, Veterinarian, Veterinarian.active == True),
        "bySpecialization": [
            {"specialization": s or "UNSPECIFIED", "count": c} for s, c in specialization_rows
        ],
    }
