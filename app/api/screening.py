"""
Screening API Routes – with ML-based risk prediction + emotion-aware fallback
"""

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from typing import List, Dict
import json
import uuid
from loguru import logger

import sys
sys.path.insert(0, '/mnt/project')

from app.models.screening import (
    ScreeningRequest,
    ScreeningResponse,
    CueData
)
from app.services.supabase import SupabaseService
from app.services.media_processing import MediaProcessingService
from app.services.ml_prediction import get_ml_service  # ← NEW: ML service
from app.utils.file_utils import VideoFileContext
from config import Config

router = APIRouter()


def is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
        return True
    except (ValueError, AttributeError):
        return False


# ---------------------------------------------------------------------------
# Main screening endpoint - WITH ML INTEGRATION
# ---------------------------------------------------------------------------
@router.post("/analyze", response_model=ScreeningResponse)
async def analyze_screening(
    video: UploadFile = File(..., description="Video file of child's screening session"),
    child_id: str  = Form(..., description="Child's student_id or UUID"),
    worker_id: str = Form(..., description="Worker's ID or UUID"),
    age_months: int = Form(..., description="Child's age in months"),
    cues: str       = Form(..., description="JSON string of audio cue data"),
    capture_lat: float = Form(..., description="GPS latitude"),
    capture_lng: float = Form(..., description="GPS longitude")
):
    """Analyze screening video – ML prediction with rule-based fallback."""
    try:
        cues_data = json.loads(cues)
        cues_list = [CueData(**cue) for cue in cues_data]

        # ── resolve child UUID ──
        child_uuid = child_id
        if not is_uuid(child_id):
            logger.info(f"Looking up child UUID for student_id: {child_id}")
            child_record = SupabaseService.get_child_by_student_id(child_id)
            if not child_record:
                raise HTTPException(status_code=404, detail=f"Child not found with student_id: {child_id}")
            child_uuid = child_record.get("id")
        else:
            child_record = SupabaseService.get_child_by_id(child_id)
            if not child_record:
                raise HTTPException(status_code=404, detail=f"Child not found with id: {child_id}")
            child_uuid = child_id

        # ── resolve worker UUID ──
        worker_uuid = worker_id
        if not is_uuid(worker_id):
            worker_record = SupabaseService.get_worker_by_worker_id(worker_id)
            if not worker_record:
                raise HTTPException(status_code=404, detail=f"Worker not found with worker_id: {worker_id}")
            worker_uuid = worker_record.get("id")

        request = ScreeningRequest(
            child_id=child_uuid,
            worker_id=worker_uuid,
            age_months=age_months,
            cues=cues_list,
            capture_lat=capture_lat,
            capture_lng=capture_lng
        )

        logger.info(f"Starting screening analysis for child_id: {child_id} (UUID: {child_uuid})")

        # Initialize ML service before any optional DeepFace path runs.
        # DeepFace import can set legacy Keras flags that interfere with TF model loading.
        ml_service = get_ml_service()
        if ml_service.model_loaded:
            logger.info("ML service ready for prediction")
        else:
            logger.warning("ML service not loaded; will use rule-based fallback")

        # Step 1: Save and process the video file
        async with VideoFileContext(video) as video_path:
            logger.info(f"Video saved temporarily: {video_path}")

            # ══════════════════════════════════════════════════════════════
            # STEP 2: Media Processing (video + audio analysis)
            # ══════════════════════════════════════════════════════════════
            processing_results = MediaProcessingService.process_video_complete(
                str(video_path),
                cues=[cue.dict() for cue in request.cues]
            )

            processing_error = processing_results.get("error")
            if processing_error:
                logger.error(f"Media processing error: {processing_error}")
                raise HTTPException(
                    status_code=500,
                    detail=f"Media processing failed: {processing_error}"
                )

            # Extract individual scores from processing results
            speech_score     = processing_results.get("speech_language_score",       0.0)
            attention_score  = processing_results.get("attention_engagement_score",  0.0)
            hearing_score    = processing_results.get("hearing_response_score",      0.0)
            expression_score = processing_results.get("expression_engagement_score", 0.0)
            emotion_profile  = processing_results.get("emotion_profile", {
                "avg_smile": 0.0, "avg_sadness": 0.0,
                "avg_fear": 0.0, "avg_nervousness": 0.0
            })

            # Extract file paths for ML-based prediction
            video_file_path = processing_results.get("video_path")
            audio_file_path = processing_results.get("audio_path")

            logger.info(
                f"All scores – Speech: {speech_score:.3f}, Attention: {attention_score:.3f}, "
                f"Hearing: {hearing_score:.3f}, Expression: {expression_score:.3f}  |  "
                f"Emotions: {emotion_profile}"
            )

            # ══════════════════════════════════════════════════════════════
            # STEP 3: ML-Based Risk Prediction (with rule-based fallback)
            # ══════════════════════════════════════════════════════════════
            final_category = None
            reasons = []
            ml_metadata = {}
            prediction_method = "RULE_BASED"

            # Try ML prediction first
            if video_file_path:
                try:
                    logger.info("🤖 Attempting ML-based risk prediction...")
                    ml_result = ml_service.predict_risk_category(
                        video_file_path,
                        audio_file_path,
                        {
                            "speech_language_score": speech_score,
                            "attention_engagement_score": attention_score,
                            "hearing_response_score": hearing_score,
                            "expression_engagement_score": expression_score,
                            "emotion_profile": emotion_profile,
                        }
                    )

                    if ml_result and ml_result.get("risk_category"):
                        final_category = ml_result["risk_category"]
                        ml_confidence = float(ml_result.get("confidence", 0.0))
                        ml_probabilities = ml_result.get("probabilities", {})
                        method = ml_result.get("method", "RULE_BASED")

                        prediction_method = "ML_MODEL" if method == "ML_MODEL" else "RULE_BASED"
                        ml_metadata = {
                            "ml_confidence": round(ml_confidence, 4),
                            "ml_probabilities": {
                                k: round(v, 4) for k, v in ml_probabilities.items()
                            } if isinstance(ml_probabilities, dict) else {},
                            "prediction_method": prediction_method
                        }

                        # Generate reasons based on resulting category + scores
                        reasons = generate_ml_reasons(
                            final_category,
                            speech_score,
                            attention_score,
                            hearing_score,
                            expression_score,
                            emotion_profile
                        )

                        logger.info(f"✅ Hybrid Prediction: {final_category} (confidence: {ml_confidence:.3f})")
                        if isinstance(ml_probabilities, dict) and ml_probabilities:
                            logger.info(f"   Probabilities: {ml_probabilities}")
                    else:
                        err_msg = ml_result.get("error", "Unknown") if isinstance(ml_result, dict) else "Unknown"
                        logger.warning(f"❌ Prediction failed: {err_msg}")
                        logger.info("Falling back to rule-based categorization...")

                except Exception as e:
                    logger.error(f"❌ ML prediction error: {e}")
                    logger.info("Falling back to rule-based categorization...")

            # Fallback to rule-based if ML didn't work
            if final_category is None:
                logger.info("Using rule-based categorization (emotion-aware)")
                final_category, reasons = categorize_child(
                    speech_score, attention_score, hearing_score,
                    expression_score, emotion_profile
                )
                prediction_method = "RULE_BASED"
                ml_metadata = {"prediction_method": "RULE_BASED"}

            logger.info(f"Final category: {final_category} (method: {prediction_method})")

            # ══════════════════════════════════════════════════════════════
            # STEP 4: Generate AI Recommendations
            # ══════════════════════════════════════════════════════════════
            from app.services.gemini_service import GeminiService

            recommendations_worker_te = GeminiService.generate_worker_recommendations(
                category=final_category,
                reasons=reasons,
                speech_score=speech_score,
                attention_score=attention_score,
                hearing_score=hearing_score,
                age_months=request.age_months
            )
            recommendations_parent_te = GeminiService.generate_parent_recommendations(
                category=final_category,
                reasons=reasons,
                speech_score=speech_score,
                attention_score=attention_score,
                hearing_score=hearing_score,
                age_months=request.age_months
            )
            recommendations_doctor_te = ""
            if final_category == "HIGH_RISK":
                recommendations_doctor_te = GeminiService.generate_doctor_recommendation(
                    category=final_category,
                    reasons=reasons,
                    speech_score=speech_score,
                    attention_score=attention_score,
                    hearing_score=hearing_score,
                    age_months=request.age_months
                )

            # ══════════════════════════════════════════════════════════════
            # STEP 5: Store Results in Database
            # ══════════════════════════════════════════════════════════════
            session_record = SupabaseService.store_screening_session(
                child_id=request.child_id,
                worker_id=request.worker_id,
                age_months=request.age_months,
                speech_score=speech_score,
                attention_score=attention_score,
                hearing_score=hearing_score,
                expression_score=expression_score,
                final_category=final_category,
                top_reasons=reasons,
                output_summary=generate_summary(final_category),
                recommendations_worker_te=recommendations_worker_te,
                recommendations_parent_te=recommendations_parent_te,
                recommendations_doctor_te=recommendations_doctor_te,
                prediction_method=prediction_method,
                capture_lat=request.capture_lat,
                capture_lng=request.capture_lng,
                cues=[cue.dict() for cue in request.cues]
            )
            session_id = session_record.get("id", None)
            logger.info(f"✅ Screening results stored with session_id: {session_id}")
            logger.info(f"   Method: {prediction_method} | Category: {final_category}")

        # ══════════════════════════════════════════════════════════════
        # STEP 6: Return Response
        # ══════════════════════════════════════════════════════════════
        return ScreeningResponse(
            speech_language_score=speech_score,
            attention_engagement_score=attention_score,
            hearing_response_score=hearing_score,
            expression_engagement_score=expression_score,
            final_category=final_category,
            top_reasons=reasons,
            output_summary=generate_summary(final_category),
            recommendations_worker_te=recommendations_worker_te,
            recommendations_parent_te=recommendations_parent_te,
            recommendations_doctor_te=recommendations_doctor_te,
            prediction_method=prediction_method,
            session_id=session_id,
            # ML metadata can be added to response model if needed
            # ml_metadata=ml_metadata  # Optional: add to ScreeningResponse model
        )

    except json.JSONDecodeError:
        logger.error("Failed to parse cues JSON")
        raise HTTPException(status_code=400, detail="Invalid cues format. Must be valid JSON.")
    except HTTPException:
        # Preserve intended 4xx/5xx status codes raised inside the pipeline.
        raise
    except Exception as e:
        logger.error(f"Error during screening analysis: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Screening analysis failed: {str(e)}")


