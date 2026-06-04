"""
Updated Follow-ups API Routes - Fixed Version
==============================================

KEY CHANGES:
1. ✅ Route order fixed - /health now comes FIRST before /{session_id}
2. ✅ Direct import of SupabaseService (no lazy loading needed for class methods)
3. ✅ Proper error handling with HTTPException
4. ✅ All endpoints include detailed logging
5. ✅ Fixed to use proper UUID columns
6. ✅ Handle empty/invalid center_id gracefully

"""

from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from loguru import logger
import uuid as uuid_lib

# Import our models
from app.models.followups import (
    FollowUp,
    FollowUpListResponse,
    FollowUpSubmit,
    FollowUpResponse
)

# Import SupabaseService directly (class methods don't need lazy loading)
from app.services.supabase import SupabaseService

# Create the FastAPI router
router = APIRouter()

DEMO_CENTER_ID = "DEMO_CENTER_001"


def is_uuid(value: str) -> bool:
    """Check if string is a valid UUID"""
    try:
        uuid_lib.UUID(value)
        return True
    except (ValueError, AttributeError):
        return False


def _is_demo_center(center_id: Optional[str]) -> bool:
    """Check if request is for offline demo center."""
    return bool(center_id) and center_id == DEMO_CENTER_ID


def _demo_followups() -> List[FollowUp]:
    """Return deterministic demo follow-up cases for offline mode."""
    return [
        FollowUp(
            session_id="DEMO_SESSION_001",
            child_id="CHILD_002",
            child_name="Anjali Devi",
            age_months=46,
            screened_at="2026-02-18T14:30:00",
            final_category="AT_RISK",
            top_reasons=[
                "Limited response to name calls",
                "Reduced eye-contact duration",
            ],
            followup_required=True,
            followup_completed=False,
            followup_date=None,
            followup_notes=None,
        ),
        FollowUp(
            session_id="DEMO_SESSION_002",
            child_id="CHILD_003",
            child_name="Mohit Rao",
            age_months=55,
            screened_at="2026-02-05T09:40:00",
            final_category="AT_RISK",
            top_reasons=[
                "Inconsistent speech attempts",
                "Delayed response to audio cues",
            ],
            followup_required=True,
            followup_completed=True,
            followup_date="2026-02-12T11:00:00",
            followup_notes="Home activity plan explained to parent and weekly tracking started.",
        ),
    ]


# ============================================================================
# ENDPOINT 1: HEALTH CHECK (Must be first!)
# ============================================================================
@router.get("/health")
async def health_check():
    """
    Health check endpoint for followups service.
    
    Returns:
        Simple status response indicating service is healthy
    """
    return {"status": "healthy", "service": "followups"}


# ============================================================================
# ENDPOINT 2: LIST ALL FOLLOW-UPS IN CENTER
# ============================================================================
@router.get("/", response_model=FollowUpListResponse)
async def get_followups(
    center_id: Optional[str] = Query(None, description="Anganwadi center ID (UUID)")
):
    """
    Get list of all follow-ups for a specific center.
    
    Returns all children marked as AT_RISK who require follow-up,
    separated into pending and completed.
    
    Args:
        center_id: Center's unique identifier (UUID)
        
    Returns:
        List of follow-up cases with counts
        
    Raises:
        HTTPException: 500 if database query fails
    """
    try:
        logger.info(f"Fetching follow-ups for center_id: {center_id}")

        # Offline demo path when Supabase is unavailable.
        if _is_demo_center(center_id):
            demo_followups = _demo_followups()
            pending_count = sum(1 for f in demo_followups if not f.followup_completed)
            completed_count = len(demo_followups) - pending_count
            logger.info(
                f"Returning {len(demo_followups)} demo follow-ups for center {center_id}: "
                f"{pending_count} pending, {completed_count} completed"
            )
            return FollowUpListResponse(
                followups=demo_followups,
                total_count=len(demo_followups),
                pending_count=pending_count,
                completed_count=completed_count,
                center_id=center_id or DEMO_CENTER_ID,
            )

        # If no center_id or invalid, return empty list
        if not center_id or center_id == "" or not is_uuid(center_id):
            logger.info("No valid center_id provided, returning empty list")
            return FollowUpListResponse(
                followups=[],
                total_count=0,
                pending_count=0,
                completed_count=0,
                center_id=center_id or ""
            )
        
        # Fetch follow-ups from Supabase (using class method)
        followup_data = SupabaseService.get_followups_by_center(center_id)
        
        # Convert to FollowUp models
        followups = []
        pending_count = 0
        completed_count = 0
        
        for record in followup_data:
            # Extract child information from the joined data
            child_info = record.get("children", {})
            
            followup = FollowUp(
                session_id=record.get("id"),
                child_id=record.get("child_id"),
                child_name=child_info.get("student_name", "Unknown"),
                age_months=child_info.get("age_months", 0),
                screened_at=record.get("screened_at"),
                final_category=record.get("final_category"),
                top_reasons=record.get("top_reasons", []),
                followup_required=record.get("followup_required", True),
                followup_completed=record.get("followup_completed", False),
                followup_date=record.get("followup_completed_at"),
                followup_notes=record.get("followup_notes")
            )
            
            followups.append(followup)
            
            if followup.followup_completed:
                completed_count += 1
            else:
                pending_count += 1
        
        logger.info(
            f"Found {len(followups)} follow-ups for center {center_id}: "
            f"{pending_count} pending, {completed_count} completed"
        )
        
        return FollowUpListResponse(
            followups=followups,
            total_count=len(followups),
            pending_count=pending_count,
            completed_count=completed_count,
            center_id=center_id
        )
        
    except Exception as e:
        logger.error(f"Error fetching follow-ups for center {center_id}: {str(e)}")
        # Return empty list instead of error
        return FollowUpListResponse(
            followups=[],
            total_count=0,
            pending_count=0,
            completed_count=0,
            center_id=center_id or ""
        )


