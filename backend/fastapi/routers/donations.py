from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import Case, Donation, User
from schemas import (
    DonationCreate,
    DonationCreateAuthed,
    DonationOut,
    DonationStatusChange,
    DonationSummaryOut,
    DonationUpdate,
)
from services.jwt_service import get_current_user, require_roles
from services.status_machines import donation_can_transition

router = APIRouter(prefix="/donations", tags=["donations"])


def _norm(value: Optional[str]) -> Optional[str]:
    return value.strip().lower() if isinstance(value, str) else None


def _to_out(d: Donation) -> DonationOut:
    return DonationOut(
        id=d.id,
        caseId=d.case_id,
        donorName=d.donor_name,
        amountInr=d.amount_inr,
        message=d.message,
        currency=d.currency,
        status=d.status,
        createdAt=d.created_at,
    )


async def _load_donation(donation_id: int, db: AsyncSession) -> Donation:
    result = await db.execute(select(Donation).where(Donation.id == donation_id))
    donation = result.scalar_one_or_none()
    if donation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found")
    return donation


def _can_manage(user: User, donation: Donation) -> bool:
    role = (user.role or "").upper()
    return role in {"ADMIN", "NGO"} or donation.donor_id == user.id


@router.get("", response_model=List[DonationOut])
async def list_donations(
    caseId: Optional[int] = Query(None),
    donorId: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Donation)
    # Citizens only see their own donations; NGO/Admin see everything.
    if (current_user.role or "").upper() not in {"ADMIN", "NGO"}:
        query = query.where(Donation.donor_id == current_user.id)
    if caseId is not None:
        query = query.where(Donation.case_id == caseId)
    if donorId is not None:
        query = query.where(Donation.donor_id == donorId)
    if status_filter:
        query = query.where(Donation.status == _norm(status_filter))
    query = query.order_by(Donation.created_at.desc()).offset(page * size).limit(size)

    donations = (await db.execute(query)).scalars().all()
    return [_to_out(d) for d in donations]


