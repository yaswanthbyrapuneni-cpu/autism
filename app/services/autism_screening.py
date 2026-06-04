"""
autism_screening.py
====================
API Endpoints for Early Autism Screening.

3 endpoints:
  POST /api/autism-screening/sessions
      â†’ Create a new session (before video is uploaded)

  POST /api/autism-screening/sessions/{id}/analyze
      â†’ Upload video + task timestamps â†’ run full pipeline
        (executor â†’ risk engine â†’ activity generator)
        Video is deleted immediately after processing.

  GET  /api/autism-screening/sessions/{id}/results
      â†’ Fetch domain scores, risk tier, activity plan, followup schedule

Follows the same pattern as screening.py (VideoFileContext for auto-cleanup).
"""

import json
import re
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from loguru import logger

from app.services.supabase import SupabaseService
from app.utils.file_utils import VideoFileContext, FileUtils
from app.services.autism_protocol_executor import AutismProtocolExecutor
from app.services.autism_risk_engine import AutismRiskEngine
from app.services.autism_activity_generator_v2 import AutismActivityGeneratorV2

router = APIRouter()

# Singletons â€” created once, reused across requests
_executor  = AutismProtocolExecutor()
_engine    = AutismRiskEngine()
_generator = AutismActivityGeneratorV2()
DEMO_STUDENT_ID_PREFIX = "CHILD_"
DEMO_NIL_UUID = "00000000-0000-0000-0000-000000000000"
DEMO_SESSIONS: dict = {}
DEMO_MODEL_RESULTS: dict = {}
DEMO_ACTIVITY_PLANS: dict = {}


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
        return True
    except (ValueError, AttributeError):
        return False


def _is_demo_student_id(value: Optional[str]) -> bool:
    return bool(value) and str(value).strip().upper().startswith(DEMO_STUDENT_ID_PREFIX)


def _is_network_error(error: Exception) -> bool:
    text = str(error).lower()
    return (
        "getaddrinfo failed" in text
        or "name or service not known" in text
        or "failed to establish a new connection" in text
        or "temporary failure in name resolution" in text
        or "nodename nor servname provided" in text
        or "actively refused it" in text
        or "connection refused" in text
    )