# ---------------------------------------------------------------------------
# Helper: Generate reasons from ML prediction + scores
# ---------------------------------------------------------------------------
def generate_ml_reasons(
    ml_category: str,
    speech_score: float,
    attention_score: float,
    hearing_score: float,
    expression_score: float,
    emotion_profile: Dict
) -> List[str]:
    """
    Generate human-readable reasons based on ML prediction and individual scores.
    This helps explain WHY the ML model made its prediction.
    """
    reasons = []
    
    # For HIGH_RISK predictions
    if ml_category == "HIGH_RISK":
        if speech_score < Config.THRESHOLD_AT_RISK:
            reasons.append("Limited speech responses observed")
        if attention_score < Config.THRESHOLD_AT_RISK:
            reasons.append("Low attention and engagement")
        if hearing_score < Config.THRESHOLD_AT_RISK:
            reasons.append("Delayed response to sound cues")
        
        # Emotion-based concerns
        if emotion_profile.get("avg_fear", 0) > 0.5:
            reasons.append("Sustained anxiety observed during screening")
        if emotion_profile.get("avg_sadness", 0) > 0.5:
            reasons.append("Sustained distress observed during screening")
        
        if not reasons:
            reasons.append("ML model detected developmental concerns requiring attention")
    
    # For HIGH_POTENTIAL predictions
    elif ml_category == "HIGH_POTENTIAL":
        reasons = [
            "Excellent speech clarity",
            "Strong attention and focus",
            "Quick response to auditory cues",
            "Rich facial expression and engagement",
        ]
    
    # For MEDIUM_RISK or LOW_RISK
    else:
        # Check for borderline scores
        if speech_score < 0.6:
            reasons.append("Speech development requires monitoring")
        if attention_score < 0.6:
            reasons.append("Attention patterns require follow-up")
        
        # Shyness pattern
        if (emotion_profile.get("avg_nervousness", 0) > 0.4 and 
            emotion_profile.get("avg_smile", 0) > 0.2):
            if not reasons:
                reasons.append("Age-appropriate development observed – child is shy but engaged")
        
        if not reasons:
            reasons.append("Age-appropriate development observed")
    
    return reasons


