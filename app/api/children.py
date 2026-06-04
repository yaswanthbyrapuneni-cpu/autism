"""
Children API Routes - Complete with CREATE endpoint
"""

from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from loguru import logger
import uuid as uuid_lib
from datetime import datetime, date, timedelta

from app.models.children import (
    Child, ChildCreate, ChildCreatedResponse, ChildListResponse, ChildDetailResponse
)
from app.services.supabase import SupabaseService

router = APIRouter()
DEMO_CENTER_ID = "DEMO_CENTER_001"
DEMO_CHILDREN_RUNTIME: List[dict] = []


def is_uuid(value: str) -> bool:
    try:
        uuid_lib.UUID(value)
        return True
    except (ValueError, AttributeError):
        return False


def _is_demo_center(center_id: Optional[str]) -> bool:
    return bool(center_id) and center_id == DEMO_CENTER_ID


def _demo_children(include_last_screening: bool) -> List[Child]:
    base_children = [
        {"student_id": "CHILD_001", "student_name": "Ravi Kumar", "age_months": 38, "gender": "M",
         "center_id": DEMO_CENTER_ID, "parent_name": "Sita Kumari", "parent_contact": "9876543210"},
        {"student_id": "CHILD_002", "student_name": "Anjali Devi", "age_months": 46, "gender": "F",
         "center_id": DEMO_CENTER_ID, "parent_name": "Ramesh Kumar", "parent_contact": "9876501234"},
        {"student_id": "CHILD_003", "student_name": "Mohit Rao", "age_months": 55, "gender": "M",
         "center_id": DEMO_CENTER_ID, "parent_name": "Sunita Rao", "parent_contact": "9123456789"},
    ]
    if include_last_screening:
        base_children[0].update({"last_screening_date": "2026-02-21T10:15:00", "last_risk_level": "LOW_RISK", "last_score": 82})
        base_children[1].update({"last_screening_date": "2026-02-18T14:30:00", "last_risk_level": "AT_RISK", "last_score": 41})
    runtime_children = [dict(c) for c in DEMO_CHILDREN_RUNTIME]
    return [Child(**c) for c in (base_children + runtime_children)]


def generate_student_id(center_id: str) -> str:
    try:
        existing = SupabaseService.get_children_by_center(center_id)
        next_number = len(existing) + 1
        return f"CHILD_{next_number:03d}"
    except Exception as e:
        logger.error(f"Error generating student ID: {e}")
        import time
        return f"CHILD_{int(time.time()) % 10000:04d}"


@router.get("/health")
async def health_check():
    return {"status": "healthy", "service": "children"}


