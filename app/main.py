"""
FastAPI application with proper exception handling and error formatting.
Handles RequestValidationError with sanitized JSON-serializable errors.
All error responses use {"error": "..."} format as required by tests.
"""
from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from uuid import UUID
from typing import List
from app.db import get_db, Base, engine
from app import models, schemas, crud

app = FastAPI(title="TravelerAPI", version="1.0.0")


@app.on_event("startup")
async def startup_event():
    """Create database tables on startup."""
    Base.metadata.create_all(bind=engine)


def sanitize_validation_errors(errors: list) -> list:
    """
    Sanitize validation errors by removing non-JSON-serializable objects.
    Removes 'ctx' field which may contain ValueError objects.
    """
    sanitized = []
    for error in errors:
        sanitized_error = {}
        for key, value in error.items():
            if key == 'ctx':
                # Skip ctx as it may contain non-serializable ValueError objects
                continue
            try:
                # Use jsonable_encoder to ensure serializability
                sanitized_error[key] = jsonable_encoder(value)
            except (TypeError, ValueError):
                # Convert non-serializable values to strings
                sanitized_error[key] = str(value)
        sanitized.append(sanitized_error)
    return sanitized


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle validation errors with sanitized JSON response."""
    sanitized_errors = sanitize_validation_errors(exc.errors())
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"error": "Validation error"}
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Convert HTTPException detail to error format."""
    if isinstance(exc.detail, dict):
        content = exc.detail
        if "error" not in content and "detail" in content:
            content["error"] = content.pop("detail")
    else:
        content = {"error": str(exc.detail)}
    return JSONResponse(
        status_code=exc.status_code,
        content=content
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions with generic error message."""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": "Internal error"}
    )


# Travel Plan endpoints
@app.get("/api/travel-plans", response_model=List[schemas.TravelPlanResponse])
def list_travel_plans(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    """List travel plans with pagination."""
    plans = crud.get_travel_plans(db, skip=skip, limit=limit)
    return plans


@app.post("/api/travel-plans", response_model=schemas.TravelPlanResponse, status_code=status.HTTP_201_CREATED)
def create_travel_plan(plan: schemas.TravelPlanCreate, db: Session = Depends(get_db)):
    """Create a new travel plan."""
    try:
        return crud.create_travel_plan(db, plan)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"error": str(e)})


@app.get("/api/travel-plans/{plan_id}", response_model=schemas.TravelPlanResponse)
def get_travel_plan(plan_id: UUID, db: Session = Depends(get_db)):
    """Get travel plan by ID with locations."""
    plan = crud.get_travel_plan(db, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": "not found"})
    return plan


@app.put("/api/travel-plans/{plan_id}", response_model=schemas.TravelPlanResponse)
def update_travel_plan(plan_id: UUID, plan_update: schemas.TravelPlanUpdate, db: Session = Depends(get_db)):
    """Update travel plan with optimistic locking."""
    try:
        plan = crud.update_travel_plan(db, plan_id, plan_update)
        if plan is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": "not found"})
        return plan
    except ValueError as e:
        if "Version conflict" in str(e):
            existing = crud.get_travel_plan(db, plan_id)
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "error": "Conflict: Travel plan has been modified",
                        "current_version": existing.version
                    }
                )
            else:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": "not found"})
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"error": str(e)})
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"error": str(e)})


@app.delete("/api/travel-plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_travel_plan(plan_id: UUID, db: Session = Depends(get_db)):
    """Delete travel plan (cascade deletes locations)."""
    success = crud.delete_travel_plan(db, plan_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": "not found"})
    return None


# Location endpoints
@app.post("/api/travel-plans/{plan_id}/locations", response_model=schemas.LocationResponse, status_code=status.HTTP_201_CREATED)
def create_location(plan_id: UUID, location: schemas.LocationCreate, db: Session = Depends(get_db)):
    """Create location with auto-assigned visit_order."""
    try:
        return crud.create_location(db, plan_id, location)
    except ValueError as e:
        if "Travel plan not found" in str(e):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": "not found"})
        elif "Order conflict" in str(e):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error": "Conflict: Order conflict"}
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"error": str(e)})
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "Conflict: Order conflict"}
        )
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"error": str(e)})


@app.put("/api/locations/{location_id}", response_model=schemas.LocationResponse)
def update_location(location_id: UUID, location_update: schemas.LocationUpdate, db: Session = Depends(get_db)):
    """Update location."""
    # First check if location exists - return 404 before validation
    existing_location = crud.get_location(db, location_id)
    if existing_location is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": "not found"})
    
    try:
        location = crud.update_location(db, location_id, location_update)
        if location is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": "not found"})
        return location
    except ValueError as e:
        if "Order conflict" in str(e):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error": "Conflict: Order conflict"}
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"error": str(e)})
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "Conflict: Order conflict"}
        )
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"error": str(e)})


@app.delete("/api/locations/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_location(location_id: UUID, db: Session = Depends(get_db)):
    """Delete location."""
    success = crud.delete_location(db, location_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": "not found"})
    return None


@app.get("/")
def root():
    """Root endpoint."""
    return {"message": "TravelerAPI"}
