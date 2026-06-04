"""
autism_protocol_executor.py
============================
Protocol Executor for Early Autism Screening.

Receives a video file (from live recording OR file upload — both treated
the same way), extracts audio internally, runs both analyzers, checks
quality gates, and saves derived features to the DB.

Raw media is NEVER persisted — temp files are deleted after processing.
Only derived features are written to autism_features_metrics.

Usage:
    executor = AutismProtocolExecutor()
    result = await executor.execute(session_id, video_path, task_executions)
"""

import os
import re
from pathlib import Path
from typing import Dict, List, Optional
from loguru import logger

from app.services.media_processing import MediaProcessingService
from app.services.supabase import SupabaseService


# ---------------------------------------------------------------------------
# Quality gate thresholds (from production plan Section 2 & 5)
# ---------------------------------------------------------------------------
QUALITY_GATES = {
    "min_face_visible_pct": 0.50,   # 50% of frames must have a detected face
    "min_session_duration_s": 180,  # 3 minutes minimum (8-12 min expected)
    "max_session_duration_s": 900,  # 15 minutes maximum
}


class AutismProtocolExecutor:
    """
    Orchestrates the full feature extraction pipeline for one screening session.

    Works identically whether the video came from:
      - Live in-app recording
      - File upload from teacher
    """

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------
    async def execute(
        self,
        session_id: str,
        video_path: str,
        task_executions: List[Dict],
        child_metadata: Optional[Dict] = None,
    ) -> Dict:
        """
        Run full feature extraction for a session.

        Args:
            session_id:       autism_screening_sessions.id (UUID)
            video_path:       Absolute path to the temp video file
            task_executions:  List of task dicts with task_name, start_time,
                              end_time, trial_data — from frontend timestamps
            child_metadata:   Optional dict with age_months, language, etc.

        Returns:
            {
              "success": bool,
              "quality_passed": bool,
              "quality_issues": [...],
              "features": { ...all extracted features... },
              "features_metrics_id": UUID of saved DB row
            }
        """
        audio_path: Optional[str] = None

        try:
            logger.info(f"[Executor] Starting protocol execution for session {session_id}")

            # Import analyzers lazily to keep module import lightweight and avoid startup failures.
            from app.services.face_detection import analyze_autism_video
            from app.services.audio_analysis import analyze_autism_audio

            # ── Step 1: Validate video file exists ──────────────────────
            if not Path(video_path).exists():
                return _error_result("Video file not found")

            # ── Step 2: Get video metadata & duration check ──────────────
            metadata = MediaProcessingService.get_video_metadata(video_path)
            if not metadata:
                return _error_result("Could not read video metadata")

            duration = metadata.get("duration", 0)
            fps      = metadata.get("fps", 0)

            logger.info(
                f"[Executor] Video: {duration:.1f}s duration, "
                f"{fps:.1f} FPS, {metadata.get('width')}x{metadata.get('height')}"
            )

            # ── Step 3: Validate task_executions ─────────────────────────
            validated_tasks = _validate_task_executions(task_executions, duration)
            if not validated_tasks:
                return _error_result("No valid task executions provided")

            # ── Step 4: Extract audio from video ─────────────────────────
            logger.info("[Executor] Extracting audio from video...")
            audio_path = MediaProcessingService.extract_audio_from_video(video_path)

            if not audio_path:
                # Audio extraction failed — continue with video-only features
                logger.warning("[Executor] Audio extraction failed, proceeding video-only")

            # ── Step 5: Run video feature extraction ──────────────────────
            logger.info("[Executor] Running autism video analysis...")
            video_features = analyze_autism_video(video_path, validated_tasks, hint_metadata=metadata)

            # ── Step 6: Run audio feature extraction ──────────────────────
            audio_features = {}
            if audio_path and Path(audio_path).exists():
                logger.info("[Executor] Running autism audio analysis...")
                audio_features = analyze_autism_audio(audio_path, validated_tasks)
            else:
                logger.warning("[Executor] Skipping audio analysis — no audio file")
                audio_features = _empty_audio_features()

            # ── Step 7: Check quality gates ───────────────────────────────
            quality_result = _check_quality(
                video_features.get("quality_metrics", {}),
                duration,
                fps,
            )
            logger.info(
                f"[Executor] Quality gate: {'PASSED' if quality_result['passed'] else 'FAILED'} "
                f"— {quality_result['issues'] or 'all checks OK'}"
            )

            # ── Step 8: Merge all features ────────────────────────────────
            merged_features = {
                # Video features
                "head_pose_metrics":          video_features.get("head_pose_metrics", {}),
                "gaze_attention_metrics":     video_features.get("gaze_attention_metrics", {}),
                "gesture_imitation_metrics":  video_features.get("gesture_imitation_metrics", {}),
                "repetitive_motion_metrics":  video_features.get("repetitive_motion_metrics", {}),
                "emotion_regulation_metrics": video_features.get("emotion_regulation_metrics", {}),
                # Audio features
                "vad_timing_metrics":         audio_features.get("vad_timing_metrics", {}),
                "prosody_metrics":            audio_features.get("prosody_metrics", {}),
                "mfcc_features":              audio_features.get("mfcc_features", {}),
                # Session meta
                "quality_metrics":            video_features.get("quality_metrics", {}),
                "video_duration_seconds":     round(duration, 2),
                "video_fps":                  round(fps, 2),
                "task_count":                 len(validated_tasks),
            }

            # ── Step 9: Save features to DB ────────────────────────────────
            features_id = await _save_features_to_db(
                session_id,
                merged_features,
                quality_result,
                child_metadata,
            )

            logger.info(
                f"[Executor] Done — features_metrics_id={features_id}, "
                f"quality={'OK' if quality_result['passed'] else 'WARN'}"
            )

            return {
                "success":             True,
                "quality_passed":      quality_result["passed"],
                "quality_issues":      quality_result["issues"],
                "features":            merged_features,
                "features_metrics_id": features_id,
            }

        except Exception as e:
            logger.error(f"[Executor] Execution failed for session {session_id}: {e}")
            return _error_result(str(e))

        finally:
            # ── Cleanup: delete temp audio file ───────────────────────────
            # The video file is managed by the API layer (deleted after this call)
            if audio_path and Path(audio_path).exists():
                try:
                    os.remove(audio_path)
                    logger.info(f"[Executor] Temp audio deleted: {audio_path}")
                except Exception as e:
                    logger.warning(f"[Executor] Could not delete temp audio: {e}")