# ---------------------------------------------------------------------------
# Results endpoint (unchanged)
# ---------------------------------------------------------------------------
@router.get("/results/{session_id}")
async def get_screening_results(session_id: str):
    try:
        logger.info(f"Fetching screening results for session: {session_id}")
        if not is_uuid(session_id):
            raise HTTPException(status_code=400, detail="Invalid session ID format. Must be a UUID.")

        client = SupabaseService.get_client()
        response = (
            client.table("screening_sessions")
            .select("*")
            .eq("id", session_id)
            .single()
            .execute()
        )
        if not response.data:
            raise HTTPException(status_code=404, detail="Screening session not found")

        return response.data

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching screening results: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch screening results: {str(e)}")


# ---------------------------------------------------------------------------
# RULE-BASED FALLBACK: Emotion-aware categorization
# ---------------------------------------------------------------------------

# ── emotion thresholds (tuned for 3-5 yr screening) ──
FEAR_RISK_THRESHOLD        = 0.50   # sustained fear above this = social-emotional concern
SADNESS_RISK_THRESHOLD     = 0.50   # sustained sadness above this = distress concern
NERVOUSNESS_SHYNESS_THRESH = 0.45   # nervousness above this = likely shy (not delayed)
SMILE_ENGAGED_THRESHOLD    = 0.25   # any meaningful smiling = child is socially engaged
EXPRESSION_HIGH            = 0.45   # expression engagement score above this = expressive
BORDERLINE_BAND            = 0.15   # how far below AT_RISK threshold counts as "borderline"