@router.post("/", response_model=ChildCreatedResponse, status_code=201)
async def create_child(child_data: ChildCreate):
    try:
        logger.info(f"Creating new child: {child_data.full_name} in center: {child_data.center_id}")

        if _is_demo_center(child_data.center_id):
            demo_existing = [
                c for c in _demo_children(include_last_screening=False)
                if c.student_name.strip().lower() == child_data.full_name.strip().lower()
                and (c.parent_contact or "") == child_data.parent_phone
            ]
            if demo_existing:
                raise HTTPException(status_code=409, detail="A child with this name and parent phone already exists.")

            student_id = f"CHILD_{len(_demo_children(include_last_screening=False)) + 1:03d}"
            created_at = datetime.utcnow().isoformat()

            DEMO_CHILDREN_RUNTIME.append({
                "student_id": student_id,
                "student_name": child_data.full_name,
                "age_months": child_data.age_months,
                "gender": child_data.gender,
                "center_id": DEMO_CENTER_ID,
                "parent_name": child_data.parent_name,
                "parent_contact": child_data.parent_phone,
            })

            logger.info(f"Demo child created successfully: {student_id}")
            return ChildCreatedResponse(
                id=str(uuid_lib.uuid4()),
                student_id=student_id,
                full_name=child_data.full_name,
                age_months=child_data.age_months,
                gender=child_data.gender,
                center_id=DEMO_CENTER_ID,
                created_at=created_at,
                message="Child registered successfully (demo mode)",
            )

        if not is_uuid(child_data.center_id):
            raise HTTPException(status_code=400, detail="Invalid center_id format. Must be a valid UUID.")

        student_id = generate_student_id(child_data.center_id)
        logger.info(f"Generated student_id: {student_id}")

        # Duplicate check — DB column is 'name' not 'student_name'
        existing = SupabaseService.supabase.table("children").select("id").eq(
            "center_id", child_data.center_id
        ).eq("name", child_data.full_name).eq("parent_phone", child_data.parent_phone).execute()

        if existing.data and len(existing.data) > 0:
            logger.warning(f"Child already exists: {child_data.full_name}")
            raise HTTPException(status_code=409, detail="A child with this name and parent phone already exists.")

        # Approximate date_of_birth from age_months
        dob = (date.today() - timedelta(days=child_data.age_months * 30)).isoformat()

        child_record = {
            "id":            str(uuid_lib.uuid4()),
            "student_id":    student_id,
            "name":          child_data.full_name,   # DB column is 'name'
            "date_of_birth": dob,
            "age_months":    child_data.age_months,
            "gender":        child_data.gender,
            "parent_name":   child_data.parent_name,
            "parent_phone":  child_data.parent_phone,
            "address":       child_data.address,
            "center_id":     child_data.center_id,
            "created_at":    datetime.utcnow().isoformat(),
        }

        result = SupabaseService.supabase.table("children").insert(child_record).execute()

        if not result.data or len(result.data) == 0:
            raise HTTPException(status_code=500, detail="Failed to create child record in database")

        created = result.data[0]
        logger.info(f"Child created successfully: {student_id} (UUID: {created['id']})")

        return ChildCreatedResponse(
            id=created["id"],
            student_id=created["student_id"],
            full_name=created["name"],          # map 'name' back to 'full_name' for response
            age_months=created["age_months"],
            gender=created["gender"],
            center_id=str(created["center_id"]),
            created_at=created["created_at"],
            message="Child registered successfully",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating child: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to create child: {str(e)}")


@router.get("/", response_model=ChildListResponse)
async def get_children(
    center_id: Optional[str] = Query(None),
    include_last_screening: bool = Query(False)
):
    try:
        logger.info(f"Fetching children for center_id: {center_id}")

        if _is_demo_center(center_id):
            demo_children = _demo_children(include_last_screening)
            logger.info(f"Returning {len(demo_children)} demo children for center: {center_id}")
            return ChildListResponse(children=demo_children, total_count=len(demo_children), center_id=center_id or DEMO_CENTER_ID)

        if not center_id or not is_uuid(center_id):
            return ChildListResponse(children=[], total_count=0, center_id=center_id or "")

        if include_last_screening:
            children_data = SupabaseService.get_children_by_center_with_last_screening(center_id)
        else:
            children_data = SupabaseService.get_children_by_center(center_id)

        # DB returns 'name'; Child model expects 'student_name' — map it
        mapped = []
        for c in children_data:
            c_mapped = dict(c)
            if "name" in c_mapped and "student_name" not in c_mapped:
                c_mapped["student_name"] = c_mapped.pop("name")
            mapped.append(Child(**c_mapped))

        logger.info(f"Found {len(mapped)} children in center: {center_id}")
        return ChildListResponse(children=mapped, total_count=len(mapped), center_id=center_id)

    except Exception as e:
        logger.error(f"Error fetching children for center {center_id}: {str(e)}")
        return ChildListResponse(children=[], total_count=0, center_id=center_id or "")


@router.get("/{child_id}", response_model=ChildDetailResponse)
async def get_child_detail(child_id: str):
    try:
        logger.info(f"Fetching child details for: {child_id}")

        child_data = SupabaseService.get_child_by_id(child_id) if is_uuid(child_id) else SupabaseService.get_child_by_student_id(child_id)

        if not child_data:
            raise HTTPException(status_code=404, detail=f"Child not found: {child_id}")

        # Map 'name' → 'student_name' for model
        student_name = child_data.get("student_name") or child_data.get("name", "")
        screening_history = SupabaseService.get_screening_results(child_data["id"])

        return ChildDetailResponse(
            student_id=child_data["student_id"],
            student_name=student_name,
            age_months=child_data["age_months"],
            gender=child_data["gender"],
            center_id=str(child_data["center_id"]),
            parent_name=child_data.get("parent_name"),
            parent_contact=child_data.get("parent_phone"),
            total_screenings=len(screening_history),
            latest_category=screening_history[0].get("final_category") if screening_history else None,
            last_screened_at=screening_history[0].get("screened_at") if screening_history else None,
            followup_required=screening_history[0].get("final_category") == "AT_RISK" if screening_history else False,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching child {child_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch child details: {str(e)}")


@router.get("/{child_id}/screening-history")
async def get_screening_history(child_id: str):
    try:
        logger.info(f"Fetching screening history for child: {child_id}")

        child_data = SupabaseService.get_child_by_id(child_id) if is_uuid(child_id) else SupabaseService.get_child_by_student_id(child_id)

        if not child_data:
            raise HTTPException(status_code=404, detail=f"Child not found: {child_id}")

        screenings = SupabaseService.get_screening_results(child_data["id"])
        return {"child_id": child_data["id"], "student_id": child_data["student_id"],
                "screenings": screenings, "total_count": len(screenings)}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching screening history for {child_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch screening history: {str(e)}")
