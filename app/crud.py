"""
CRUD operations with optimistic locking and proper transaction handling.
Location auto-ordering uses SELECT FOR UPDATE to ensure sequential ordering.
"""
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from uuid import UUID
from typing import Optional, List
from decimal import Decimal
from app.models import TravelPlan, Location
from app.schemas import TravelPlanCreate, TravelPlanUpdate, LocationCreate, LocationUpdate


# Travel Plan CRUD
def get_travel_plan(db: Session, plan_id: UUID) -> Optional[TravelPlan]:
    """Get travel plan with locations loaded."""
    return db.query(TravelPlan).options(joinedload(TravelPlan.locations)).filter(TravelPlan.id == plan_id).first()


def get_travel_plans(db: Session, skip: int = 0, limit: int = 100) -> List[TravelPlan]:
    """Get list of travel plans."""
    return db.query(TravelPlan).offset(skip).limit(limit).all()


def create_travel_plan(db: Session, plan: TravelPlanCreate) -> TravelPlan:
    """Create a new travel plan."""
    plan_data = plan.model_dump()
    # Convert Decimal to proper type for database
    if 'budget' in plan_data and plan_data['budget'] is not None:
        plan_data['budget'] = Decimal(str(plan_data['budget']))
    # Remove version if present (should be set by model default)
    plan_data.pop('version', None)
    db_plan = TravelPlan(**plan_data)
    db.add(db_plan)
    db.commit()
    # Refresh and load locations relationship
    db.refresh(db_plan)
    # Ensure locations is loaded (will be empty array for new plan)
    _ = db_plan.locations  # Trigger lazy load
    return db_plan


def update_travel_plan(db: Session, plan_id: UUID, plan_update: TravelPlanUpdate) -> Optional[TravelPlan]:
    """
    Update travel plan with optimistic locking.
    Returns None if not found, raises ValueError("Version conflict") if version mismatch.
    """
    update_data = plan_update.model_dump(exclude={"version"}, exclude_none=True)
    new_version = plan_update.version + 1
    
    # Convert Decimal for budget
    if 'budget' in update_data and update_data['budget'] is not None:
        update_data['budget'] = Decimal(str(update_data['budget']))
    
    result = db.query(TravelPlan).filter(
        TravelPlan.id == plan_id,
        TravelPlan.version == plan_update.version
    ).update(
        {**update_data, "version": new_version},
        synchronize_session=False
    )
    
    if result == 0:
        # Either not found or version mismatch
        existing = db.query(TravelPlan).filter(TravelPlan.id == plan_id).first()
        if existing is None:
            return None  # Not found
        else:
            raise ValueError("Version conflict")  # Version mismatch
    
    db.commit()
    db_plan = db.query(TravelPlan).options(joinedload(TravelPlan.locations)).filter(TravelPlan.id == plan_id).first()
    return db_plan


def delete_travel_plan(db: Session, plan_id: UUID) -> bool:
    """Delete travel plan (cascade deletes locations)."""
    result = db.query(TravelPlan).filter(TravelPlan.id == plan_id).delete()
    db.commit()
    return result > 0


# Location CRUD
def get_location(db: Session, location_id: UUID) -> Optional[Location]:
    """Get location by ID."""
    return db.query(Location).filter(Location.id == location_id).first()


def create_location(db: Session, plan_id: UUID, location: LocationCreate) -> Location:
    """
    Create location with auto-assigned visit_order.
    Uses SELECT FOR UPDATE to lock parent plan and ensure sequential ordering.
    """
    # Lock the parent travel_plan row to prevent concurrent inserts
    plan = db.query(TravelPlan).with_for_update().filter(TravelPlan.id == plan_id).first()
    if plan is None:
        raise ValueError("Travel plan not found")
    
    # Calculate next order within the locked transaction
    max_order_result = db.query(func.max(Location.visit_order)).filter(
        Location.travel_plan_id == plan_id
    ).scalar()
    
    next_order = (max_order_result or 0) + 1
    
    # Create location
    location_data = location.model_dump()
    # Ensure visit_order and travel_plan_id are NOT in the data (they come from path/auto-assignment)
    location_data.pop('visit_order', None)
    location_data.pop('travel_plan_id', None)
    
    # Convert Decimal for budget
    if 'budget' in location_data and location_data['budget'] is not None:
        location_data['budget'] = Decimal(str(location_data['budget']))
    # latitude and longitude are already float, no conversion needed
    
    db_location = Location(
        travel_plan_id=plan_id,
        visit_order=next_order,
        **location_data
    )
    db.add(db_location)
    
    try:
        db.commit()
        db.refresh(db_location)
        return db_location
    except IntegrityError as e:
        db.rollback()
        # Retry once with recalculated order
        max_order_result = db.query(func.max(Location.visit_order)).filter(
            Location.travel_plan_id == plan_id
        ).with_for_update().scalar()
        next_order = (max_order_result or 0) + 1
        
        db_location.visit_order = next_order
        db.add(db_location)
        try:
            db.commit()
            db.refresh(db_location)
            return db_location
        except IntegrityError:
            db.rollback()
            raise ValueError("Order conflict")


def update_location(db: Session, location_id: UUID, location_update: LocationUpdate) -> Optional[Location]:
    """
    Update location (partial update allowed, no optimistic locking required).
    Returns None if not found.
    """
    update_data = location_update.model_dump(exclude_none=True)
    
    # Convert Decimal for budget
    if 'budget' in update_data and update_data['budget'] is not None:
        update_data['budget'] = Decimal(str(update_data['budget']))
    
    # Check if visit_order is being updated and might cause conflict
    if "visit_order" in update_data and update_data["visit_order"] is not None:
        # Check for existing location with same order in same plan
        existing_location = db.query(Location).filter(Location.id == location_id).first()
        if existing_location:
            conflicting = db.query(Location).filter(
                Location.travel_plan_id == existing_location.travel_plan_id,
                Location.visit_order == update_data["visit_order"],
                Location.id != location_id
            ).first()
            if conflicting:
                raise ValueError("Order conflict")
    
    # Simple update without version check
    result = db.query(Location).filter(
        Location.id == location_id
    ).update(
        update_data,
        synchronize_session=False
    )
    
    if result == 0:
        return None  # Not found
    
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValueError("Order conflict")
    
    db_location = db.query(Location).filter(Location.id == location_id).first()
    return db_location


def delete_location(db: Session, location_id: UUID) -> bool:
    """Delete location."""
    result = db.query(Location).filter(Location.id == location_id).delete()
    db.commit()
    return result > 0
