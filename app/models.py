"""
SQLAlchemy 2.0 ORM models for TravelerAPI.
Defines TravelPlan and Location models with proper relationships, constraints, and optimistic locking.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import (
    String, Integer, ForeignKey, UniqueConstraint, Text,
    Boolean, Date, Numeric, DateTime, CheckConstraint, Float
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db import Base


class TravelPlan(Base):
    __tablename__ = "travel_plans"
    
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    locations: Mapped[list["Location"]] = relationship(
        "Location",
        back_populates="travel_plan",
        cascade="all, delete-orphan",
        order_by="Location.visit_order"
    )
    
    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(title)) > 0", name="check_title_not_empty"),
        CheckConstraint("end_date IS NULL OR start_date IS NULL OR end_date >= start_date", name="check_dates"),
        CheckConstraint("budget IS NULL OR budget >= 0", name="check_budget"),
        CheckConstraint("currency IS NULL OR LENGTH(currency) = 3", name="check_currency_length"),
    )


class Location(Base):
    __tablename__ = "locations"
    
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    travel_plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("travel_plans.id", ondelete="CASCADE"),
        nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    visit_order: Mapped[int] = mapped_column(Integer, nullable=False)
    arrival_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    departure_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    travel_plan: Mapped["TravelPlan"] = relationship("TravelPlan", back_populates="locations")
    
    __table_args__ = (
        UniqueConstraint("travel_plan_id", "visit_order", name="unique_plan_order"),
        CheckConstraint("LENGTH(TRIM(name)) > 0", name="check_name_not_empty"),
        CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="check_coordinates_lat"),
        CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="check_coordinates_lng"),
        CheckConstraint("departure_date IS NULL OR arrival_date IS NULL OR departure_date >= arrival_date", name="check_location_dates"),
        CheckConstraint("budget IS NULL OR budget >= 0", name="check_location_budget"),
        CheckConstraint("visit_order > 0", name="check_visit_order_positive"),
    )