# ---------------------------------------------------------------------------
# Save features to autism_features_metrics table
# ---------------------------------------------------------------------------
async def _save_features_to_db(
    session_id: str,
    features: Dict,
    quality_result: Dict,
    child_metadata: Optional[Dict],
) -> Optional[str]:
    """
    Insert a row into autism_features_metrics and return the new row id.
    """
    row = {
        "session_id":                 session_id,
        # Video feature columns
        "head_pose_metrics":          features.get("head_pose_metrics"),
        "gaze_attention_metrics":     features.get("gaze_attention_metrics"),
        "gesture_imitation_metrics":  features.get("gesture_imitation_metrics"),
        "repetitive_motion_metrics":  features.get("repetitive_motion_metrics"),
        "emotion_regulation_metrics": features.get("emotion_regulation_metrics"),
        # Audio feature columns
        "vad_timing_metrics":         features.get("vad_timing_metrics"),
        "prosody_metrics":            features.get("prosody_metrics"),
        "mfcc_features":              features.get("mfcc_features"),
        # Quality + meta
        "quality_metrics":            features.get("quality_metrics"),
        "quality_passed":             quality_result.get("passed", False),
        "quality_issues":             quality_result.get("issues", []),
    }
    dropped_columns: List[str] = []

    while True:
        try:
            result = (
                SupabaseService.supabase
                .table("autism_features_metrics")
                .insert(row)
                .execute()
            )

            if dropped_columns:
                logger.warning(
                    f"[Executor] Saved features after dropping unknown columns: {dropped_columns}"
                )

            if result.data:
                return result.data[0].get("id")

            logger.error("[Executor] DB insert returned no data")
            return None

        except Exception as e:
            missing_column = _extract_missing_column_name(e)
            if missing_column and missing_column in row:
                row.pop(missing_column, None)
                dropped_columns.append(missing_column)
                logger.warning(
                    f"[Executor] Column '{missing_column}' missing in autism_features_metrics; "
                    "retrying insert without it"
                )
                continue

            if _is_missing_relation_error(e):
                logger.warning(
                    "[Executor] autism_features_metrics missing; skipping feature persistence"
                )
                return None

            logger.error(f"[Executor] Failed to save features to DB: {e}")
            return None