@router.get("/search", response_model=List[DonationOut])
async def search_donations(
    keyword: Optional[str] = Query(None),
    page: int = Query(0, ge=0),
    size: int = Query(1000, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Donation)
    if (current_user.role or "").upper() not in {"ADMIN", "NGO"}:
        query = query.where(Donation.donor_id == current_user.id)
    if keyword:
        query = query.where(Donation.message.ilike(f"%{keyword}%"))
    query = query.order_by(Donation.created_at.desc()).offset(page * size).limit(size)
    donations = (await db.execute(query)).scalars().all()
    return [_to_out(d) for d in donations]


@router.get("/summary", response_model=DonationSummaryOut)
async def donation_summary(
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    total_result = await db.execute(
        select(func.count(Donation.id), func.coalesce(func.sum(Donation.amount_inr), 0))
    )
    total_count, total_amount = total_result.one()

    completed_result = await db.execute(
        select(func.count(Donation.id), func.coalesce(func.sum(Donation.amount_inr), 0))
        .where(Donation.status == "completed")
    )
    completed_count, completed_amount = completed_result.one()

    pending_count = (
        await db.execute(select(func.count(Donation.id)).where(Donation.status == "pending"))
    ).scalar_one()

    unique_donors = (
        await db.execute(select(func.count(func.distinct(Donation.donor_id))))
    ).scalar_one()

    currency_rows = await db.execute(
        select(Donation.currency, func.count(Donation.id), func.coalesce(func.sum(Donation.amount_inr), 0))
        .group_by(Donation.currency)
    )
    by_currency = [
        {"currency": cur, "count": cnt, "totalAmount": amt}
        for cur, cnt, amt in currency_rows.all()
    ]

    return DonationSummaryOut(
        totalDonations=total_count,
        totalAmountInr=int(total_amount),
        completedDonations=completed_count,
        completedAmountInr=int(completed_amount),
        pendingDonations=pending_count,
        uniqueDonors=unique_donors,
        byCurrency=by_currency,
    )


@router.get("/case/{case_id}", response_model=List[DonationOut])
async def list_case_donations(case_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Donation).where(Donation.case_id == case_id).order_by(Donation.created_at.desc())
    )
    return [_to_out(d) for d in result.scalars().all()]


async def _create_for_case(case: Case, body: DonationCreate, user: Optional[User], db: AsyncSession) -> DonationOut:
    donation = Donation(
        case_id=case.id,
        donor_id=user.id if user else None,
        donor_name=body.donorName or (user.name if user else None) or "Anonymous",
        amount_inr=body.amountInr,
        message=body.message,
        currency=getattr(body, "currency", None) or "INR",
        # Anonymous/quick donations complete instantly (legacy behaviour);
        # authenticated donations start as pending like Spring Boot.
        status="pending" if user else "completed",
    )
    db.add(donation)
    if donation.status == "completed":
        case.donated_amount_inr = (case.donated_amount_inr or 0) + body.amountInr
    await db.flush()
    return _to_out(donation)


@router.post("/case/{case_id}", response_model=DonationOut, status_code=status.HTTP_201_CREATED)
async def create_anonymous_donation(
    case_id: int,
    body: DonationCreate,
    db: AsyncSession = Depends(get_db),
):
    case_result = await db.execute(select(Case).where(Case.id == case_id, Case.active == True))
    case = case_result.scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return await _create_for_case(case, body, None, db)


@router.post("", response_model=DonationOut, status_code=status.HTTP_201_CREATED)
async def create_authenticated_donation(
    body: DonationCreateAuthed,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    case_result = await db.execute(select(Case).where(Case.id == body.caseId, Case.active == True))
    case = case_result.scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    donation = Donation(
        case_id=body.caseId,
        donor_id=current_user.id,
        donor_name=body.donorName or current_user.name,
        amount_inr=body.amountInr,
        message=body.message,
        currency=body.currency or "INR",
        payment_provider=body.paymentMethod,
        status="pending",
    )
    db.add(donation)
    await db.flush()
    return _to_out(donation)


@router.get("/{donation_id}", response_model=DonationOut)
async def get_donation(
    donation_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    donation = await _load_donation(donation_id, db)
    if not _can_manage(current_user, donation):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to view this donation")
    return _to_out(donation)


@router.put("/{donation_id}", response_model=DonationOut)
async def update_donation(
    donation_id: int,
    body: DonationUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    donation = await _load_donation(donation_id, db)
    if donation.donor_id != current_user.id and (current_user.role or "").upper() != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the donor or an admin can update")
    if donation.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only pending donations can be updated")

    data = body.model_dump(exclude_unset=True)
    if data.get("amountInr") is not None:
        donation.amount_inr = data["amountInr"]
    if data.get("message") is not None:
        donation.message = data["message"]
    if data.get("donorName") is not None:
        donation.donor_name = data["donorName"]
    await db.flush()
    return _to_out(donation)


@router.patch("/{donation_id}/status", response_model=DonationOut)
async def change_status(
    donation_id: int,
    body: DonationStatusChange,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    donation = await _load_donation(donation_id, db)
    if not _can_manage(current_user, donation):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to change this donation")

    new_status = _norm(body.status) or body.status.lower()
    if not donation_can_transition(donation.status, new_status):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot transition donation from {donation.status} to {new_status}",
        )

    old_status = donation.status
    donation.status = new_status
    if new_status == "completed" and old_status != "completed":
        case_result = await db.execute(select(Case).where(Case.id == donation.case_id))
        case = case_result.scalar_one_or_none()
        if case is not None:
            case.donated_amount_inr = (case.donated_amount_inr or 0) + donation.amount_inr
    await db.flush()
    return _to_out(donation)


@router.post("/{donation_id}/cancel", response_model=DonationOut)
async def cancel_donation(
    donation_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    donation = await _load_donation(donation_id, db)
    if donation.donor_id != current_user.id and (current_user.role or "").upper() != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the donor or an admin can cancel")
    if donation.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only pending donations can be cancelled")
    donation.status = "cancelled"
    await db.flush()
    return _to_out(donation)


@router.delete("/{donation_id}")
async def delete_donation(
    donation_id: int,
    current_user: User = Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    donation = await _load_donation(donation_id, db)
    donation.status = "cancelled"
    donation.updated_at = datetime.now(tz=timezone.utc)
    await db.flush()
    return {"message": f"Donation {donation_id} deleted"}