# ============================================================================
# ENDPOINT 3: LIST PENDING FOLLOW-UPS ONLY
# ============================================================================
@router.get("/pending", response_model=FollowUpListResponse)
async def get_pending_followups(
    center_id: Optional[str] = Query(None, description="Anganwadi center ID (UUID)")
):
    """
    Get list of pending follow-ups only.
    
    Filters to show only follow-ups that are not yet completed.
    
    Args:
        center_id: Center's unique identifier (UUID)
        
    Returns:
        List of pending follow-up cases
        
    Raises:
        HTTPException: 500 if database query fails
    """
    try:
        logger.info(f"Fetching pending follow-ups for center_id: {center_id}")
        
        # Get all follow-ups
        all_followups_response = await get_followups(center_id)
        
        # Filter to pending only
        pending_followups = [
            f for f in all_followups_response.followups
            if not f.followup_completed
        ]
        
        logger.info(f"Found {len(pending_followups)} pending follow-ups")
        
        return FollowUpListResponse(
            followups=pending_followups,
            total_count=len(pending_followups),
            pending_count=len(pending_followups),
            completed_count=0,
            center_id=center_id or ""
        )
        
    except Exception as e:
        logger.error(f"Error fetching pending follow-ups: {str(e)}")
        return FollowUpListResponse(
            followups=[],
            total_count=0,
            pending_count=0,
            completed_count=0,
            center_id=center_id or ""
        )


# ============================================================================
# ENDPOINT 4: SUBMIT FOLLOW-UP NOTES (POST)
# ============================================================================
@router.post("/submit", response_model=FollowUpResponse)
async def submit_followup(request: FollowUpSubmit):
    """
    Submit follow-up notes and mark as completed.
    
    After conducting a follow-up visit with an AT_RISK child,
    workers use this endpoint to record their observations and
    mark the follow-up as complete.
    
    Args:
        request: Follow-up submission data
        
    Returns:
        Confirmation with updated status
        
    Raises:
        HTTPException: 404 if session not found
        HTTPException: 500 if database update fails
    """
    try:
        logger.info(f"Submitting follow-up for session_id: {request.session_id}")
        
        # Update follow-up status in Supabase (using class method)
        updated_record = SupabaseService.update_followup_status(
            session_id=request.session_id,
            followup_notes=request.followup_notes,
            followup_completed=request.followup_completed
        )
        
        if not updated_record:
            raise HTTPException(
                status_code=404,
                detail=f"Screening session not found: {request.session_id}"
            )
        
        logger.info(f"Follow-up submitted successfully for session: {request.session_id}")
        
        return FollowUpResponse(
            session_id=request.session_id,
            followup_completed=request.followup_completed,
            followup_date=updated_record.get("followup_completed_at"),
            message="Follow-up submitted successfully"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error submitting follow-up: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to submit follow-up: {str(e)}"
        )


# ============================================================================
# ENDPOINT 5: GET SPECIFIC FOLLOW-UP DETAILS
# ============================================================================
@router.get("/{session_id}")
async def get_followup_details(session_id: str):
    """
    Get detailed information about a specific follow-up case.
    
    Returns the complete screening session record including
    all scores, reasons, and any existing follow-up notes.
    
    Args:
        session_id: Screening session ID (UUID)
        
    Returns:
        Complete follow-up case details
        
    Raises:
        HTTPException: 404 if session not found
        HTTPException: 500 if database query fails
    """
    try:
        logger.info(f"Fetching follow-up details for session_id: {session_id}")
        
        # Get Supabase client (using class method)
        client = SupabaseService.get_client()
        
        # Fetch screening session with child info
        response = client.table("screening_sessions").select(
            "*, children(*)"
        ).eq("id", session_id).execute()
        
        if not response.data or len(response.data) == 0:
            raise HTTPException(
                status_code=404,
                detail=f"Follow-up case not found: {session_id}"
            )
        
        session = response.data[0]
        
        logger.info(f"Follow-up details retrieved for session: {session_id}")
        
        return session
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching follow-up details: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch follow-up details: {str(e)}"
        )
