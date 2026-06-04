"""
activity_review.py
===================
Therapist Review API Endpoints for Activity Plans.

This router handles the therapist workflow gate:
  - Therapist reviews AI-generated draft plans
  - Can approve, modify, override phase, or regenerate individual activities
  - Only approved plans are visible to parents/teachers

Endpoints:
  GET  /api/activity-review/pending              — all draft plans awaiting review
  GET  /api/activity-review/{plan_id}            — get one draft plan in full
  POST /api/activity-review/{plan_id}/approve    — approve plan (parent can now see)
  POST /api/activity-review/{plan_id}/override-phase — therapist overrides AI phase
  POST /api/activity-review/{plan_id}/regenerate-activity — swap one activity
  POST /api/activity-review/{plan_id}/add-note   — add therapist clinical note
  POST /api/activity-review/{plan_id}/add-custom-activity — add hand-written activity
"""

from datetime import date
from typing import List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from loguru import logger

from app.services.supabase import SupabaseService
from app.services.autism_activity_generator_v2 import AutismActivityGeneratorV2

router = APIRouter()
_generator = AutismActivityGeneratorV2()


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class ApproveRequest(BaseModel):
    therapist_id: str
    therapist_notes: Optional[str] = None


class OverridePhaseRequest(BaseModel):
    therapist_id: str
    new_phase: str          # "Normal" | "Emerging" | "Immediate Attention"
    clinical_reason: str    # Required — why therapist is overriding


class RegenerateActivityRequest(BaseModel):
    therapist_id: str
    week_number:  int
    activity_id:  str       # ID of activity to replace
    domain:       str
    intervention_type: str
    setting:      str
    difficulty:   str
    reason:       Optional[str] = None


class AddNoteRequest(BaseModel):
    therapist_id: str
    note:         str
    note_telugu:  Optional[str] = None
    activity_id:  Optional[str] = None  # If None, note applies to whole plan


class CustomActivityRequest(BaseModel):
    therapist_id: str
    week_number:  int
    title:        str
    goal:         str
    steps:        List[str]
    duration:     str
    materials:    List[str]
    domain:       str
    setting:      str       # "home" | "school" | "clinic"
    parent_instructions:    str
    teacher_instructions:   str
    therapist_instructions: str


# ---------------------------------------------------------------------------
# GET /pending — all draft plans awaiting therapist review
# ---------------------------------------------------------------------------
@router.get("/pending")
async def get_pending_plans():
    """Returns all activity plans in 'draft' status awaiting therapist approval."""
    try:
        result = (
            SupabaseService.supabase
            .table("autism_activity_plans")
            .select(
                "id, session_id, generated_date, source, total_activities, "
                "duration_weeks, focus_domains, "
                "autism_screening_sessions(child_id, children(student_name, age_years, age_months))"
            )
            .eq("status", "draft")
            .order("generated_date", desc=True)
            .execute()
        )

        plans = result.data or []
        logger.info(f"[ActivityReview] Pending plans: {len(plans)}")
        return {"pending_count": len(plans), "plans": plans}

    except Exception as e:
        logger.error(f"[ActivityReview] Failed to fetch pending plans: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# GET /{plan_id} — full draft plan for review
# ---------------------------------------------------------------------------
@router.get("/{plan_id}")
async def get_plan_for_review(plan_id: str):
    """Returns full plan details for therapist review screen."""
    try:
        result = (
            SupabaseService.supabase
            .table("autism_activity_plans")
            .select("*")
            .eq("id", plan_id)
            .single()
            .execute()
        )

        if not result.data:
            raise HTTPException(status_code=404, detail="Plan not found")

        plan = result.data

        # Also fetch session + child info
        if plan.get("session_id"):
            session_result = (
                SupabaseService.supabase
                .table("autism_screening_sessions")
                .select("child_id, children(student_name, age_years, age_months, gender)")
                .eq("id", plan["session_id"])
                .single()
                .execute()
            )
            if session_result.data:
                plan["child_info"] = session_result.data.get("children", {})

        return plan

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ActivityReview] Failed to fetch plan {plan_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# POST /{plan_id}/approve
# ---------------------------------------------------------------------------
@router.post("/{plan_id}/approve")
async def approve_plan(plan_id: str, req: ApproveRequest):
    """
    Therapist approves the plan.
    After approval, plan is visible to parent and teacher.
    AI's original phase suggestion is preserved internally.
    """
    try:
        # Check plan exists and is in draft
        existing = (
            SupabaseService.supabase
            .table("autism_activity_plans")
            .select("id, status, session_id")
            .eq("id", plan_id)
            .single()
            .execute()
        )

        if not existing.data:
            raise HTTPException(status_code=404, detail="Plan not found")

        if existing.data.get("status") == "approved":
            return {"message": "Plan already approved", "plan_id": plan_id}

        # Approve
        success = await _generator.approve_plan(
            plan_id        = plan_id,
            therapist_id   = req.therapist_id,
            therapist_notes= req.therapist_notes,
        )

        if success:
            logger.info(f"[ActivityReview] Plan approved — id={plan_id}, by={req.therapist_id}")
            return {
                "success": True,
                "plan_id": plan_id,
                "status":  "approved",
                "message": "Plan approved and now visible to parent and teacher.",
            }

        raise HTTPException(status_code=500, detail="Approval failed")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ActivityReview] Approve failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# POST /{plan_id}/override-phase
