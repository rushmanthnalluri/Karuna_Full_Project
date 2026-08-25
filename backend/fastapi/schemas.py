from __future__ import annotations
from datetime import datetime
from typing import Generic, List, Optional, TypeVar
from pydantic import BaseModel, EmailStr, Field, field_validator


# ── Auth ─────────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str
    role: Optional[str] = None
    phone: Optional[str] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refreshToken: str


class AuthResponse(BaseModel):
    token: str
    refreshToken: str
    userId: int
    name: str
    email: str
    role: str


class TokenPair(BaseModel):
    token: str
    refreshToken: str


# ── Donations ─────────────────────────────────────────────────────────────────

class DonationCreate(BaseModel):
    donorName: str
    amountInr: int
    message: Optional[str] = None


class DonationOut(BaseModel):
    id: int
    caseId: int
    donorName: Optional[str]
    amountInr: int
    message: Optional[str]
    currency: str
    status: str
    createdAt: datetime

    class Config:
        from_attributes = True


# ── Adoptions ─────────────────────────────────────────────────────────────────

class AdoptionApply(BaseModel):
    applicantName: str
    contact: str
    reason: str


class AdoptionUpdate(BaseModel):
    status: str


class AdoptionOut(BaseModel):
    id: int
    caseId: int
    applicantName: Optional[str]
    contactEmail: Optional[str]
    reason: Optional[str]
    status: str
    notes: Optional[str]
    createdAt: datetime

    class Config:
        from_attributes = True


# ── Cases ─────────────────────────────────────────────────────────────────────

class CaseCreate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    species: Optional[str] = None
    locationLabel: Optional[str] = None
    imageDataUrl: Optional[str] = None
    severity: Optional[str] = "mild"
    probableCondition: Optional[str] = None
    firstAidSteps: Optional[str] = None
    estimatedCostInr: Optional[int] = None
    notes: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class AssignRequest(BaseModel):
    responderId: int


class AdvanceRequest(BaseModel):
    event: str


class NoteRequest(BaseModel):
    text: str


class CaseSummary(BaseModel):
    id: int
    status: str
    severity: str
    species: Optional[str]
    locationLabel: Optional[str]
    imageDataUrl: Optional[str]
    probableCondition: Optional[str]
    firstAidSteps: Optional[str]
    estimatedCostInr: Optional[int]
    donatedAmountInr: int
    notes: Optional[str]
    reporterId: Optional[int]
    reporterName: Optional[str]
    responderId: Optional[int]
    responderName: Optional[str]
    createdAt: datetime

    class Config:
        from_attributes = True


class CaseDetail(CaseSummary):
    donations: List[DonationOut] = []
    adoptions: List[AdoptionOut] = []


# ── Users ─────────────────────────────────────────────────────────────────────

class ResponderOut(BaseModel):
    id: int
    name: str
    email: str
    role: str

    class Config:
        from_attributes = True


# ── AI ────────────────────────────────────────────────────────────────────────

class TriageRequest(BaseModel):
    imageDataUrl: Optional[str] = None
    description: Optional[str] = None
    species: Optional[str] = None
    locationLabel: Optional[str] = None


class TriageResponse(BaseModel):
    severity: str
    probableCondition: str
    firstAidSteps: List[str]
    confidence: float


class PainIndexRequest(BaseModel):
    species: str
    gcps1: int
    gcps2: int
    gcps3: int
    gcps4: int
    weight: Optional[float] = None
    temperature: Optional[float] = None
    heartRate: Optional[int] = None


class PainIndexResponse(BaseModel):
    painLevel: str
    confidence: float
    advice: str


# ── Auth additions ───────────────────────────────────────────────────────────

class GoogleAuthRequest(BaseModel):
    idToken: str
    role: Optional[str] = None


class MessageResponse(BaseModel):
    message: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    newPassword: str = Field(min_length=8)
    confirmPassword: str


class ChangePasswordRequest(BaseModel):
    currentPassword: str
    newPassword: str = Field(min_length=8)
    confirmPassword: str


class VerifyEmailRequest(BaseModel):
    token: str


# ── Pagination envelope (mirrors Spring Page<T>) ─────────────────────────────

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    content: List[T]
    totalElements: int
    totalPages: int
    page: int
    size: int


# ── Cases additions ──────────────────────────────────────────────────────────

class CaseStatusChange(BaseModel):
    status: Optional[str] = None  # Flutter sends {"status": ...}
    event: Optional[str] = None   # web portals send {"event": ...}

    def resolve(self) -> Optional[str]:
        return self.status or self.event


class CaseUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    species: Optional[str] = None
    locationLabel: Optional[str] = None
    severity: Optional[str] = None
    probableCondition: Optional[str] = None
    firstAidSteps: Optional[str] = None
    estimatedCostInr: Optional[int] = None
    notes: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


# ── Donations additions ──────────────────────────────────────────────────────

class DonationCreateAuthed(BaseModel):
    caseId: int
    amountInr: int = Field(gt=0)
    donorName: Optional[str] = None
    message: Optional[str] = None
    currency: str = "INR"
    paymentMethod: Optional[str] = None


class DonationUpdate(BaseModel):
    amountInr: Optional[int] = Field(default=None, gt=0)
    message: Optional[str] = None
    donorName: Optional[str] = None