def _demo_uuid(prefix: str, value: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{prefix}:{value.strip().lower()}"))


def _create_demo_session_row(session_row: dict, source: str) -> dict:
    session_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    row = {
        "id": session_id,
        **session_row,
        "source": source,
        "created_at": now,
        "next_screening_date": None,
        "status": "created",
    }
    DEMO_SESSIONS[session_id] = row
    return row


# ===========================================================================
# ENDPOINT 1: Create Session
#
# Called by the frontend before recording starts.
# Creates the session row so we have a session_id to attach everything to.
# ===========================================================================
@router.post("/sessions")
async def create_autism_session(
    child_id:   str = Form(..., description="Child UUID or student_id"),
    worker_id:  str = Form(..., description="Worker UUID or worker_id"),
    age_months: int = Form(..., description="Child age in months"),
    source:     str = Form(..., description="'live' or 'upload'"),
    language:   str = Form("en", description="Child's primary language code"),
    setting:    str = Form("school", description="'home', 'school', or 'clinic'"),
):
    """
    Create a new autism screening session.
    Returns session_id â€” frontend uses this for the rest of the flow.
    """
    try:
        # â”€â”€ Resolve child UUID â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        child_id = str(child_id or "").strip()
        worker_id = str(worker_id or "").strip()
        child_record = None
        if not _is_uuid(child_id):
            try:
                child_record = SupabaseService.get_child_by_student_id(child_id)
            except Exception as e:
                if _is_demo_student_id(child_id) and _is_network_error(e):
                    logger.warning(
                        f"[AutismAPI] Supabase unreachable for child lookup; using demo child fallback for {child_id}"
                    )
                    child_record = {"id": _demo_uuid("demo-child", child_id)}
                else:
                    raise

            if not child_record:
                if _is_demo_student_id(child_id):
                    child_record = {"id": _demo_uuid("demo-child", child_id)}
                else:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Child not found with student_id: {child_id}"
                    )
            child_uuid = child_record["id"]
        else:
            try:
                child_record = SupabaseService.get_child_by_id(child_id)
            except Exception as e:
                if _is_network_error(e):
                    logger.warning(
                        f"[AutismAPI] Supabase unreachable for child UUID lookup; using provided child_id as-is ({child_id})"
                    )
                    child_record = {"id": child_id}
                else:
                    raise
            if not child_record:
                raise HTTPException(
                    status_code=404,
                    detail=f"Child not found with id: {child_id}"
                )
            child_uuid = child_id

        # â”€â”€ Resolve worker UUID â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if worker_id == "current":
            # Frontend sends "current"; use child record worker, else find any real worker
            worker_uuid = (child_record or {}).get("worker_id")
            if not worker_uuid or not _is_uuid(worker_uuid):
                try:
                    result = SupabaseService.supabase.table("users").select("id").limit(1).execute()
                    worker_uuid = result.data[0]["id"] if result.data else DEMO_NIL_UUID
                except Exception:
                    worker_uuid = DEMO_NIL_UUID
        elif not _is_uuid(worker_id):
            try:
                worker_record = SupabaseService.get_worker_by_worker_id(worker_id)
            except Exception as e:
                if _is_network_error(e):
                    logger.warning(
                        f"[AutismAPI] Supabase unreachable for worker lookup; using demo worker fallback for {worker_id}"
                    )
                    worker_record = {"id": _demo_uuid("demo-worker", worker_id)}
                else:
                    raise
            if not worker_record:
                worker_record = {"id": _demo_uuid("demo-worker", worker_id)}
            worker_uuid = worker_record["id"]
        else:
            worker_uuid = worker_id

        # â”€â”€ Validate source â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if source not in ("live", "upload"):
            raise HTTPException(
                status_code=400,
                detail="source must be 'live' or 'upload'"
            )

        # â”€â”€ Insert session row â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        session_row = {
            "child_id":          child_uuid,
            "worker_id":         worker_uuid,
            "age_months":        max(0, min(int(age_months), 72)),
            "primary_language":  language or "en",
            "screening_setting": setting if setting in ("home", "school", "clinic") else "school",
            "status":            "created",
            "protocol_version":  "1.0",
        }

        session = None
        try:
            result = (
                SupabaseService.supabase
                .table("autism_screening_sessions")
                .insert(session_row)
                .execute()
            )
            session = result.data[0] if result.data else None
        except Exception as session_error:
            if _is_missing_relation_error(session_error):
                logger.warning(
                    "[AutismAPI] autism_screening_sessions missing; "
                    "falling back to screening_sessions for session creation"
                )
                # screening_sessions has strict NOT NULL score columns; create a
                # placeholder row that will be updated after analysis completes.
                categories_to_try = ["MEDIUM_RISK", "LOW_RISK", "AT_RISK", "HIGH_POTENTIAL"]
                last_error = None
                for category in categories_to_try:
                    try:
                        session = SupabaseService.store_screening_session(
                            child_id=child_uuid,
                            worker_id=worker_uuid,
                            age_months=session_row["age_months"],
                            speech_score=0.0,
                            attention_score=0.0,
                            hearing_score=0.0,
                            expression_score=0.0,
                            final_category=category,
                            top_reasons=["Autism screening session created (pending analysis)"],
                            output_summary=json.dumps(
                                {"autism_status": "created", "source": source},
                                ensure_ascii=False,
                            ),
                            recommendations_worker_te="",
                            recommendations_parent_te="",
                            recommendations_doctor_te="",
                            prediction_method="RULE_BASED",
                            capture_lat=0.0,
                            capture_lng=0.0,
                            cues=[],
                        )
                        break
                    except Exception as category_error:
                        last_error = category_error
                        if "final_category_check" in str(category_error).lower():
                            continue
                        if _is_network_error(category_error):
                            logger.warning(
                                "[AutismAPI] Supabase unreachable during legacy session fallback; using in-memory demo session"
                            )
                            session = _create_demo_session_row(session_row, source)
                            break
                        raise

                if session is None and last_error is not None:
                    raise last_error
            elif _is_network_error(session_error):
                logger.warning(
                    "[AutismAPI] Supabase unreachable during session create; using in-memory demo session"
                )
                session = _create_demo_session_row(session_row, source)
            else:
                raise

        if not session:
            raise HTTPException(status_code=500, detail="Failed to create session")

        session_id = session["id"]

        logger.info(
            f"[AutismAPI] Session created â€” id={session_id}, "
            f"child={child_uuid}, source={source}"
        )

        return {
            "session_id":  session_id,
            "status":      "created",
            "age_months":  age_months,
            "source":      source,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[AutismAPI] create_session failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ===========================================================================
# ENDPOINT 2: Analyze Session
#
# Frontend sends:
#   - video file (from live recording OR file upload)
#   - task_executions: JSON list of {task_name, start_time, end_time, trial_data}
#
# Pipeline:
#   1. Save video to temp dir
#   2. Protocol Executor (video + audio features â†’ DB)
#   3. Risk Engine (domain scores + risk tier)
#   4. Activity Generator (plan + followup schedule â†’ DB)
#   5. Save model results to DB
#   6. Delete video (guaranteed via VideoFileContext)
# ===========================================================================
@router.post("/sessions/{session_id}/analyze")
async def analyze_autism_session(
    session_id:           str,
    video:                UploadFile = File(..., description="Screening video file"),
    task_executions:      str        = Form(..., description="JSON list of task timestamp objects"),
    teacher_observations: str        = Form("", description="Optional free-text teacher observations about child's daily behaviour"),
):
    """
    Upload video and run full autism screening pipeline.
    Video is deleted immediately after processing â€” zero retention.
    """
    # â”€â”€ Validate session_id â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if not _is_uuid(session_id):
        raise HTTPException(status_code=400, detail="Invalid session_id format")

    # â”€â”€ Fetch session to get age_months and confirm it exists â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    session_row = _fetch_session(session_id)
    if not session_row:
        raise HTTPException(status_code=404, detail="Session not found")

    if session_row.get("status") == "completed":
        raise HTTPException(
            status_code=409,
            detail="Session already analyzed. Create a new session to re-screen."
        )

    age_months = session_row.get("age_months", 36)

    # â”€â”€ Parse task_executions â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    try:
        tasks = json.loads(task_executions)
        if not isinstance(tasks, list):
            raise ValueError("task_executions must be a JSON array")
    except (json.JSONDecodeError, ValueError) as e:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid task_executions format: {e}"
        )

    # â”€â”€ Mark session as processing â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    _update_session_status(session_id, "processing")

    # â”€â”€ Process video (auto-deleted when context exits) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    try:
        async with VideoFileContext(video) as video_path:
            logger.info(
                f"[AutismAPI] Analyze started â€” session={session_id}, "
                f"video={video_path}, tasks={len(tasks)}"
            )

            child_metadata = {
                "age_months": age_months,
                "language":   session_row.get("primary_language", "en"),
                "setting":    session_row.get("screening_setting", "school"),
            }

            # â”€â”€ Step 1: Feature extraction â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            exec_result = await _executor.execute(
                session_id=session_id,
                video_path=str(video_path),
                task_executions=tasks,
                child_metadata=child_metadata,
            )

            if not exec_result.get("success"):
                _update_session_status(session_id, "failed")
                raise HTTPException(
                    status_code=422,
                    detail={
                        "message":        "Feature extraction failed",
                        "quality_issues": exec_result.get("quality_issues", []),
                    }
                )

            features = exec_result["features"]

            # â”€â”€ Step 2: Risk scoring â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            risk_result = _engine.score(
                features,
                child_metadata,
                video_path=str(video_path),
            )

            # â”€â”€ Step 3: Activity plan â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # -- Step 3: Activity plan ----------------------------------
            # Resolve child name for personalised Gemini prompt
            _child_name: Optional[str] = None
            try:
                _child_row = SupabaseService.get_child_by_id(session_row.get("child_id", ""))
                if _child_row:
                    _child_name = _child_row.get("student_name") or _child_row.get("name")
            except Exception:
                pass

            plan = await _generator.generate(
                session_id,
                risk_result,
                age_months,
                teacher_observations=teacher_observations.strip() or None,
                child_name=_child_name,
            )
            plan_id = await _generator.save(session_id, plan)
            if session_id in DEMO_SESSIONS:
                DEMO_ACTIVITY_PLANS[session_id] = {
                    "activities":          plan.get("weeks", plan.get("weekly_plan", [])),
                    "followup_schedule":   plan.get("followup_checklist", plan.get("followup_schedule", [])),
                    "setting_split":       plan.get("setting_split", {}),
                    "priority_goals":      plan.get("priority_goals", []),
                    "clinical_summary":    plan.get("clinical_summary", {}),
                    "escalation_advice":   plan.get("escalation_advice", {}),
                    "parent_audio_script": plan.get("parent_audio_script", {}),
                    "source":              plan.get("source", "static"),
                    "status":             plan.get("status", "draft"),
                }

            # â”€â”€ Step 4: Save model results â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            result_id = _save_model_results(session_id, risk_result, exec_result)

            # â”€â”€ Step 5: Mark session complete â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            _update_session_status(session_id, "completed", risk_result)

        # VideoFileContext exits here â€” video is deleted automatically
        logger.info(f"[AutismAPI] Video deleted â€” session={session_id}")

        return {
            "session_id":        session_id,
            "status":            "completed",

            # Growth-oriented output — no risk_tier
            "overall_direction": risk_result.get("overall_direction"),
            "overall_score":     risk_result.get("overall_score"),
            "domain_scores":     risk_result.get("domain_scores", {}),
            "domain_statuses":   risk_result.get("domain_statuses", {}),
            "strengths":         risk_result.get("strengths", []),
            "is_nonverbal":      risk_result.get("is_nonverbal", False),
            "age_band":          risk_result.get("age_band"),
            "next_steps":        risk_result.get("next_steps"),
            "evidence":          risk_result.get("evidence", {}),
            "uncertainty":       risk_result.get("uncertainty"),

            # Session quality
            "quality_passed":    exec_result.get("quality_passed"),
            "quality_issues":    exec_result.get("quality_issues", []),

            # IDs for follow-up fetches
            "plan_id":           plan_id,
            "result_id":         result_id,
        }

    except HTTPException:
        raise
    except Exception as e:
        _update_session_status(session_id, "failed")
        logger.error(f"[AutismAPI] analyze_session failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ===========================================================================
# ENDPOINT 3: Get Results
#
# Returns everything the frontend needs to render:
#   - Domain scores + risk tier
#   - Evidence summary (why each domain scored the way it did)
#   - Full activity plan with weekly breakdown
#   - Followup schedule
# ===========================================================================
@router.get("/sessions/{session_id}/results")
async def get_autism_results(session_id: str):
    """
    Fetch complete results for a session.
    Returns domain scores, risk tier, activity plan, and followup schedule.
    """
    if not _is_uuid(session_id):
        raise HTTPException(status_code=400, detail="Invalid session_id format")

    try:
        # â”€â”€ Fetch session â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        session = _fetch_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

        if session.get("status") != "completed":
            return {
                "session_id": session_id,
                "status":     session.get("status", "unknown"),
                "message":    "Results not yet available â€” processing may still be running",
            }

        # â”€â”€ Fetch model results â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        model_result = _fetch_model_results(session_id)

        # â”€â”€ Fetch activity plan â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        activity_plan = _fetch_activity_plan(session_id)
        activity_plan_payload = None
        followup_payload = None
        if activity_plan:
            activity_plan_payload = (
                activity_plan.get("activities")
                or activity_plan.get("weeks")
                or activity_plan.get("weekly_plan")
            )
            followup_payload = (
                activity_plan.get("followup_schedule")
                or activity_plan.get("followup_checklist")
            )

        return {
            "session_id":       session_id,
            "status":           "completed",
            "child_id":         session.get("child_id"),
            "age_months":       session.get("age_months"),
            "screening_date":   session.get("created_at"),

            # Growth profile — no risk_tier
            "overall_direction":             model_result.get("overall_direction"),
            "overall_score":                 model_result.get("risk_probability"),
            "domain_scores": {
                "social_communication":      model_result.get("social_communication_score"),
                "language_pragmatics":       model_result.get("language_pragmatics_score"),
                "rrb":                       model_result.get("rrb_score"),
                "sensory_regulation":        model_result.get("sensory_regulation_score"),
            },
            "domain_statuses": {
                "social_communication":      model_result.get("social_communication_status"),
                "language_pragmatics":       model_result.get("language_pragmatics_status"),
                "rrb":                       model_result.get("rrb_status"),
                "sensory_regulation":        model_result.get("sensory_regulation_status"),
            },
            "evidence":                      model_result.get("evidence", {}),
            "uncertainty":                   model_result.get("uncertainty_score"),
            "next_screening_date":           session.get("next_screening_date"),

            # Activity plan — v2 fields (weeks/setting_split/etc) + v1 fallback keys
            "activity_plan":       activity_plan_payload,
            "followup_schedule":   followup_payload,
            "plan_status":         (activity_plan or {}).get("status", "draft"),
            "plan_source":         (activity_plan or {}).get("source", "static"),
            "clinical_summary":    (activity_plan or {}).get("clinical_summary", {}),
            "priority_goals":      (activity_plan or {}).get("priority_goals", []),
            "setting_split":       (activity_plan or {}).get("setting_split", {}),
            "progression_logic":   (activity_plan or {}).get("progression_logic", {}),
            "escalation_advice":   (activity_plan or {}).get("escalation_advice", {}),
            "parent_audio_script": (activity_plan or {}).get("parent_audio_script", {}),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[AutismAPI] get_results failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ===========================================================================
# ENDPOINT 4: Submit Followup Check-In
#
# Called weekly by the teacher after completing observations.
# Saves to autism_followup_checks table.
# ===========================================================================
@router.post("/sessions/{session_id}/followup")
async def submit_autism_followup(
    session_id: str,
    payload:    dict,
):
    """
    Submit a weekly followup check-in observation.

    Body:
        {
          "week":           int,
          "activities_completed": ["activity_id_1", "activity_id_2"],
          "task_responses": { "task name": "better" | "same" | "harder" },
          "notes":          str
        }
    """
    if not _is_uuid(session_id):
        raise HTTPException(status_code=400, detail="Invalid session_id format")

    session = _fetch_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    week = payload.get("week")
    task_responses = payload.get("task_responses", {})
    activities_completed = payload.get("activities_completed", [])
    notes = payload.get("notes", "")

    if not week:
        raise HTTPException(status_code=400, detail="week is required")

    try:
        week_number = int(week)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="week must be an integer")

    if not isinstance(task_responses, dict):
        task_responses = {}
    if not isinstance(activities_completed, list):
        activities_completed = []
    notes = str(notes or "")

    try:
        result = _insert_followup_check_with_schema_fallback({
            "session_id":           session_id,
            "week_number":          week_number,
            "check_date":           date.today().isoformat(),
            "activities_completed": activities_completed,
            "task_responses":       task_responses,
            "completed":            True,
            "status":               "completed",
            "notes":                notes,
        })

        if not result.data:
            raise HTTPException(status_code=500, detail="Failed to save followup")

        logger.info(
            f"[AutismAPI] Followup saved â€” session={session_id}, week={week}"
        )

        return {
            "session_id":           session_id,
            "week":                 week_number,
            "activities_completed": len(activities_completed),
            "status":               "saved",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[AutismAPI] submit_followup failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ===========================================================================
# ENDPOINT 5: Child Growth Timeline
# Returns full screening history for a child across all sessions
# ===========================================================================
@router.get("/children/{child_id}/growth")
async def get_child_growth_timeline(child_id: str):
    """
    Fetch the complete growth timeline for a child.
    Returns all sessions in chronological order with domain statuses,
    growth direction, and deltas so the frontend can render a progress view.
    """
    resolved_child_id = child_id
    if not _is_uuid(child_id):
        child_record = SupabaseService.get_child_by_student_id(child_id)
        if not child_record:
            raise HTTPException(status_code=404, detail=f"Child not found: {child_id}")
        resolved_child_id = child_record.get("id")
    else:
        child_record = SupabaseService.get_child_by_id(child_id)
        if not child_record:
            raise HTTPException(status_code=404, detail=f"Child not found: {child_id}")

    try:
        sessions = _fetch_growth_timeline(resolved_child_id)

        return {
            "child_id":       resolved_child_id,
            "total_sessions": len(sessions),
            "timeline":       sessions,
            # Latest session summary for quick display
            "latest":         sessions[-1] if sessions else None,
        }

    except Exception as e:
        logger.error(f"[AutismAPI] get_growth_timeline failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ===========================================================================
# HEALTH CHECK
# ===========================================================================
@router.get("/health")
async def health_check():
    return {"status": "healthy", "service": "autism_screening"}


# ===========================================================================
# PRIVATE HELPERS
# ===========================================================================

def _fetch_growth_timeline(child_id: str) -> List[dict]:
    """
    Fetch child growth timeline using the DB view/table when available.
    Falls back to building timeline from base autism tables when that relation
    is missing in Supabase schema cache.
    """
    try:
        result = (
            SupabaseService.supabase
            .table("child_growth_timeline")
            .select("*")
            .eq("child_id", child_id)
            .order("session_number", desc=False)
            .execute()
        )
        return result.data or []
    except Exception as e:
        if not _is_missing_relation_error(e):
            raise

        logger.warning(
            f"[AutismAPI] child_growth_timeline missing; rebuilding timeline from base tables for child={child_id}"
        )
        return _build_growth_timeline_from_base_tables(child_id)


def _insert_followup_check_with_schema_fallback(insert_row: dict):
    """
    Insert into autism_followup_checks while tolerating schema differences
    across environments (missing optional columns like notes/status).
    """
    row = dict(insert_row)
    removable_optional_columns = {
        "notes",
        "status",
        "completed",
        "task_responses",
        "activities_completed",
    }
    seen_missing = set()

    while True:
        try:
            return (
                SupabaseService.supabase
                .table("autism_followup_checks")
                .insert(row)
                .execute()
            )
        except Exception as e:
            missing_col = _extract_missing_column_name(
                e,
                table_name="autism_followup_checks",
            )
            if not missing_col or missing_col in seen_missing:
                raise
            seen_missing.add(missing_col)

            # Handle alternate naming for week column.
            if missing_col == "week_number" and "week_number" in row:
                row["week"] = row.pop("week_number")
                logger.warning(
                    "[AutismAPI] followup schema missing week_number; retrying with week"
                )
                continue
            if missing_col == "week" and "week" in row:
                row["week_number"] = row.pop("week")
                logger.warning(
                    "[AutismAPI] followup schema missing week; retrying with week_number"
                )
                continue

            if missing_col in removable_optional_columns and missing_col in row:
                row.pop(missing_col, None)
                logger.warning(
                    f"[AutismAPI] followup schema missing optional column '{missing_col}'; retrying without it"
                )
                continue

            raise


def _extract_missing_column_name(error: Exception, table_name: str) -> Optional[str]:
    text = str(error)

    # PostgREST schema-cache error:
    # "Could not find the 'notes' column of 'autism_followup_checks' in the schema cache"
    cache_match = re.search(
        rf"Could not find the '([^']+)' column of '{re.escape(table_name)}'",
        text,
        flags=re.IGNORECASE,
    )
    if cache_match:
        return cache_match.group(1)

    # PostgreSQL-style errors:
    # 'column "notes" of relation "autism_followup_checks" does not exist'
    pg_match = re.search(
        rf'column "([^"]+)"(?: of relation "{re.escape(table_name)}")? does not exist',
        text,
        flags=re.IGNORECASE,
    )
    if pg_match:
        return pg_match.group(1)

    return None


def _is_missing_relation_error(error: Exception) -> bool:
    text = str(error).lower()
    return (
        "pgrst205" in text
        or "could not find the table" in text
        or "relation does not exist" in text
        or "42703" in text
        or ("column" in text and "does not exist" in text)
    )


def _build_growth_timeline_from_base_tables(child_id: str) -> List[dict]:
    """
    Build the frontend timeline payload directly from:
      - autism_screening_sessions (completed sessions)
      - autism_model_results (latest result per session)
    """
    using_legacy_sessions = False
    try:
        sessions_result = (
            SupabaseService.supabase
            .table("autism_screening_sessions")
            .select("id,created_at")
            .eq("child_id", child_id)
            .eq("status", "completed")
            .order("created_at", desc=False)
            .execute()
        )
        completed_sessions = sessions_result.data or []
    except Exception as session_error:
        if not _is_missing_relation_error(session_error):
            raise
        using_legacy_sessions = True
        sessions_result = (
            SupabaseService.supabase
            .table("screening_sessions")
            .select("id,screened_at,output_summary")
            .eq("child_id", child_id)
            .order("screened_at", desc=False)
            .execute()
        )
        completed_sessions = []
        for row in sessions_result.data or []:
            summary = _coerce_json_dict(row.get("output_summary"))
            status = summary.get("autism_status")
            has_autism_scores = bool(summary.get("domain_scores") or summary.get("overall_direction"))
            if status == "completed" or has_autism_scores:
                completed_sessions.append(row)

    if not completed_sessions:
        return []

    session_ids = [row.get("id") for row in completed_sessions if row.get("id")]
    if not session_ids:
        return []

    latest_by_session = {}
    try:
        model_result = (
            SupabaseService.supabase
            .table("autism_model_results")
            .select(
                "session_id,created_at,overall_direction,risk_tier,"
                "social_communication_status,language_pragmatics_status,"
                "rrb_status,sensory_regulation_status,"
                "social_communication_score,language_pragmatics_score,"
                "rrb_score,sensory_regulation_score"
            )
            .in_("session_id", session_ids)
            .order("created_at", desc=True)
            .execute()
        )
        model_rows = model_result.data or []
        for row in model_rows:
            session_id = row.get("session_id")
            if session_id and session_id not in latest_by_session:
                latest_by_session[session_id] = row
    except Exception as model_error:
        if not _is_missing_relation_error(model_error):
            raise
        # Build synthetic model rows from screening_sessions.output_summary.
        if not using_legacy_sessions:
            legacy_rows = (
                SupabaseService.supabase
                .table("screening_sessions")
                .select("id,screened_at,output_summary")
                .in_("id", session_ids)
                .execute()
            ).data or []
        else:
            legacy_rows = completed_sessions

        for row in legacy_rows:
            summary = _coerce_json_dict(row.get("output_summary"))
            scores = summary.get("domain_scores", {}) or {}
            statuses = summary.get("domain_statuses", {}) or {}
            session_id = row.get("id")
            if not session_id:
                continue
            latest_by_session[session_id] = {
                "session_id": session_id,
                "created_at": row.get("screened_at"),
                "overall_direction": summary.get("overall_direction"),
                "risk_tier": summary.get("overall_direction"),
                "social_communication_status": statuses.get("social_communication"),
                "language_pragmatics_status": statuses.get("language_pragmatics"),
                "rrb_status": statuses.get("rrb"),
                "sensory_regulation_status": statuses.get("sensory_regulation"),
                "social_communication_score": scores.get("social_communication"),
                "language_pragmatics_score": scores.get("language_pragmatics"),
                "rrb_score": scores.get("rrb"),
                "sensory_regulation_score": scores.get("sensory_regulation"),
            }

    timeline: List[dict] = []
    prev_social = None
    prev_language = None
    prev_rrb = None
    prev_sensory = None

    for session in completed_sessions:
        session_id = session.get("id")
        model = latest_by_session.get(session_id)
        if not session_id or not model:
            continue

        social_score = _safe_float(model.get("social_communication_score"))
        language_score = _safe_float(model.get("language_pragmatics_score"))
        rrb_score = _safe_float(model.get("rrb_score"))
        sensory_score = _safe_float(model.get("sensory_regulation_score"))

        timeline.append(
            {
                "child_id": child_id,
                "session_id": session_id,
                "session_number": len(timeline) + 1,
                "created_at": (
                    session.get("created_at")
                    or session.get("screened_at")
                    or model.get("created_at")
                ),
                "overall_direction": (
                    model.get("overall_direction")
                    or model.get("risk_tier")
                    or "Stable"
                ),
                "social_communication_status": model.get("social_communication_status"),
                "language_pragmatics_status": model.get("language_pragmatics_status"),
                "rrb_status": model.get("rrb_status"),
                "sensory_regulation_status": model.get("sensory_regulation_status"),
                "social_communication_score": social_score,
                "language_pragmatics_score": language_score,
                "rrb_score": rrb_score,
                "sensory_regulation_score": sensory_score,
                "social_delta": _delta(social_score, prev_social),
                "language_delta": _delta(language_score, prev_language),
                "rrb_delta": _delta(rrb_score, prev_rrb),
                "sensory_delta": _delta(sensory_score, prev_sensory),
            }
        )

        prev_social = social_score
        prev_language = language_score
        prev_rrb = rrb_score
        prev_sensory = sensory_score

    return timeline


def _safe_float(value) -> float:
    try:
        return float(value) if value is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


def _delta(current: float, previous: Optional[float]) -> Optional[float]:
    if previous is None:
        return None
    return round(current - previous, 4)

def _fetch_session(session_id: str) -> Optional[dict]:
    if session_id in DEMO_SESSIONS:
        return dict(DEMO_SESSIONS[session_id])

    try:
        result = (
            SupabaseService.supabase
            .table("autism_screening_sessions")
            .select("*")
            .eq("id", session_id)
            .single()
            .execute()
        )
        return result.data
    except Exception as e:
        if not _is_missing_relation_error(e):
            logger.error(f"[AutismAPI] _fetch_session failed: {e}")
            return None

        try:
            legacy = (
                SupabaseService.supabase
                .table("screening_sessions")
                .select("*")
                .eq("id", session_id)
                .single()
                .execute()
            )
            if not legacy.data:
                return None

            row = dict(legacy.data)
            summary = _coerce_json_dict(row.get("output_summary"))
            status = summary.get("autism_status")
            if status is None:
                has_results = bool(summary.get("overall_direction") or summary.get("domain_scores"))
                status = "completed" if has_results else "created"
            row["status"] = status
            if row.get("created_at") is None:
                row["created_at"] = row.get("screened_at")
            return row
        except Exception as fallback_error:
            logger.error(f"[AutismAPI] _fetch_session fallback failed: {fallback_error}")
            return None


def _update_session_status(
    session_id: str,
    status: str,
    risk_result: Optional[dict] = None,
) -> None:
    if session_id in DEMO_SESSIONS:
        DEMO_SESSIONS[session_id]["status"] = status
        if risk_result:
            recommended_weeks = _recommended_screening_weeks(
                risk_result.get("age_band", "3-6 years"),
                risk_result.get("overall_direction", "Stable"),
            )
            DEMO_SESSIONS[session_id]["next_screening_date"] = str(
                date.today() + timedelta(weeks=recommended_weeks)
            )
        return

    try:
        update = {"status": status}
        if risk_result:
            # Store next screening date based on age and growth direction
            recommended_weeks = _recommended_screening_weeks(
                risk_result.get("age_band", "3-6 years"),
                risk_result.get("overall_direction", "Stable"),
            )
            update["next_screening_date"] = str(
                date.today() + timedelta(weeks=recommended_weeks)
            )
        try:
            SupabaseService.supabase.table("autism_screening_sessions").update(update).eq("id", session_id).execute()
            return
        except Exception as update_error:
            if not _is_missing_relation_error(update_error):
                raise

        summary = _get_legacy_output_summary(session_id)
        summary["autism_status"] = status
        if risk_result:
            summary["overall_direction"] = risk_result.get("overall_direction", "Stable")

        SupabaseService.supabase.table("screening_sessions").update(
            {"output_summary": json.dumps(summary, ensure_ascii=False)}
        ).eq("id", session_id).execute()
    except Exception as e:
        logger.warning(f"[AutismAPI] _update_session_status failed: {e}")


def _recommended_screening_weeks(age_band: str, direction: str) -> int:
    """Return recommended weeks until next screening based on age and growth direction."""
    if age_band == "0-3 years":
        return 3
    elif age_band == "3-6 years":
        return 3 if direction == "Needs Attention" else 4
    else:  # 6-10 years
        return 5 if direction == "Needs Attention" else 7


def _save_model_results(
    session_id: str,
    risk_result: dict,
    exec_result: dict,
) -> Optional[str]:
    """
    Save scoring results to autism_model_results.
    Uses new growth-oriented fields — no risk_tier, uses overall_direction
    and domain_statuses instead. Database trigger will auto-compute
    growth summary after this insert.
    """
    if session_id in DEMO_SESSIONS:
        domain_scores = risk_result.get("domain_scores", {})
        domain_statuses = risk_result.get("domain_statuses", {})
        result_id = str(uuid.uuid4())
        DEMO_MODEL_RESULTS[session_id] = {
            "id": result_id,
            "overall_direction": risk_result.get("overall_direction", "Stable"),
            "risk_probability": risk_result.get("overall_score", 0.0),
            "uncertainty_score": risk_result.get("uncertainty", 0.0),
            "social_communication_score": domain_scores.get("social_communication", 0.0),
            "rrb_score": domain_scores.get("rrb", 0.0),
            "sensory_regulation_score": domain_scores.get("sensory_regulation", 0.0),
            "language_pragmatics_score": domain_scores.get("language_pragmatics", 0.0),
            "social_communication_status": domain_statuses.get("social_communication"),
            "language_pragmatics_status": domain_statuses.get("language_pragmatics"),
            "rrb_status": domain_statuses.get("rrb"),
            "sensory_regulation_status": domain_statuses.get("sensory_regulation"),
            "evidence": risk_result.get("evidence", {}),
            "quality_passed": exec_result.get("quality_passed", False),
            "quality_issues": exec_result.get("quality_issues", []),
        }
        return result_id

    try:
        domain_scores   = risk_result.get("domain_scores", {})
        domain_statuses = risk_result.get("domain_statuses", {})

        result = (
            SupabaseService.supabase
            .table("autism_model_results")
            .insert({
                "session_id":                    session_id,

                # Overall growth direction replaces risk_tier
                "risk_tier":                     risk_result.get("overall_direction", "Stable"),
                "risk_probability":              risk_result.get("overall_score", 0.0),
                "uncertainty_score":             risk_result.get("uncertainty", 0.0),

                # Domain numeric scores (kept for growth delta math in DB trigger)
                "social_communication_score":    domain_scores.get("social_communication", 0.0),
                "rrb_score":                     domain_scores.get("rrb", 0.0),
                "sensory_regulation_score":      domain_scores.get("sensory_regulation", 0.0),
                "language_pragmatics_score":     domain_scores.get("language_pragmatics", 0.0),

                # Human-readable status labels
                "overall_direction":             risk_result.get("overall_direction", "Stable"),
                "social_communication_status":   domain_statuses.get("social_communication"),
                "language_pragmatics_status":    domain_statuses.get("language_pragmatics"),
                "rrb_status":                    domain_statuses.get("rrb"),
                "sensory_regulation_status":     domain_statuses.get("sensory_regulation"),

                # Evidence, strengths, metadata
                "evidence":                      risk_result.get("evidence", {}),
                "prediction_method":             "RULE_BASED",
                "model_version":                 "2.0-growth",

                # Extra context fields
                "requires_clinician_review":     risk_result.get("uncertainty", 0) >= 0.6,
            })
            .execute()
        )
        return result.data[0].get("id") if result.data else None
    except Exception as e:
        if not _is_missing_relation_error(e):
            logger.error(f"[AutismAPI] _save_model_results failed: {e}")
            return None

        try:
            domain_scores = risk_result.get("domain_scores", {})
            domain_statuses = risk_result.get("domain_statuses", {})
            direction = risk_result.get("overall_direction", "Stable")

            summary = _get_legacy_output_summary(session_id)
            summary.update({
                "autism_status": "completed",
                "overall_direction": direction,
                "overall_score": risk_result.get("overall_score", 0.0),
                "domain_scores": domain_scores,
                "domain_statuses": domain_statuses,
                "evidence": risk_result.get("evidence", {}),
                "uncertainty": risk_result.get("uncertainty", 0.0),
                "strengths": risk_result.get("strengths", []),
                "age_band": risk_result.get("age_band"),
                "next_steps": risk_result.get("next_steps"),
                "quality_passed": exec_result.get("quality_passed", False),
                "quality_issues": exec_result.get("quality_issues", []),
            })

            legacy_category = _direction_to_legacy_category(direction)
            SupabaseService.supabase.table("screening_sessions").update({
                "final_category": legacy_category,
                "followup_required": direction == "Needs Attention",
                "output_summary": json.dumps(summary, ensure_ascii=False),
            }).eq("id", session_id).execute()

            logger.warning(
                "[AutismAPI] autism_model_results missing; "
                f"saved fallback summary in screening_sessions for session={session_id}"
            )
            return None
        except Exception as fallback_error:
            logger.error(f"[AutismAPI] _save_model_results fallback failed: {fallback_error}")
            return None


def _fetch_model_results(session_id: str) -> dict:
    if session_id in DEMO_MODEL_RESULTS:
        return dict(DEMO_MODEL_RESULTS[session_id])

    try:
        result = (
            SupabaseService.supabase
            .table("autism_model_results")
            .select("*")
            .eq("session_id", session_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else {}
    except Exception as e:
        if not _is_missing_relation_error(e):
            logger.error(f"[AutismAPI] _fetch_model_results failed: {e}")
            return {}

        try:
            legacy = (
                SupabaseService.supabase
                .table("screening_sessions")
                .select("output_summary")
                .eq("id", session_id)
                .single()
                .execute()
            )
            summary = _coerce_json_dict((legacy.data or {}).get("output_summary"))
            domain_scores = summary.get("domain_scores", {}) or {}
            domain_statuses = summary.get("domain_statuses", {}) or {}
            return {
                "overall_direction": summary.get("overall_direction"),
                "risk_probability": summary.get("overall_score"),
                "social_communication_score": domain_scores.get("social_communication"),
                "language_pragmatics_score": domain_scores.get("language_pragmatics"),
                "rrb_score": domain_scores.get("rrb"),
                "sensory_regulation_score": domain_scores.get("sensory_regulation"),
                "social_communication_status": domain_statuses.get("social_communication"),
                "language_pragmatics_status": domain_statuses.get("language_pragmatics"),
                "rrb_status": domain_statuses.get("rrb"),
                "sensory_regulation_status": domain_statuses.get("sensory_regulation"),
                "evidence": summary.get("evidence", {}),
                "uncertainty_score": summary.get("uncertainty"),
            }
        except Exception as fallback_error:
            logger.error(f"[AutismAPI] _fetch_model_results fallback failed: {fallback_error}")
            return {}


def _fetch_activity_plan(session_id: str) -> Optional[dict]:
    if session_id in DEMO_ACTIVITY_PLANS:
        return dict(DEMO_ACTIVITY_PLANS[session_id])

    try:
        result = (
            SupabaseService.supabase
            .table("autism_activity_plans")
            .select("*")
            .eq("session_id", session_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else None
    except Exception as e:
        if not _is_missing_relation_error(e):
            logger.error(f"[AutismAPI] _fetch_activity_plan failed: {e}")
            return None

        try:
            summary = _get_legacy_output_summary(session_id)
            fallback_plan = summary.get("activity_plan")
            if isinstance(fallback_plan, dict):
                return fallback_plan
            if isinstance(fallback_plan, list):
                return {"activities": fallback_plan}
            return None
        except Exception as fallback_error:
            logger.error(f"[AutismAPI] _fetch_activity_plan fallback failed: {fallback_error}")
            return None


def _direction_to_legacy_category(direction: str) -> str:
    if direction == "Needs Attention":
        return "HIGH_RISK"
    if direction == "Stable":
        return "MEDIUM_RISK"
    return "LOW_RISK"


def _get_legacy_output_summary(session_id: str) -> dict:
    row = (
        SupabaseService.supabase
        .table("screening_sessions")
        .select("output_summary")
        .eq("id", session_id)
        .single()
        .execute()
    )
    return _coerce_json_dict((row.data or {}).get("output_summary"))


def _coerce_json_dict(raw) -> dict:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            return {}
    return {}