# ---------------------------------------------------------------------------
# Validate task_executions from frontend
# ---------------------------------------------------------------------------
def _validate_task_executions(
    task_executions: List[Dict],
    video_duration: float,
) -> List[Dict]:
    """
    Filter out tasks with missing or invalid timestamps.
    If ALL tasks exceed video duration (e.g. short test/upload video),
    rescale timestamps proportionally to fit the actual video duration
    rather than discarding everything.
    """
    required_keys = {"task_name", "start_time", "end_time"}

    # First pass: separate structurally valid from invalid
    parsed, invalid = [], []
    for task in task_executions:
        if not required_keys.issubset(task.keys()):
            logger.warning(f"[Executor] Task missing required keys: {task}")
            invalid.append(task)
            continue
        start = float(task["start_time"])
        end   = float(task["end_time"])
        if start >= end:
            logger.warning(
                f"[Executor] Task '{task['task_name']}' has start >= end "
                f"({start} >= {end}), skipping"
            )
            continue
        parsed.append({**task, "start_time": start, "end_time": end})

    if not parsed:
        return []

    # Check how many fit within video duration (5s tolerance)
    fits = [t for t in parsed if t["end_time"] <= video_duration + 5.0]

    if fits:
        # Normal case: some tasks fit — return only those
        logger.info(f"[Executor] Validated {len(fits)}/{len(task_executions)} task executions")
        return fits

    # All tasks exceed duration — this happens with short upload/test videos
    # Rescale all timestamps proportionally to fit the actual video duration
    max_end = max(t["end_time"] for t in parsed)
    scale   = video_duration / max_end
    rescaled = []
    for t in parsed:
        rescaled_task = {
            **t,
            "start_time": round(t["start_time"] * scale, 3),
            "end_time":   round(t["end_time"]   * scale, 3),
        }
        rescaled.append(rescaled_task)

    logger.warning(
        f"[Executor] All task timestamps exceeded video duration ({video_duration:.1f}s). "
        f"Rescaled {len(rescaled)} tasks by factor {scale:.3f} to fit video. "
        f"This is normal for short upload/test videos."
    )
    logger.info(f"[Executor] Validated {len(rescaled)}/{len(task_executions)} task executions (rescaled)")
    return rescaled


# ---------------------------------------------------------------------------
# Quality gate checker
# ---------------------------------------------------------------------------
def _check_quality(
    quality_metrics: Dict,
    duration_seconds: float,
    fps: float,
) -> Dict:
    """
    Check session-level quality against production plan thresholds.
    Does NOT block processing — the API layer decides whether to proceed.
    Returns passed=True only if all gates pass.
    """
    issues = []

    # Duration check
    if duration_seconds < QUALITY_GATES["min_session_duration_s"]:
        issues.append(
            f"Session too short: {duration_seconds:.0f}s "
            f"(min {QUALITY_GATES['min_session_duration_s']}s)"
        )
    elif duration_seconds > QUALITY_GATES["max_session_duration_s"]:
        issues.append(
            f"Session too long: {duration_seconds:.0f}s "
            f"(max {QUALITY_GATES['max_session_duration_s']}s)"
        )

    # Face visibility check (comes from video quality_metrics)
    face_pct = quality_metrics.get("face_visible_pct", 1.0)
    if face_pct < QUALITY_GATES["min_face_visible_pct"]:
        issues.append(
            f"Face visible only {face_pct:.0%} of session "
            f"(min {QUALITY_GATES['min_face_visible_pct']:.0%})"
        )

    # FPS check
    if fps > 0 and fps < 10.0:
        issues.append(f"Low frame rate: {fps:.1f} FPS (min 10 FPS)")

    return {
        "passed": len(issues) == 0,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _error_result(message: str) -> Dict:
    return {
        "success":             False,
        "quality_passed":      False,
        "quality_issues":      [message],
        "features":            {},
        "features_metrics_id": None,
    }


def _empty_audio_features() -> Dict:
    return {
        "vad_timing_metrics": {"tasks": {}, "overall": {}},
        "prosody_metrics":    {"tasks": {}, "overall": {}},
        "mfcc_features":      {"tasks": {}, "overall": {}},
    }


def _is_missing_relation_error(error: Exception) -> bool:
    text = str(error).lower()
    return (
        "pgrst205" in text
        or "could not find the table" in text
        or "relation does not exist" in text
    )


def _extract_missing_column_name(error: Exception) -> Optional[str]:
    text = str(error)
    patterns = [
        r"could not find the '([^']+)' column",
        r"column ['\"]?([a-zA-Z0-9_]+)['\"]? does not exist",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(1)
    return None