class DonationStatusChange(BaseModel):
    status: str


class DonationSummaryOut(BaseModel):
    totalDonations: int
    totalAmountInr: int
    completedDonations: int
    completedAmountInr: int
    pendingDonations: int
    uniqueDonors: int
    byCurrency: List[dict] = []


# ── Adoptions additions ──────────────────────────────────────────────────────

class AdoptionCreate(BaseModel):
    caseId: int
    applicantName: str
    contact: Optional[str] = None
    contactEmail: Optional[str] = None
    reason: Optional[str] = None
    adopterIdUrl: Optional[str] = None


class AdoptionStatusChange(BaseModel):
    status: str


class AdoptionCheckin(BaseModel):
    note: Optional[str] = None


# ── Volunteers ───────────────────────────────────────────────────────────────

class VolunteerCreate(BaseModel):
    userId: int
    phoneNumber: Optional[str] = None
    status: str = "AVAILABLE"
    skills: Optional[str] = None
    serviceLocationId: Optional[int] = None
    ngoIds: List[int] = []


class VolunteerUpdate(BaseModel):
    phoneNumber: Optional[str] = None
    status: Optional[str] = None
    skills: Optional[str] = None
    serviceLocationId: Optional[int] = None
    ngoIds: Optional[List[int]] = None


class VolunteerAvailability(BaseModel):
    status: str  # AVAILABLE | BUSY | OFFLINE | SUSPENDED


class VolunteerOut(BaseModel):
    id: int
    userId: int
    userName: Optional[str] = None
    userEmail: Optional[str] = None
    phoneNumber: Optional[str]
    status: str
    skills: Optional[str]
    serviceLocationId: Optional[int]
    ngoIds: List[int] = []
    assignedCaseCount: int = 0
    createdAt: datetime

    class Config:
        from_attributes = True


# ── Animals ──────────────────────────────────────────────────────────────────

class AnimalCreate(BaseModel):
    name: Optional[str] = None
    species: str = "UNKNOWN"
    breed: Optional[str] = None
    condition: str = "UNKNOWN"
    color: Optional[str] = None
    sex: Optional[str] = None
    estimatedAge: Optional[str] = None
    lastKnownLocationId: Optional[int] = None
    rescueCaseId: Optional[int] = None


class AnimalUpdate(BaseModel):
    name: Optional[str] = None
    species: Optional[str] = None
    breed: Optional[str] = None
    condition: Optional[str] = None
    color: Optional[str] = None
    sex: Optional[str] = None
    estimatedAge: Optional[str] = None
    lastKnownLocationId: Optional[int] = None
    rescueCaseId: Optional[int] = None


class AnimalOut(BaseModel):
    id: int
    name: Optional[str]
    species: str
    breed: Optional[str]
    condition: str
    color: Optional[str]
    sex: Optional[str]
    estimatedAge: Optional[str]
    lastKnownLocationId: Optional[int]
    rescueCaseId: Optional[int]
    createdAt: datetime

    class Config:
        from_attributes = True


# ── NGOs ─────────────────────────────────────────────────────────────────────

class NgoCreate(BaseModel):
    name: str
    registrationNumber: str
    email: Optional[EmailStr] = None
    phoneNumber: Optional[str] = None
    description: Optional[str] = None
    headquartersLocationId: Optional[int] = None


class NgoUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    phoneNumber: Optional[str] = None
    description: Optional[str] = None
    headquartersLocationId: Optional[int] = None


class NgoOut(BaseModel):
    id: int
    name: str
    registrationNumber: str
    email: Optional[str]
    phoneNumber: Optional[str]
    description: Optional[str]
    headquartersLocationId: Optional[int]
    verified: bool
    createdAt: datetime

    class Config:
        from_attributes = True


# ── Veterinarians ────────────────────────────────────────────────────────────

class VeterinarianCreate(BaseModel):
    userId: int
    licenseNumber: str
    clinicName: Optional[str] = None
    specialization: Optional[str] = None
    email: Optional[EmailStr] = None
    phoneNumber: Optional[str] = None
    clinicLocationId: Optional[int] = None


class VeterinarianUpdate(BaseModel):
    clinicName: Optional[str] = None
    specialization: Optional[str] = None
    email: Optional[EmailStr] = None
    phoneNumber: Optional[str] = None
    clinicLocationId: Optional[int] = None


class VeterinarianOut(BaseModel):
    id: int
    userId: int
    userName: Optional[str] = None
    userEmail: Optional[str] = None
    licenseNumber: str
    clinicName: Optional[str]
    specialization: Optional[str]
    email: Optional[str]
    phoneNumber: Optional[str]
    clinicLocationId: Optional[int]
    createdAt: datetime

    class Config:
        from_attributes = True


# ── Analytics ────────────────────────────────────────────────────────────────

class DashboardOut(BaseModel):
    totalCases: int
    totalAnimals: int
    totalNgos: int
    totalVolunteers: int
    totalVeterinarians: int
    totalDonations: int
    totalAdoptions: int
    casesByStatus: dict = {}
    casesByPriority: dict = {}
    animalsBySpecies: dict = {}
    animalsByCondition: dict = {}
    adoptionsByStatus: dict = {}