# ---------------------------------------------------------------------------
@router.post("/{plan_id}/override-phase")
async def override_phase(plan_id: str, req: OverridePhaseRequest):
    """
    Therapist overrides the AI-determined phase with their clinical judgment.

    The AI's original phase is stored as 'ai_phase' for audit.
    The therapist's override becomes the displayed phase.
    """
    valid_phases = {"Normal", "Emerging", "Immediate Attention"}
    if req.new_phase not in valid_phases:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid phase. Must be one of: {valid_phases}"
        )

    try:
        # Get current AI phase before overriding
        existing = (
            SupabaseService.supabase
            .table("autism_activity_plans")
            .select("id, status")
            .eq("id", plan_id)
            .single()
            .execute()
        )

        if not existing.data:
            raise HTTPException(status_code=404, detail="Plan not found")

        result = (
            SupabaseService.supabase
            .table("autism_activity_plans")
            .update({
                "therapist_phase_override": req.new_phase,
                "phase_override_reason":    req.clinical_reason,
                "phase_overridden_by":      req.therapist_id,
                "phase_overridden_at":      date.today().isoformat(),
            })
            .eq("id", plan_id)
            .execute()
        )

        if result.data:
            logger.info(
                f"[ActivityReview] Phase overridden — id={plan_id}, "
                f"new_phase={req.new_phase}, by={req.therapist_id}"
            )
            return {
                "success":   True,
                "plan_id":   plan_id,
                "new_phase": req.new_phase,
                "note": (
                    "AI's original assessment is preserved internally for audit. "
                    "Parent and teacher will see the therapist's phase."
                ),
            }

        raise HTTPException(status_code=500, detail="Override failed")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ActivityReview] Phase override failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# POST /{plan_id}/regenerate-activity
# ---------------------------------------------------------------------------
@router.post("/{plan_id}/regenerate-activity")
async def regenerate_single_activity(plan_id: str, req: RegenerateActivityRequest):
    """
    Replace one activity in the plan with a freshly generated one.
    Called when therapist clicks 'Try different activity'.
    """
    try:
        # Fetch plan
        plan_row = (
            SupabaseService.supabase
            .table("autism_activity_plans")
            .select("activities, session_id")
            .eq("id", plan_id)
            .single()
            .execute()
        )

        if not plan_row.data:
            raise HTTPException(status_code=404, detail="Plan not found")

        # Get child age from session
        session_row = (
            SupabaseService.supabase
            .table("autism_screening_sessions")
            .select("child_id, children(age_months, student_name)")
            .eq("id", plan_row.data["session_id"])
            .single()
            .execute()
        )

        age_months = 48  # default
        child_name = None
        if session_row.data and session_row.data.get("children"):
            child_info = session_row.data["children"]
            age_months = child_info.get("age_months", 48)
            child_name = child_info.get("student_name")

        # Generate replacement activity
        new_activity = await _generator.regenerate_activity(
            session_id        = plan_row.data["session_id"],
            age_months        = age_months,
            phase             = "Emerging",  # Use existing plan phase ideally
            domain            = req.domain,
            intervention_type = req.intervention_type,
            setting           = req.setting,
            difficulty        = req.difficulty,
            week_number       = req.week_number,
            reason            = req.reason,
            child_name        = child_name,
        )

        if not new_activity:
            raise HTTPException(status_code=500, detail="Activity regeneration failed")

        # Swap activity in plan
        weeks_data = plan_row.data.get("activities", [])
        replaced   = False

        for week in weeks_data:
            if week.get("week_number") == req.week_number:
                for i, act in enumerate(week.get("activities", [])):
                    if act.get("id") == req.activity_id:
                        week["activities"][i] = new_activity
                        replaced = True
                        break
                break

        if not replaced:
            raise HTTPException(
                status_code=404,
                detail=f"Activity {req.activity_id} not found in week {req.week_number}"
            )

        # Save updated plan
        SupabaseService.supabase.table("autism_activity_plans").update(
            {"activities": weeks_data}
        ).eq("id", plan_id).execute()

        logger.info(
            f"[ActivityReview] Activity regenerated — plan={plan_id}, "
            f"replaced={req.activity_id}, new={new_activity.get('title')}"
        )

        return {
            "success":      True,
            "plan_id":      plan_id,
            "new_activity": new_activity,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ActivityReview] Regeneration failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# POST /{plan_id}/add-note
