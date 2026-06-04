"""
Users API Routes
================
Updated to use the `users` table (new schema).
Users table columns: id (uuid), email, role, name, phone, center_id (uuid), created_at
"""

import socket
from fastapi import APIRouter, HTTPException
from typing import Optional
from loguru import logger
from datetime import datetime

from app.models.users import UserLogin, UserLoginResponse, WorkerProfile
from app.services.supabase import SupabaseService

router = APIRouter()


def _is_network_error(exc: Exception) -> bool:
    network_markers = (
        "getaddrinfo failed",
        "name or service not known",
        "temporary failure in name resolution",
        "failed to resolve",
        "connection refused",
        "network is unreachable",
        "timed out",
    )
    current: Optional[BaseException] = exc
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        if isinstance(current, (socket.gaierror, TimeoutError, ConnectionError, OSError)):
            return True
        text = str(current).lower()
        if any(marker in text for marker in network_markers):
            return True
        current = current.__cause__ or current.__context__
    return False


def _build_demo_login_response(phone: str, mode_label: str = "Demo Mode") -> UserLoginResponse:
    return UserLoginResponse(
        success=True,
        message=f"Login successful ({mode_label})",
        worker_id=f"DEMO_WORKER_{phone[-4:]}",
        worker_name="Anganwadi Worker",
        center_id="DEMO_CENTER_001",
        center_name="AWC Demo Center",
    )


# ============================================================================
# HEALTH CHECK
# ============================================================================
@router.get("/health")
async def health_check():
    return {"status": "healthy", "service": "users"}


# ============================================================================
# LOGIN
# ============================================================================
@router.post("/login", response_model=UserLoginResponse)
async def login(credentials: UserLogin):
    """
    Authenticate user by phone number.
    Queries the `users` table (new schema).
    """
    try:
        logger.info(f"Login attempt for phone: {credentials.phone}")

        user = SupabaseService.get_user_by_phone(credentials.phone)

        if user:
            logger.info(f"User found: {user.get('name')} center_id={user.get('center_id')}")
            return UserLoginResponse(
                success=True,
                message="Login successful",
                worker_id=str(user["id"]),
                worker_name=user.get("name", "Worker"),
                center_id=str(user.get("center_id") or ""),
                center_name=user.get("center_name", ""),
            )

        # Phone not found — fall back to demo so app stays usable during dev
        logger.warning(f"No user found for phone {credentials.phone}, using demo fallback")
        return _build_demo_login_response(credentials.phone)

    except Exception as e:
        if _is_network_error(e):
            logger.warning(f"Supabase unavailable ({e}); offline demo mode")
            return _build_demo_login_response(credentials.phone, "Offline Demo Mode")

        logger.error(f"Login error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Login failed: {str(e)}")


# ============================================================================
# LOGOUT
# ============================================================================
@router.post("/logout")
async def logout():
    logger.info("User logged out")
    return {"success": True, "message": "Logged out successfully"}


# ============================================================================
# GET CURRENT USER
# ============================================================================
@router.get("/me")
async def get_current_user(worker_id: str):
    """
    Get current logged-in user details.
    Accepts worker_id (UUID from users.id) as query parameter.
    """
    try:
        logger.info(f"Fetching user details for: {worker_id}")

        user = SupabaseService.get_user_by_id(worker_id)

        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        return {
            "worker_id":   str(user["id"]),
            "worker_name": user.get("name", ""),
            "phone":       user.get("phone", ""),
            "center_id":   str(user.get("center_id") or ""),
            "center_name": user.get("center_name", ""),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching user: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch user: {str(e)}")


# ============================================================================
# GET WORKER PROFILE WITH STATS
# ============================================================================
@router.get("/profile", response_model=WorkerProfile)
async def get_worker_profile(worker_id: str):
    """
    Get user profile with screening statistics.
    """
    try:
        logger.info(f"Fetching profile for worker: {worker_id}")

        user = SupabaseService.get_user_by_id(worker_id)

        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Screening stats
        screenings = (
            SupabaseService.get_client()
            .table("screening_sessions")
            .select("id, screened_at")
            .eq("worker_id", worker_id)
            .execute()
        )

        total_screenings = len(screenings.data) if screenings.data else 0

        current_month = datetime.now().month
        screenings_this_month = 0
        if screenings.data:
            screenings_this_month = sum(
                1 for s in screenings.data
                if datetime.fromisoformat(
                    s["screened_at"].replace("Z", "+00:00")
                ).month == current_month
            )

        followups = (
            SupabaseService.get_client()
            .table("screening_sessions")
            .select("id")
            .eq("worker_id", worker_id)
            .eq("final_category", "AT_RISK")
            .is_("followup_notes", "null")
            .execute()
        )
        pending_followups = len(followups.data) if followups.data else 0

        return WorkerProfile(
            user_id=str(user["id"]),
            phone=user.get("phone", ""),
            name=user.get("name", ""),
            role=user.get("role", "anganwadi_worker"),
            center_id=str(user.get("center_id") or ""),
            is_active=True,
            total_screenings=total_screenings,
            screenings_this_month=screenings_this_month,
            pending_followups=pending_followups,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching profile: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch profile: {str(e)}")