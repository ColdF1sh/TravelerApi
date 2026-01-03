"""
Pydantic schemas for request/response validation.
Uses Decimal for budget fields to properly handle 2 decimal places validation.
"""
from pydantic import BaseModel, Field, field_validator, model_validator, field_serializer
from datetime import date, datetime
from decimal import Decimal
from typing import Optional, Union
from uuid import UUID


# Travel Plan Schemas
class TravelPlanBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    budget: Optional[Union[Decimal, float]] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    is_public: Optional[bool] = Field(default=False)
    
    @field_validator("title", mode="before")
    @classmethod
    def validate_title(cls, v):
        if not isinstance(v, str):
            return v
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be empty")
        if len(v) > 200:
            raise ValueError("Title must be at most 200 characters")
        return v
    
    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            import re
            if not re.match(r'^[A-Z]{3}$', v):
                raise ValueError("Currency must be exactly 3 uppercase letters")
            return v
        return v
    
    @field_validator("budget", mode="before")
    @classmethod
    def validate_budget(cls, v):
        if v is None:
            return None
        # Convert float to Decimal and round to 2 decimal places
        if isinstance(v, float):
            v = Decimal(str(v))
        elif isinstance(v, (int, str)):
            v = Decimal(str(v))
        if isinstance(v, Decimal):
            # Check max 2 decimal places
            if v.as_tuple().exponent < -2:
                raise ValueError("Budget must have at most 2 decimal places")
            return round(v, 2)
        return v
    
    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("End date must be after or equal to start date")
        # Set defaults if not provided
        if self.currency is None:
            self.currency = "USD"
        if self.is_public is None:
            self.is_public = False
        return self


class TravelPlanCreate(TravelPlanBase):
    pass


class TravelPlanUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    budget: Optional[Union[Decimal, float]] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    is_public: Optional[bool] = None
    version: int = Field(..., gt=0)
    
    @field_validator("title")
    @classmethod
    def validate_title(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            if not v or not v.strip():
                raise ValueError("Title cannot be empty")
            return v.strip()
        return v
    
    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            if len(v) != 3:
                raise ValueError("Currency must be exactly 3 letters")
            import re
            if not re.match(r'^[A-Z]{3}$', v.upper()):
                raise ValueError("Currency must be exactly 3 uppercase letters")
            return v.upper()
        return v
    
    @field_validator("budget")
    @classmethod
    def validate_budget(cls, v: Optional[Decimal]) -> Optional[Decimal]:
        if v is not None:
            return round(v, 2)
        return v
    
    @model_validator(mode="after")
    def validate_dates(self):
        start = self.start_date
        end = self.end_date
        if start and end and end < start:
            raise ValueError("End date must be after or equal to start date")
        return self


class TravelPlanResponse(TravelPlanBase):
    id: UUID
    version: int
    created_at: datetime
    updated_at: datetime
    locations: list["LocationResponse"] = []
    
    @field_serializer('id')
    def serialize_id(self, value: UUID) -> str:
        return str(value)
    
    @field_serializer('budget')
    def serialize_budget(self, value: Optional[Decimal]) -> Optional[float]:
        if value is not None:
            return float(value)
        return None
    
    class Config:
        from_attributes = True


# Location Schemas
class LocationBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    address: Optional[str] = None
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    arrival_date: Optional[datetime] = None
    departure_date: Optional[datetime] = None
    budget: Optional[Union[Decimal, float]] = Field(None, ge=0)
    notes: Optional[str] = None
    
    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Name cannot be empty")
        return v.strip()
    
    @field_validator("budget", mode="before")
    @classmethod
    def validate_budget(cls, v):
        if v is None:
            return None
        # Convert float to Decimal and round to 2 decimal places
        if isinstance(v, float):
            v = Decimal(str(v))
        elif isinstance(v, (int, str)):
            v = Decimal(str(v))
        if isinstance(v, Decimal):
            # Check >= 0
            if v < 0:
                raise ValueError("Budget must be >= 0")
            # Check max 2 decimal places
            if v.as_tuple().exponent < -2:
                raise ValueError("Budget must have at most 2 decimal places")
            return round(v, 2)
        return v
    
    @model_validator(mode="after")
    def validate_dates(self):
        if self.arrival_date and self.departure_date and self.departure_date < self.arrival_date:
            raise ValueError("Departure date must be after or equal to arrival date")
        return self


class LocationCreate(LocationBase):
    pass


class LocationUpdate(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    visit_order: Optional[int] = None
    arrival_date: Optional[datetime] = None
    departure_date: Optional[datetime] = None
    budget: Optional[Union[Decimal, float]] = None
    notes: Optional[str] = None
    
    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("Name cannot be empty")
            if len(v) > 200:
                raise ValueError("Name must be at most 200 characters")
            return v
        return v
    
    @field_validator("latitude")
    @classmethod
    def validate_latitude(cls, v: Optional[float]) -> Optional[float]:
        if v is not None:
            if v < -90 or v > 90:
                raise ValueError("Latitude must be between -90 and 90")
        return v
    
    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, v: Optional[float]) -> Optional[float]:
        if v is not None:
            if v < -180 or v > 180:
                raise ValueError("Longitude must be between -180 and 180")
        return v
    
    @field_validator("budget", mode="before")
    @classmethod
    def validate_budget(cls, v):
        if v is None:
            return None
        # Convert float to Decimal and round to 2 decimal places
        if isinstance(v, float):
            v = Decimal(str(v))
        elif isinstance(v, (int, str)):
            v = Decimal(str(v))
        if isinstance(v, Decimal):
            # Check >= 0
            if v < 0:
                raise ValueError("Budget must be >= 0")
            # Check max 2 decimal places
            if v.as_tuple().exponent < -2:
                raise ValueError("Budget must have at most 2 decimal places")
            return round(v, 2)
        return v
    
    @model_validator(mode="after")
    def validate_dates(self):
        # Only validate if both dates are provided
        if self.arrival_date is not None and self.departure_date is not None:
            if self.departure_date < self.arrival_date:
                raise ValueError("Departure date must be after or equal to arrival date")
        return self


class LocationResponse(LocationBase):
    id: UUID
    travel_plan_id: UUID
    visit_order: Optional[int]
    version: int
    created_at: datetime
    updated_at: datetime
    
    @field_serializer('id', 'travel_plan_id')
    def serialize_uuid(self, value: UUID) -> str:
        return str(value)
    
    @field_serializer('budget')
    def serialize_budget(self, value: Optional[Decimal]) -> Optional[float]:
        if value is not None:
            return float(value)
        return None
    
    class Config:
        from_attributes = True


# Update forward references
TravelPlanResponse.model_rebuild()