# ---------------------------------------------------------------------------
@router.post("/{plan_id}/add-note")
async def add_therapist_note(plan_id: str, req: AddNoteRequest):
    """Add a clinical note to the plan or a specific activity."""
    try:
        # Fetch existing notes
        plan_row = (
            SupabaseService.supabase
            .table("autism_activity_plans")
            .select("therapist_notes")
            .eq("id", plan_id)
            .single()
            .execute()
        )

        if not plan_row.data:
            raise HTTPException(status_code=404, detail="Plan not found")

        existing_notes = plan_row.data.get("therapist_notes") or []
        if isinstance(existing_notes, str):
            existing_notes = [{"text": existing_notes}]

        existing_notes.append({
            "text":        req.note,
            "text_telugu": req.note_telugu,
            "activity_id": req.activity_id,
            "added_by":    req.therapist_id,
            "added_date":  date.today().isoformat(),
        })

        SupabaseService.supabase.table("autism_activity_plans").update(
            {"therapist_notes": existing_notes}
        ).eq("id", plan_id).execute()

        logger.info(f"[ActivityReview] Note added — plan={plan_id}, by={req.therapist_id}")
        return {"success": True, "note_count": len(existing_notes)}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ActivityReview] Add note failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# POST /{plan_id}/add-custom-activity
# ---------------------------------------------------------------------------
@router.post("/{plan_id}/add-custom-activity")
async def add_custom_activity(plan_id: str, req: CustomActivityRequest):
    """
    Therapist adds a hand-written custom activity to the plan.
    This could be something specific to this child that the AI didn't know.
    """
    try:
        plan_row = (
            SupabaseService.supabase
            .table("autism_activity_plans")
            .select("activities")
            .eq("id", plan_id)
            .single()
            .execute()
        )

        if not plan_row.data:
            raise HTTPException(status_code=404, detail="Plan not found")

        weeks_data = plan_row.data.get("activities", [])

        # Build activity in v2 format
        custom_activity = {
            "id":               f"custom_{req.therapist_id[:6]}_{len(weeks_data)}",
            "title":            req.title,
            "title_telugu":     req.title,  # Therapist fills English; system can TTS
            "domain":           req.domain,
            "intervention_type": "Therapist_Custom",
            "setting":          req.setting,
            "difficulty":       "moderate",
            "duration":         req.duration,
            "materials":        req.materials,
            "goal":             req.goal,
            "steps":            req.steps,
            "parent_version":   {"english": req.parent_instructions, "telugu": ""},
            "teacher_version":  {"english": req.teacher_instructions, "telugu": ""},
            "therapist_version":{"english": req.therapist_instructions, "telugu": ""},
            "is_custom":        True,
            "added_by":         req.therapist_id,
        }

        # Add to the specified week
        added = False
        for week in weeks_data:
            if week.get("week_number") == req.week_number:
                week["activities"].append(custom_activity)
                added = True
                break

        if not added:
            # Week not found — add to week 1
            if weeks_data:
                weeks_data[0]["activities"].append(custom_activity)
                added = True

        if added:
            SupabaseService.supabase.table("autism_activity_plans").update(
                {"activities": weeks_data}
            ).eq("id", plan_id).execute()

            logger.info(
                f"[ActivityReview] Custom activity added — plan={plan_id}, "
                f"week={req.week_number}, title={req.title}"
            )
            return {"success": True, "activity_id": custom_activity["id"]}

        raise HTTPException(status_code=500, detail="Failed to add activity")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ActivityReview] Custom activity failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))