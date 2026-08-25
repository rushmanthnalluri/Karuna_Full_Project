from datetime import datetime
from sqlalchemy import (
    BigInteger, Boolean, Column, DateTime, Double,
    ForeignKey, Integer, String, Table, Text, func,
)
from database import Base

# BigInteger PKs on Postgres; plain INTEGER on SQLite so rowid autoincrement works.
_PK = BigInteger().with_variant(Integer, "sqlite")


class User(Base):
    __tablename__ = "users"

    id = Column(_PK, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False, default="CITIZEN")
    phone_number = Column(String(50), nullable=True)
    email_verified = Column(Boolean, nullable=False, default=True)
    active = Column(Boolean, nullable=False, default=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Case(Base):
    __tablename__ = "cases"

    id = Column(_PK, primary_key=True, autoincrement=True)
    title = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)
    status = Column(String(50), nullable=False, default="reported")
    location = Column(String(500), nullable=True)
    reporter_id = Column(BigInteger, ForeignKey("users.id"), nullable=True)
    primary_volunteer_id = Column(BigInteger, ForeignKey("users.id"), nullable=True)
    animal_type = Column(String(100), nullable=True)
    severity = Column(String(50), nullable=False, default="mild")
    payload_json = Column(Text, nullable=True)
    location_label = Column(String(500), nullable=True)
    latitude = Column(Double, nullable=True)
    longitude = Column(Double, nullable=True)
    species = Column(String(100), nullable=True)
    injury_type = Column(String(255), nullable=True)
    probable_condition = Column(Text, nullable=True)
    first_aid_steps = Column(Text, nullable=True)
    estimated_cost_inr = Column(Integer, nullable=True)
    donated_amount_inr = Column(Integer, nullable=False, default=0)
    notes = Column(Text, nullable=True)
    image_url = Column(Text, nullable=True)
    active = Column(Boolean, nullable=False, default=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class Donation(Base):
    __tablename__ = "donations"

    id = Column(_PK, primary_key=True, autoincrement=True)
    case_id = Column(BigInteger, ForeignKey("cases.id"), nullable=False, index=True)
    donor_id = Column(BigInteger, ForeignKey("users.id"), nullable=True)
    donor_name = Column(String(255), nullable=True)
    amount_inr = Column(Integer, nullable=False)
    message = Column(Text, nullable=True)
    currency = Column(String(10), nullable=False, default="INR")
    status = Column(String(50), nullable=False, default="completed")
    payment_reference = Column(String(255), nullable=True)
    payment_provider = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class AdoptionApplication(Base):
    __tablename__ = "adoption_applications"

    id = Column(_PK, primary_key=True, autoincrement=True)
    case_id = Column(BigInteger, ForeignKey("cases.id"), nullable=False, index=True)
    applicant_id = Column(BigInteger, nullable=True)
    applicant_name = Column(String(255), nullable=True)
    contact_email = Column(String(255), nullable=True)
    reason = Column(Text, nullable=True)
    status = Column(String(50), nullable=False, default="pending")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id = Column(_PK, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    token_hash = Column(String(255), unique=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class VerificationToken(Base):
    __tablename__ = "verification_tokens"

    id = Column(_PK, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    type = Column(String(50), nullable=False)  # EMAIL_VERIFICATION | PASSWORD_RESET
    token_hash = Column(String(255), unique=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_by_ip = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(_PK, primary_key=True, autoincrement=True)
    actor_email = Column(String(255), nullable=True)
    event_type = Column(String(100), nullable=False)
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(Text, nullable=True)
    details = Column(Text, nullable=True)
    success = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# ── Domain: locations ────────────────────────────────────────────────────────

class Location(Base):
    __tablename__ = "locations"

    id = Column(_PK, primary_key=True, autoincrement=True)
    label = Column(String(255), nullable=True)
    address_line1 = Column(String(255), nullable=True)
    address_line2 = Column(String(255), nullable=True)
    city = Column(String(120), nullable=True)
    state = Column(String(120), nullable=True)
    postal_code = Column(String(20), nullable=True)
    country = Column(String(120), nullable=False, default="India")
    latitude = Column(Double, nullable=True)
    longitude = Column(Double, nullable=True)
    active = Column(Boolean, nullable=False, default=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# ── Domain: animals ──────────────────────────────────────────────────────────

class Animal(Base):
    __tablename__ = "animals"

    id = Column(_PK, primary_key=True, autoincrement=True)
    name = Column(String(120), nullable=True)
    species = Column(String(50), nullable=False, default="UNKNOWN")
    breed = Column(String(120), nullable=True)
    condition = Column("condition", String(50), nullable=False, default="UNKNOWN")
    color = Column(String(50), nullable=True)
    sex = Column(String(40), nullable=True)
    estimated_age = Column(String(80), nullable=True)
    last_known_location_id = Column(BigInteger, ForeignKey("locations.id"), nullable=True)
    rescue_case_id = Column(BigInteger, ForeignKey("cases.id"), nullable=True)
    active = Column(Boolean, nullable=False, default=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


# ── Domain: NGOs ─────────────────────────────────────────────────────────────

class NGO(Base):
    __tablename__ = "ngos"

    id = Column(_PK, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    registration_number = Column(String(100), unique=True, nullable=False)
    email = Column(String(255), unique=True, nullable=True)
    phone_number = Column(String(30), nullable=True)
    description = Column(Text, nullable=True)
    headquarters_location_id = Column(BigInteger, ForeignKey("locations.id"), nullable=True)
    verified = Column(Boolean, nullable=False, default=False)
    active = Column(Boolean, nullable=False, default=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


# ── Domain: volunteers ───────────────────────────────────────────────────────

ngo_volunteers = Table(
    "ngo_volunteers",
    Base.metadata,
    Column("volunteer_id", BigInteger, ForeignKey("volunteers.id"), primary_key=True),
    Column("ngo_id", BigInteger, ForeignKey("ngos.id"), primary_key=True),
)


class Volunteer(Base):
    __tablename__ = "volunteers"

    id = Column(_PK, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), unique=True, nullable=False, index=True)
    phone_number = Column(String(30), nullable=True)
    status = Column(String(50), nullable=False, default="AVAILABLE")
    skills = Column(String(255), nullable=True)
    service_location_id = Column(BigInteger, ForeignKey("locations.id"), nullable=True)
    active = Column(Boolean, nullable=False, default=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


# ── Domain: veterinarians ────────────────────────────────────────────────────

class Veterinarian(Base):
    __tablename__ = "veterinarians"

    id = Column(_PK, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), unique=True, nullable=False, index=True)
    license_number = Column(String(120), unique=True, nullable=False)
    clinic_name = Column(String(255), nullable=True)
    specialization = Column(String(120), nullable=True)
    email = Column(String(255), nullable=True)
    phone_number = Column(String(30), nullable=True)
    clinic_location_id = Column(BigInteger, ForeignKey("locations.id"), nullable=True)
    active = Column(Boolean, nullable=False, default=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


# ── Domain: treatments ───────────────────────────────────────────────────────

class Treatment(Base):
    __tablename__ = "treatments"

    id = Column(_PK, primary_key=True, autoincrement=True)
    animal_id = Column(BigInteger, ForeignKey("animals.id"), nullable=True, index=True)
    case_id = Column(BigInteger, ForeignKey("cases.id"), nullable=True, index=True)
    veterinarian_id = Column(BigInteger, ForeignKey("veterinarians.id"), nullable=True, index=True)
    status = Column(String(50), nullable=False, default="PLANNED")
    diagnosis = Column(Text, nullable=True)
    procedure_summary = Column(Text, nullable=True)
    medication_plan = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    next_follow_up_at = Column(DateTime(timezone=True), nullable=True)
    cost_amount = Column(Double, nullable=True)
    cost_currency = Column(String(10), nullable=False, default="INR")
    active = Column(Boolean, nullable=False, default=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