def categorize_child(
    speech_score:     float,
    attention_score:  float,
    hearing_score:    float,
    expression_score: float = 0.5,
    emotion_profile:  Dict  = None
) -> tuple[str, List[str]]:
    """
    RULE-BASED categorization (fallback when ML is unavailable).
    
    Categorize into LOW_RISK | MEDIUM_RISK | HIGH_RISK.

    Decision flow:
    1. Primary score checks (speech/attention/hearing < AT_RISK threshold)
    2. Emotion-based risk flags (sustained fear or sadness)
    3. Shyness mitigation – nervousness + smile pattern softens borderline flags
    4. Final category gate (AT_RISK if hard flags remain; HIGH_POTENTIAL if all high)
    """
    if emotion_profile is None:
        emotion_profile = {
            "avg_smile": 0.0, "avg_sadness": 0.0,
            "avg_fear": 0.0, "avg_nervousness": 0.0
        }

    avg_smile       = emotion_profile.get("avg_smile",       0.0)
    avg_sadness     = emotion_profile.get("avg_sadness",     0.0)
    avg_fear        = emotion_profile.get("avg_fear",        0.0)
    avg_nervousness = emotion_profile.get("avg_nervousness", 0.0)

    reasons: List[str] = [] 

    # ── 1. Primary score checks ──
    if speech_score < Config.THRESHOLD_AT_RISK:
        reasons.append("Limited speech responses observed")
    if attention_score < Config.THRESHOLD_AT_RISK:
        reasons.append("Low attention and engagement")
    if hearing_score < Config.THRESHOLD_AT_RISK:
        reasons.append("Delayed response to sound cues")

    # ── 2. Emotion-based risk flags ──
    if avg_fear > FEAR_RISK_THRESHOLD:
        reasons.append("Sustained anxiety observed during screening")
        logger.info(f"Fear flag triggered: avg_fear={avg_fear:.2f}")

    if avg_sadness > SADNESS_RISK_THRESHOLD:
        reasons.append("Sustained distress observed during screening")
        logger.info(f"Sadness flag triggered: avg_sadness={avg_sadness:.2f}")

    # ── 3. Shyness mitigation ──
    is_shy_pattern = (
        avg_nervousness >= NERVOUSNESS_SHYNESS_THRESH and
        (avg_smile >= SMILE_ENGAGED_THRESHOLD or expression_score >= EXPRESSION_HIGH)
    )

    if is_shy_pattern:
        logger.info(
            f"Shyness pattern detected: nerv={avg_nervousness:.2f} "
            f"smile={avg_smile:.2f} expr={expression_score:.2f}"
        )
        softened = []
        for reason in reasons:
            if (reason == "Limited speech responses observed" and
                    speech_score >= Config.THRESHOLD_AT_RISK - BORDERLINE_BAND):
                logger.info("Softened 'limited speech' – shyness pattern")
                continue
            if (reason == "Low attention and engagement" and
                    attention_score >= Config.THRESHOLD_AT_RISK - BORDERLINE_BAND):
                logger.info("Softened 'low attention' – shyness pattern")
                continue
            softened.append(reason)
        reasons = softened

    # ── 4. Final category decision ──
    severe_flags = 0
    moderate_flags = 0

    score_map = {
        "speech": speech_score,
        "attention": attention_score,
        "hearing": hearing_score,
        "expression": expression_score,
    }
    for _, value in score_map.items():
        if value < 0.30:
            severe_flags += 1
        elif value < Config.THRESHOLD_AT_RISK:
            moderate_flags += 1

    if avg_fear > 0.65 or avg_sadness > 0.65:
        severe_flags += 1
    elif avg_fear > FEAR_RISK_THRESHOLD or avg_sadness > SADNESS_RISK_THRESHOLD:
        moderate_flags += 1

    # If shyness is clearly present, reduce one moderate flag to avoid over-penalising shy children.
    if is_shy_pattern and moderate_flags > 0:
        moderate_flags -= 1

    if severe_flags >= 1 or moderate_flags >= 3:
        return "HIGH_RISK", reasons if reasons else ["Multiple developmental concerns observed"]

    if moderate_flags >= 1:
        if not reasons:
            reasons = ["Some developmental indicators require attention and follow-up"]
        return "MEDIUM_RISK", reasons

    # HIGH_POTENTIAL gate
    if (speech_score     >= Config.THRESHOLD_HIGH_POTENTIAL and
        attention_score  >= Config.THRESHOLD_HIGH_POTENTIAL and
        hearing_score    >= Config.THRESHOLD_HIGH_POTENTIAL and
        expression_score >= Config.THRESHOLD_HIGH_POTENTIAL):
        reasons = [
            "Excellent speech clarity",
            "Strong attention and focus",
            "Quick response to auditory cues",
            "Rich facial expression and engagement",
        ]
        return "LOW_RISK", reasons

    # Default LOW_RISK
    if not reasons:
        if is_shy_pattern:
            reasons = ["Age-appropriate development observed – child is shy but engaged"]
        else:
            reasons = ["Age-appropriate development observed"]
    return "LOW_RISK", reasons


def generate_summary(category: str) -> str:
    summaries = {
        "LOW_RISK":    "Child shows age-appropriate developmental progress",
        "MEDIUM_RISK": "Some developmental indicators require attention and follow-up",
        "HIGH_RISK":   "Some developmental indicators require attention and follow-up",
    }
    return summaries.get(category, "Developmental screening completed")


@router.get("/health")
async def health_check():
    return {"status": "healthy", "service": "screening"}
