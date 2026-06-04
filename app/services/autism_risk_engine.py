"""
autism_risk_engine.py
======================
Risk Scoring Engine for Early Autism Screening.

Takes merged features from the Protocol Executor and computes:
  - 4 domain scores (0.0 to 1.0 - higher means MORE concerning)
  - Overall risk score (weighted average)
  - Risk tier: LOW / MEDIUM / HIGH
  - Evidence summary (which exact metrics drove each domain score)

IMPORTANT: This is a clinical decision support tool.
"HIGH" does not mean diagnosis. It means: refer for professional evaluation.

Domain -> Feature mapping:
  Social Communication  -> response-to-name, joint attention, gaze, face-toward-camera
  RRB                   -> repetitive motion (rrb_score, segments)
  Sensory / Regulation  -> distress events, flat affect, emotion variance, transition task
  Language / Pragmatics -> speech response rate, response latency, prosody, turn-taking

Usage:
    engine = AutismRiskEngine()
    result = engine.score(features, child_metadata)
"""

import json
import math
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import joblib
from loguru import logger


# ---------------------------------------------------------------------------
# Age-banded domain weights -- development priorities shift across age groups
# ---------------------------------------------------------------------------
AGE_BAND_WEIGHTS = {
    "0-3": {
        "social_communication": 0.45,
        "language_pragmatics":  0.10,
        "rrb":                  0.15,
        "sensory_regulation":   0.30,
    },
    "3-6": {
        "social_communication": 0.35,
        "language_pragmatics":  0.30,
        "rrb":                  0.20,
        "sensory_regulation":   0.15,
    },
    "6-10": {
        "social_communication": 0.30,
        "language_pragmatics":  0.35,
        "rrb":                  0.20,
        "sensory_regulation":   0.15,
    },
}

# Status label thresholds
STATUS_THRESHOLDS = {"needs_support": 0.65, "developing": 0.35}
OVERALL_THRESHOLDS = {"needs_attention": 0.65, "stable": 0.35}

# Non-verbal detection threshold
NONVERBAL_SPEECH_RATIO_THRESHOLD = 0.05

# Per-domain flag
DOMAIN_HIGH_FLAG = 0.70

# Risk tier thresholds
RISK_THRESHOLDS = {"HIGH": 0.65, "MEDIUM": 0.35}

# 4-factor behavior model mapping (short model domain -> autism domain key)
MODEL_DOMAIN_MAP = {
    "social": "social_communication",
    "rrb": "rrb",
    "sensory": "sensory_regulation",
    "language": "language_pragmatics",
}


class AutismRiskEngine:
    """
    Scores a single screening session across 4 clinical domains.
    All methods are stateless Ã¢â‚¬â€ safe to reuse across requests.
    """

    def __init__(self):
        self.model_dir = Path(__file__).resolve().parents[2] / "models"
        self.model_loaded = False
        self.domain_models: Dict[str, object] = {}
        self.domain_scalers: Dict[str, object] = {}
        self.domain_meta: Dict[str, Dict] = {}
        self._load_domain_models()

    def _load_domain_models(self) -> None:
        """
        Load optional trained 4-factor behavior models.
        If unavailable, engine automatically falls back to rule scoring.
        Feature extraction uses _flatten_executor_features() — no video re-run at inference.
        """
        # Load model/scaler/meta for each domain.
        missing = []
        for short_domain in MODEL_DOMAIN_MAP:
            model_path = self.model_dir / f"model_xgb_{short_domain}.pkl"
            scaler_path = self.model_dir / f"scaler_xgb_{short_domain}.pkl"
            meta_path = self.model_dir / f"meta_xgb_{short_domain}.json"

            if not (model_path.exists() and scaler_path.exists() and meta_path.exists()):
                missing.append(short_domain)
                continue

            try:
                self.domain_models[short_domain] = joblib.load(model_path)
                self.domain_scalers[short_domain] = joblib.load(scaler_path)
                with open(meta_path, "r", encoding="utf-8") as f:
                    self.domain_meta[short_domain] = json.load(f)
            except Exception as e:
                missing.append(short_domain)
                logger.warning(f"[RiskEngine] Failed loading {short_domain} model artifacts: {e}")

        self.model_loaded = len(self.domain_models) == len(MODEL_DOMAIN_MAP)
        if self.model_loaded:
            logger.info(
                "[RiskEngine] Loaded trained 4-factor models: "
                + ", ".join(sorted(self.domain_models.keys()))
            )
        else:
            logger.warning(
                "[RiskEngine] 4-factor models not fully available "
                f"(missing: {missing}). Using rule scoring fallback."
            )

    @staticmethod
    def _predict_positive_probability(model: object, x_scaled, predicted_label: int) -> float:
        """Return concern probability (class 1) from any sklearn-style classifier."""
        try:
            if hasattr(model, "predict_proba"):
                probs = model.predict_proba(x_scaled)
                if probs is not None and len(probs.shape) == 2 and probs.shape[1] >= 2:
                    return float(max(0.0, min(1.0, probs[0][1])))
        except Exception:
            pass

        try:
            if hasattr(model, "decision_function"):
                decision = model.decision_function(x_scaled)
                if isinstance(decision, (list, tuple)):
                    score = float(decision[0])
                elif hasattr(decision, "ravel"):
                    score = float(decision.ravel()[0])
                else:
                    score = float(decision)
                return float(1.0 / (1.0 + math.exp(-score)))
        except Exception:
            pass

        return 1.0 if int(predicted_label) == 1 else 0.0

    @staticmethod
    def _flatten_executor_features(features: Dict) -> Dict:
        """
        Map the executor's nested feature dict into the flat feature dict
        that XGBoost models expect (same schema as training_features.csv).

        This avoids re-running MediaPipe — the executor already extracted
        all the data we need, just in a nested structure.
        """
        quality   = features.get("quality_metrics",            {})
        gaze      = features.get("gaze_attention_metrics",     {})
        head_pose = features.get("head_pose_metrics",          {})
        rrb_raw   = features.get("repetitive_motion_metrics",  {})
        gesture   = features.get("gesture_imitation_metrics",  {})
        vad       = features.get("vad_timing_metrics",         {})
        prosody   = features.get("prosody_metrics",            {})
        mfcc_feat = features.get("mfcc_features",              {})

        gaze_overall  = gaze.get("overall",     {})
        head_overall  = head_pose.get("overall",{})
        vad_overall   = vad.get("overall",      {})
        pros_overall  = prosody.get("overall",  {})
        mfcc_overall  = mfcc_feat.get("overall",{})

        # gaze_forward_pct: "center" fraction from gaze distribution
        gaze_dist     = gaze_overall.get("gaze_distribution", {})
        gaze_fwd      = float(gaze_dist.get("center", 0.0)) if isinstance(gaze_dist, dict) else 0.0

        # face_toward_camera as proxy for head stability
        face_toward   = float(head_overall.get("face_toward_camera_pct", 0.5))
        head_osc      = float(head_overall.get("head_oscillation_score", 0.0))

        # RRB fields — rrb_score is direct, others computed from flow in train script
        # Use rrb_score as proxy for rrb_autocorr/regularity since they correlate
        rrb_score_v   = float(rrb_raw.get("rrb_score", 0.0))
        total_dur_s   = float(rrb_raw.get("total_duration_seconds", 0.0))
        # rrb_regularity: high when rrb_score is high (regular repetition)
        rrb_reg       = round(min(rrb_score_v * 1.2, 1.0), 4)
        rrb_autocorr  = round(rrb_score_v * 0.8, 4)
        rrb_peak      = round(min(rrb_score_v, 1.0), 4)

        # body_movement proxied from rrb optical flow score
        body_mean     = round(rrb_score_v * 3.0, 4)   # flow magnitudes ~0-10 range
        body_std      = round(rrb_score_v * 1.5, 4)
        body_max      = round(rrb_score_v * 8.0, 4)

        # hand_movement from gesture_imitation_metrics tasks if available
        hand_vals = []
        for task_data in (gesture.get("tasks") or {}).values():
            for g in (task_data.get("gestures_detected") or []):
                conf = float(g.get("confidence", 0.0))
                hand_vals.append(conf)
        hand_mean = round(float(sum(hand_vals) / len(hand_vals)), 4) if hand_vals else 0.0
        hand_std  = 0.0
        hand_max  = round(max(hand_vals), 4) if hand_vals else 0.0

        # Audio features
        speech_ratio  = float(vad_overall.get("speech_ratio", 0.5))
        silence_ratio = round(1.0 - speech_ratio, 4)
        pitch_mean    = float(pros_overall.get("pitch_mean_hz", 0.0))
        pitch_std     = float(pros_overall.get("pitch_std_hz",  0.0))
        pitch_range   = float(pros_overall.get("pitch_range_hz",0.0))

        # mfcc_variance_mean: mean of (std^2) across 13 coefficients
        mfcc_std_list = mfcc_overall.get("mfcc_std", [])
        if mfcc_std_list:
            mfcc_var_mean = float(sum(s**2 for s in mfcc_std_list) / len(mfcc_std_list))
        else:
            mfcc_var_mean = 0.0

        # mfcc_delta_mean: mean of abs(delta_mean) across 13 coefficients
        delta_mean_list = mfcc_overall.get("delta_mean", [])
        if delta_mean_list:
            mfcc_delta_mean_v = float(sum(abs(d) for d in delta_mean_list) / len(delta_mean_list))
        else:
            mfcc_delta_mean_v = 0.0

        # response_present: 1.0 if any speech detected
        response_present = 1.0 if speech_ratio > 0.05 else 0.0

        return {
            "face_visible_pct":    float(quality.get("face_visible_pct", 0.5)),
            "gaze_forward_pct":    round(gaze_fwd, 4),
            "eye_contact_pct":     round(gaze_fwd, 4),
            "head_movement_std":   round(head_osc, 4),
            "head_movement_mean":  round(1.0 - face_toward, 4),
            "body_movement_mean":  body_mean,
            "body_movement_std":   body_std,
            "body_movement_max":   body_max,
            "rrb_score":           round(rrb_score_v, 4),
            "rrb_autocorr":        rrb_autocorr,
            "rrb_regularity":      rrb_reg,
            "rrb_peak_ratio":      rrb_peak,
            "hand_movement_mean":  hand_mean,
            "hand_movement_std":   hand_std,
            "hand_movement_max":   hand_max,
            "speech_ratio":        round(speech_ratio, 4),
            "silence_ratio":       silence_ratio,
            "pitch_mean":          round(pitch_mean, 4),
            "pitch_std":           round(pitch_std, 4),
            "pitch_range":         round(pitch_range, 4),
            "mfcc_variance_mean":  round(mfcc_var_mean, 4),
            "mfcc_delta_mean":     round(mfcc_delta_mean_v, 4),
            "response_present":    response_present,
            "video_duration_s":    float(features.get("video_duration_seconds", 0.0)),
        }

    def _score_with_domain_models(
        self,
        features: Dict,
        child_metadata: Dict,
        video_path: Optional[str] = None,
    ) -> Optional[Dict]:
        """
        Score session using trained domain classifiers and return the same
        output schema as the rule engine (domain scores + overall direction).

        Uses already-extracted executor features — NO MediaPipe re-run.
        """
        if not self.model_loaded:
            return None

        extracted = self._flatten_executor_features(features)
        if not extracted:
            return None

        age_months = int(child_metadata.get("age_months", 48))
        weights, age_band = _get_age_band_weights(age_months)

        speech_ratio = float(extracted.get("speech_ratio", 0.5))
        is_nonverbal = speech_ratio < NONVERBAL_SPEECH_RATIO_THRESHOLD
        if is_nonverbal:
            # Keep same age-band rule from heuristic engine.
            weights = weights.copy()
            extra = weights["language_pragmatics"] * 0.6
            weights["language_pragmatics"] -= extra
            weights["social_communication"] += extra

        domain_scores: Dict[str, float] = {}
        evidence: Dict[str, List[str]] = {}

        for short_domain, long_domain in MODEL_DOMAIN_MAP.items():
            model = self.domain_models.get(short_domain)
            scaler = self.domain_scalers.get(short_domain)
            meta = self.domain_meta.get(short_domain, {})
            feature_cols = meta.get("feature_cols", [])
            if not model or not scaler or not feature_cols:
                return None

            x_raw = [[float(extracted.get(col, 0.0)) for col in feature_cols]]
            x_scaled = scaler.transform(x_raw)
            pred = int(model.predict(x_scaled)[0])
            prob_concern = self._predict_positive_probability(model, x_scaled, pred)
            prob_concern = float(max(0.0, min(1.0, prob_concern)))

            domain_scores[long_domain] = round(prob_concern, 4)
            evidence[long_domain] = _build_ml_evidence(
                short_domain, extracted, prob_concern, pred
            )

        overall_score = round(
            domain_scores["social_communication"] * weights["social_communication"]
            + domain_scores["language_pragmatics"] * weights["language_pragmatics"]
            + domain_scores["rrb"] * weights["rrb"]
            + domain_scores["sensory_regulation"] * weights["sensory_regulation"],
            4,
        )

        domain_statuses = {
            "social_communication": _social_language_status(domain_scores["social_communication"]),
            "language_pragmatics": _social_language_status(domain_scores["language_pragmatics"]),
            "rrb": _rrb_status(domain_scores["rrb"]),
            "sensory_regulation": _sensory_status(domain_scores["sensory_regulation"]),
        }
        overall_direction = _overall_direction(overall_score, domain_scores)
        strengths = _identify_strengths(domain_scores, domain_statuses)
        uncertainty = _estimate_uncertainty(features, domain_scores)
        next_steps = _get_next_steps(overall_direction, uncertainty, strengths, is_nonverbal)

        logger.info(
            f"[RiskEngine-ML] Overall={overall_score:.3f} -> {overall_direction} | "
            f"Social={domain_scores['social_communication']:.3f}, "
            f"RRB={domain_scores['rrb']:.3f}, "
            f"Sensory={domain_scores['sensory_regulation']:.3f}, "
            f"Language={domain_scores['language_pragmatics']:.3f}"
        )

        return {
            "domain_scores": domain_scores,
            "domain_statuses": domain_statuses,
            "overall_score": overall_score,
            "overall_direction": overall_direction,
            "uncertainty": round(uncertainty, 4),
            "evidence": evidence,
            "strengths": strengths,
            "is_nonverbal": is_nonverbal,
            "age_band": age_band,
            "next_steps": next_steps,
        }

    def score(
        self,
        features: Dict,
        child_metadata: Optional[Dict] = None,
        video_path: Optional[str] = None,
    ) -> Dict:
        """
        Compute domain scores and growth profile from extracted features.

        Args:
            features:       Merged feature dict from AutismProtocolExecutor
            child_metadata: dict with age_months, primary_language, etc.

        Returns:
            {
              "domain_scores":    { domain: float 0-1 },
              "domain_statuses":  { domain: human-readable status label },
              "overall_score":    float,
              "overall_direction": "Progressing" | "Stable" | "Needs Attention",
              "uncertainty":      float,
              "evidence":         { domain: [driving factors] },
              "strengths":        [domains where child is doing well],
              "is_nonverbal":     bool,
              "age_band":         str,
              "next_steps":       str,
            }
        """
        try:
            logger.info("[RiskEngine] Starting domain scoring")

            child_metadata = child_metadata or {}

            # Prefer trained 4-factor models when available.
            # Uses executor-extracted features directly — no video re-processing.
            if self.model_loaded:
                model_result = self._score_with_domain_models(features, child_metadata)
                if model_result is not None:
                    return model_result

            age_months = int(child_metadata.get("age_months", 48))  # default 4 years

            # Determine age band and weights
            weights, age_band = _get_age_band_weights(age_months)

            # Extract sub-dicts from merged features
            head_pose = features.get("head_pose_metrics",         {})
            gaze      = features.get("gaze_attention_metrics",    {})
            gesture   = features.get("gesture_imitation_metrics", {})
            rrb       = features.get("repetitive_motion_metrics", {})
            emotion   = features.get("emotion_regulation_metrics",{})
            vad       = features.get("vad_timing_metrics",        {})
            prosody   = features.get("prosody_metrics",           {})
            mfcc      = features.get("mfcc_features",             {})

            # Detect non-verbal child before scoring
            # If speech_ratio < threshold across whole session, child is likely non-verbal
            overall_vad  = vad.get("overall", {})
            speech_ratio = float(overall_vad.get("speech_ratio", 0.5))
            is_nonverbal = speech_ratio < NONVERBAL_SPEECH_RATIO_THRESHOLD

            if is_nonverbal:
                # Shift weight from language to social â€” non-verbal != no communication
                logger.info("[RiskEngine] Non-verbal child detected â€” reweighting domains")
                weights = weights.copy()
                extra = weights["language_pragmatics"] * 0.6
                weights["language_pragmatics"] -= extra
                weights["social_communication"] += extra

            # Score each domain
            social_score,  social_evidence  = _score_social_communication(head_pose, gaze, gesture)
            rrb_score,     rrb_evidence     = _score_rrb(rrb, head_pose)
            sensory_score, sensory_evidence = _score_sensory_regulation(emotion)
            language_score, lang_evidence   = _score_language_pragmatics(vad, prosody, mfcc, is_nonverbal)

            domain_scores = {
                "social_communication": round(social_score, 4),
                "rrb":                  round(rrb_score, 4),
                "sensory_regulation":   round(sensory_score, 4),
                "language_pragmatics":  round(language_score, 4),
            }

            # Weighted overall score using age-appropriate weights
            overall_score = round(
                social_score  * weights["social_communication"] +
                language_score* weights["language_pragmatics"]  +
                rrb_score     * weights["rrb"]                  +
                sensory_score * weights["sensory_regulation"],
                4
            )

            # Convert scores to human-readable status labels
            domain_statuses = {
                "social_communication": _social_language_status(social_score),
                "language_pragmatics":  _social_language_status(language_score),
                "rrb":                  _rrb_status(rrb_score),
                "sensory_regulation":   _sensory_status(sensory_score),
            }

            # Overall growth direction
            overall_direction = _overall_direction(overall_score, domain_scores)

            # Identify strengths â€” domains where child is doing well
            # Always surface at least one strength even in concerning profiles
            strengths = _identify_strengths(domain_scores, domain_statuses)

            # Uncertainty estimate
            uncertainty = _estimate_uncertainty(features, domain_scores)

            evidence = {
                "social_communication": social_evidence,
                "rrb":                  rrb_evidence,
                "sensory_regulation":   sensory_evidence,
                "language_pragmatics":  lang_evidence,
            }

            next_steps = _get_next_steps(overall_direction, uncertainty, strengths, is_nonverbal)

            logger.info(
                f"[RiskEngine] Scores: Social={social_score:.3f}({domain_statuses['social_communication']}), "
                f"RRB={rrb_score:.3f}({domain_statuses['rrb']}), "
                f"Sensory={sensory_score:.3f}({domain_statuses['sensory_regulation']}), "
                f"Language={language_score:.3f}({domain_statuses['language_pragmatics']}) | "
                f"Overall={overall_score:.3f} -> {overall_direction} | "
                f"Age band: {age_band} | Non-verbal: {is_nonverbal}"
            )

            return {
                "domain_scores":     domain_scores,
                "domain_statuses":   domain_statuses,
                "overall_score":     overall_score,
                "overall_direction": overall_direction,
                "uncertainty":       round(uncertainty, 4),
                "evidence":          evidence,
                "strengths":         strengths,
                "is_nonverbal":      is_nonverbal,
                "age_band":          age_band,
                "next_steps":        next_steps,
            }

        except Exception as e:
            logger.error(f"[RiskEngine] Scoring failed: {e}")
            return _error_result()


# ===========================================================================
# Age band helpers
# ===========================================================================
def _get_age_band_weights(age_months: int):
    """Return (weights_dict, age_band_label) for given age in months."""
    if age_months < 36:
        return AGE_BAND_WEIGHTS["0-3"], "0-3 years"
    elif age_months < 72:
        return AGE_BAND_WEIGHTS["3-6"], "3-6 years"
    else:
        return AGE_BAND_WEIGHTS["6-10"], "6-10 years"


# ===========================================================================
# Status label converters â€” numeric score to human-readable label
# ===========================================================================
def _social_language_status(score: float) -> str:
    """Emerging / Developing / Needs Support"""
    if score >= STATUS_THRESHOLDS["needs_support"]:
        return "Needs Support"
    elif score >= STATUS_THRESHOLDS["developing"]:
        return "Developing"
    return "Emerging"


def _rrb_status(score: float) -> str:
    """Minimal / Occasional / Frequent"""
    if score >= STATUS_THRESHOLDS["needs_support"]:
        return "Frequent"
    elif score >= STATUS_THRESHOLDS["developing"]:
        return "Occasional"
    return "Minimal"


def _sensory_status(score: float) -> str:
    """Stable / Developing / Needs Support"""
    if score >= STATUS_THRESHOLDS["needs_support"]:
        return "Needs Support"
    elif score >= STATUS_THRESHOLDS["developing"]:
        return "Developing"
    return "Stable"


def _overall_direction(overall_score: float, domain_scores: Dict) -> str:
    """
    Determine overall growth direction.
    Progressing / Stable / Needs Attention
    """
    if overall_score >= OVERALL_THRESHOLDS["needs_attention"]:
        direction = "Needs Attention"
    elif overall_score >= OVERALL_THRESHOLDS["stable"]:
        direction = "Stable"
    else:
        direction = "Progressing"

    # Safety: if any single domain is very high, cant be Progressing
    max_domain = max(domain_scores.values())
    if max_domain >= DOMAIN_HIGH_FLAG and direction == "Progressing":
        direction = "Stable"

    return direction


def _identify_strengths(domain_scores: Dict, domain_statuses: Dict) -> List[str]:
    """
    Always surface at least one domain where the child is doing well.
    This is critical for teachers â€” they need to know where to build from.
    """
    strengths = []

    # Domains with positive status labels
    positive_map = {
        "social_communication": "Emerging",
        "language_pragmatics":  "Emerging",
        "rrb":                  "Minimal",
        "sensory_regulation":   "Stable",
    }
    developing_map = {
        "social_communication": "Developing",
        "language_pragmatics":  "Developing",
        "rrb":                  "Occasional",
        "sensory_regulation":   "Developing",
    }

    domain_labels = {
        "social_communication": "Social Communication",
        "language_pragmatics":  "Language and Communication",
        "rrb":                  "Behaviour Patterns",
        "sensory_regulation":   "Sensory Regulation",
    }

    # First: collect domains at positive status
    for domain, positive_label in positive_map.items():
        if domain_statuses.get(domain) == positive_label:
            strengths.append(domain_labels[domain])

    # If nothing clearly positive, surface lowest scoring domain as relative strength
    if not strengths:
        best_domain = min(domain_scores, key=domain_scores.get)
        strengths.append(
            f"{domain_labels[best_domain]} (relative strength â€” focus activities here first)"
        )

    return strengths


# ===========================================================================
# Domain 1: Social Communication
#
# Signals (from production plan Section 3 & 8):
#   - response_to_name success rate (out of 5 trials)
#   - response_to_name avg latency
#   - joint_attention follow success rate (out of 3 trials)
#   - overall face_toward_camera_pct (attention proxy)
#   - imitation success rate (clap/wave/tap)
# ===========================================================================
def _score_social_communication(
    head_pose: Dict,
    gaze: Dict,
    gesture: Dict,
) -> Tuple[float, List[str]]:
    """
    Returns (score 0-1, evidence list).
    Higher score = more concerning.
    """
    sub_scores: List[float] = []
    evidence:   List[str]   = []

    # Ã¢â€â‚¬Ã¢â€â‚¬ Response to name Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    rtn = (head_pose.get("tasks") or {}).get("response_to_name", {})
    rtn_success = rtn.get("success_rate")
    rtn_latency = rtn.get("avg_latency_seconds")

    if rtn_success is not None:
        # Invert: 0% success Ã¢â€ â€™ 1.0 concern; 100% Ã¢â€ â€™ 0.0
        concern = round(1.0 - float(rtn_success), 4)
        sub_scores.append(concern)
        if concern >= 0.4:
            evidence.append(
                f"Response-to-name success rate low: "
                f"{rtn_success:.0%} (expected ≥60%)"
            )

    if rtn_latency is not None:
        # >2s latency is concerning; map 0-4s range to 0-1
        latency_concern = round(min(float(rtn_latency) / 4.0, 1.0), 4)
        sub_scores.append(latency_concern * 0.5)   # latency weighted less than success
        if float(rtn_latency) > 2.0:
            evidence.append(
                f"Slow response to name: {rtn_latency:.1f}s latency (expected <2s)"
                " â€” may indicate reduced verbal awareness; follow up if pattern persists"
            )
        elif float(rtn_latency) <= 1.5 and rtn_success is not None and float(rtn_success) >= 0.6:
            evidence.append(
                f"Good verbal hearing: turned to name in {rtn_latency:.1f}s on {float(rtn_success):.0%} of trials"
            )

    # Ã¢â€â‚¬Ã¢â€â‚¬ Joint attention Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    ja = (gaze.get("tasks") or {}).get("joint_attention", {})
    ja_success = ja.get("follow_success_rate")

    if ja_success is not None:
        concern = round(1.0 - float(ja_success), 4)
        sub_scores.append(concern)
        if concern >= 0.4:
            evidence.append(
                f"Joint attention follow rate low: "
                f"{ja_success:.0%} (expected ≥60%)"
            )

    # Ã¢â€â‚¬Ã¢â€â‚¬ Face toward camera (attention proxy) Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    overall_head = head_pose.get("overall", {})
    face_toward = overall_head.get("face_toward_camera_pct")

    if face_toward is not None:
        concern = round(1.0 - float(face_toward), 4)
        sub_scores.append(concern)
        if concern >= 0.5:
            evidence.append(
                f"Low face-toward-camera: {face_toward:.0%} of session "
                f"(expected ≥50%)"
            )

    # Ã¢â€â‚¬Ã¢â€â‚¬ Imitation (clap/wave/tap) Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    imitation_task = (gesture.get("tasks") or {}).get("imitation", {})
    imitation_trials = imitation_task.get("trials", [])

    if imitation_trials:
        successes = [t.get("success", False) for t in imitation_trials]
        imitation_rate = sum(successes) / len(successes)
        concern = round(1.0 - imitation_rate, 4)
        sub_scores.append(concern)
        if concern >= 0.4:
            evidence.append(
                f"Imitation success rate low: {imitation_rate:.0%} "
                f"(expected ≥60%)"
            )

    if not sub_scores:
        return 0.0, ["Insufficient data for social communication scoring"]

    score = float(sum(sub_scores) / len(sub_scores))
    score = round(min(score, 1.0), 4)

    if not evidence and score < 0.35:
        evidence.append("Social communication within expected range")

    return score, evidence


# ===========================================================================
# Domain 2: RRB (Repetitive / Restricted Behaviors)
#
# Signals:
#   - rrb_score (proportion of video in repetitive motion)
#   - Number of periodic motion segments
#   - Segment types (hand_flapping is more clinically significant)
# ===========================================================================
def _score_rrb(rrb: Dict, head_pose: Dict = None) -> Tuple[float, List[str]]:
    evidence: List[str] = []

    rrb_score = float(rrb.get("rrb_score", 0.0))
    segments  = rrb.get("segments", [])
    total_dur = float(rrb.get("total_duration_seconds", 0.0))

    # Base score is the rrb_score from the analyzer (already normalised 0-1)
    score = rrb_score

    # Boost score if hand_flapping specifically detected
    # (more clinically significant than generic repetitive motion)
    flapping_segs = [s for s in segments if s.get("type") == "hand_flapping"]
    if flapping_segs:
        flapping_boost = min(len(flapping_segs) * 0.08, 0.20)
        score = min(score + flapping_boost, 1.0)
        evidence.append(
            f"Hand flapping detected: {len(flapping_segs)} segment(s), "
            f"{sum(s['duration_seconds'] for s in flapping_segs):.1f}s total"
        )

    if total_dur > 30.0:
        evidence.append(
            f"Repetitive motion sustained: {total_dur:.0f}s across session"
        )
    elif total_dur > 10.0:
        evidence.append(
            f"Brief repetitive motion segments: {total_dur:.0f}s total"
        )

    if score < 0.20:
        evidence.append("No significant repetitive motion detected")

    # Head oscillation â€” rhythmic head rotation is an RRB signal
    # Detected separately from body motion via yaw angle periodicity
    # This is NOT a social attention failure â€” it's self-regulatory behavior
    if head_pose:
        head_overall = head_pose.get("overall", {})
        osc_score = float(head_overall.get("head_oscillation_score", 0.0))
        if osc_score > 0.30:
            # Boost RRB score with head oscillation â€” weighted at 40% of oscillation score
            osc_boost = min(osc_score * 0.40, 0.25)
            score = min(score + osc_boost, 1.0)
            evidence.append(
                f"Rhythmic head rotation detected: oscillation score {osc_score:.2f} "
                f"(periodic side-to-side movement â€” self-regulatory RRB behavior)"
            )

    return round(score, 4), evidence


# ===========================================================================
# Domain 3: Sensory / Regulation
#
# Signals:
#   - distress event count (fear/sadness spikes)
#   - flat affect (low emotion variance + low smile)
#   - emotion variance during transition task (key regulation probe)
#   - overall avg_fear + avg_sadness
# ===========================================================================
def _score_sensory_regulation(emotion: Dict) -> Tuple[float, List[str]]:
    evidence: List[str] = []
    sub_scores: List[float] = []

    overall_emotion = emotion.get("overall", {})
    distress_events = emotion.get("distress_events", [])
    tasks           = emotion.get("tasks", {})

    # Ã¢â€â‚¬Ã¢â€â‚¬ Distress events Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    distress_count = len(distress_events)
    if distress_count > 0:
        # 0 events Ã¢â€ â€™ 0.0, 3+ events Ã¢â€ â€™ 0.8 concern
        distress_concern = round(min(distress_count / 3.0 * 0.8, 0.8), 4)
        sub_scores.append(distress_concern)
        evidence.append(
            f"{distress_count} distress event(s) detected "
            f"(fear/sadness spike ≥1s)"
        )
    else:
        sub_scores.append(0.0)

    # Ã¢â€â‚¬Ã¢â€â‚¬ Flat affect (overall) Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    emotion_variance = overall_emotion.get("emotion_variance", 0.5)
    avg_smile        = overall_emotion.get("avg_smile", 0.5)

    flat_affect = (emotion_variance < 0.08 and avg_smile < 0.15)
    if flat_affect:
        sub_scores.append(0.70)
        evidence.append(
            f"Flat affect detected: low emotion variance "
            f"({emotion_variance:.3f}) and minimal smiling "
            f"({avg_smile:.0%})"
        )
    else:
        sub_scores.append(0.0)

    # Ã¢â€â‚¬Ã¢â€â‚¬ Transition task regulation Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    transition = tasks.get("transition", {})
    if transition:
        t_variance = transition.get("emotion_variance", 0.5)
        t_flat     = transition.get("flat_affect", False)
        # Low variance during transition = poor regulation/flexibility
        regulation_concern = round(max(0.0, 1.0 - (t_variance / 0.15)), 4)
        sub_scores.append(regulation_concern * 0.5)  # weighted less
        if t_flat:
            evidence.append(
                "Flat affect during transition task Ã¢â‚¬â€ possible rigidity"
            )

    # Ã¢â€â‚¬Ã¢â€â‚¬ Overall fear + sadness Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    avg_fear    = float(overall_emotion.get("avg_fear", 0.0))
    avg_sadness = float(overall_emotion.get("avg_sadness", 0.0))
    distress_level = (avg_fear + avg_sadness) / 2.0

    if distress_level > 0.35:
        sub_scores.append(min(distress_level, 1.0))
        evidence.append(
            f"Elevated distress throughout session: "
            f"fear={avg_fear:.2f}, sadness={avg_sadness:.2f}"
        )
    else:
        sub_scores.append(0.0)

    if not sub_scores:
        return 0.0, ["Insufficient data for sensory/regulation scoring"]

    score = round(sum(sub_scores) / len(sub_scores), 4)

    if not evidence:
        evidence.append("Sensory regulation within expected range")

    return score, evidence


# ===========================================================================
# Domain 4: Language / Pragmatics
#
# Signals:
#   - speech_prompts response rate (did child respond to "What is this?")
#   - speech_prompts avg response latency
#   - overall speech_ratio (how much the child spoke)
#   - overall prosody monotone_score
#   - turn_taking exchanges
# ===========================================================================
def _score_language_pragmatics(
    vad: Dict,
    prosody: Dict,
    mfcc: Dict = None,
    is_nonverbal: bool = False,
) -> Tuple[float, List[str]]:
    evidence: List[str] = []
    sub_scores: List[float] = []

    vad_tasks    = vad.get("tasks", {})
    vad_overall  = vad.get("overall", {})
    prosody_overall = prosody.get("overall", {})

    # Ã¢â€â‚¬Ã¢â€â‚¬ Speech prompt response rate Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    speech_task = vad_tasks.get("speech_prompts", {})
    response_rate = speech_task.get("response_rate")

    if response_rate is not None:
        concern = round(1.0 - float(response_rate), 4)
        sub_scores.append(concern)
        if concern >= 0.4:
            evidence.append(
                f"Low speech prompt response rate: "
                f"{response_rate:.0%} (expected ≥60%)"
            )

    # Ã¢â€â‚¬Ã¢â€â‚¬ Speech prompt avg latency Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    avg_latency = speech_task.get("avg_latency_seconds")
    if avg_latency is not None:
        latency_s = float(avg_latency)
        # Latency is SECONDARY â€” autistic children have extended processing time
        # A response at 45s is still a response. Heavily discounted (20% weight).
        # Only flag as evidence if extremely long (>45s) and only as informational note
        # Primary signal is response_rate above â€” did they respond at all?
        latency_concern = round(min(latency_s / 60.0, 1.0) * 0.20, 4)
        sub_scores.append(latency_concern)
        if latency_s > 45.0:
            evidence.append(
                f"Extended response time: {latency_s:.0f}s "
                f"(note: delayed response is different from no response â€” "
                f"this child responded, just with extended processing time)"
            )
        elif latency_s > 20.0:
            evidence.append(
                f"Slightly extended processing time: {latency_s:.0f}s "
                f"(within acceptable range for this age group)"
            )

    # Ã¢â€â‚¬Ã¢â€â‚¬ Overall speech ratio Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    speech_ratio = float(vad_overall.get("speech_ratio", 0.5))
    # Very low speech (<10%) in a 12-min session is a concern
    if speech_ratio < 0.10:
        sub_scores.append(0.80)
        evidence.append(
            f"Very low speech output: {speech_ratio:.0%} of session "
            f"(expected ≥10%)"
        )
    elif speech_ratio < 0.20:
        sub_scores.append(0.40)
        evidence.append(
            f"Low speech output: {speech_ratio:.0%} of session"
        )
    else:
        sub_scores.append(0.0)

    # Ã¢â€â‚¬Ã¢â€â‚¬ Prosody (monotone speech) Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    monotone = float(prosody_overall.get("monotone_score", 0.0))
    sub_scores.append(monotone)
    if monotone > 0.65:
        evidence.append(
            f"Monotone speech detected: score {monotone:.2f} "
            f"(0=expressive, 1=flat)"
        )

    # Ã¢â€â‚¬Ã¢â€â‚¬ Turn-taking exchanges Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€â‚¬
    tt_task = vad_tasks.get("turn_taking", {})
    exchanges = tt_task.get("turn_exchanges")

    if exchanges is not None:
        # <3 exchanges in 60-90s turn-taking task is concerning
        if int(exchanges) < 3:
            turn_concern = round(1.0 - (int(exchanges) / 6.0), 4)
            turn_concern = max(0.0, min(turn_concern, 1.0))
            sub_scores.append(turn_concern)
            evidence.append(
                f"Low turn-taking exchanges: {exchanges} "
                f"(expected ≥3 in 60-90s window)"
            )
        else:
            sub_scores.append(0.0)

    # Delta MFCC â€” temporal expressiveness of speech
    # Low temporal_expressiveness = flat, rhythm-less, potentially stereotyped speech
    mfcc_overall = (mfcc or {}).get("overall", {})
    temporal_expr = float(mfcc_overall.get("temporal_expressiveness", -1))
    if temporal_expr >= 0:
        # Map expressiveness inversely â€” low expressiveness = high concern
        # Expected range for children: > 0.5
        if temporal_expr < 0.25:
            mfcc_concern = 0.70
            sub_scores.append(mfcc_concern)
            evidence.append(
                f"Flat speech dynamics detected: temporal expressiveness {temporal_expr:.2f} "
                f"(low delta-MFCC variation suggests monotone or stereotyped speech patterns)"
            )
        elif temporal_expr < 0.50:
            sub_scores.append(0.35)
        else:
            sub_scores.append(0.0)

    # Non-verbal note â€” if child is non-verbal, language score is less meaningful
    if is_nonverbal:
        evidence.append(
            "Child appears non-verbal in this session. Language domain weighted lower. "
            "Social communication and sensory domains are primary indicators."
        )

    if not sub_scores:
        return 0.0, ["Insufficient data for language/pragmatics scoring"]

    score = round(sum(sub_scores) / len(sub_scores), 4)

    if not evidence:
        evidence.append("Language and pragmatics within expected range")

    return score, evidence


# ===========================================================================
# ML Evidence builder — human-readable observations from flat features
# Replaces raw "model=XGBoost, concern_probability=0.xxx" internals
# ===========================================================================
def _build_ml_evidence(
    short_domain: str,
    feat: Dict,
    prob_concern: float,
    pred: int,
) -> List[str]:
    """
    Convert flat extracted features into plain-English observations
    for each domain. These are what the teacher sees in the UI.
    """
    ev: List[str] = []
    concern = int(pred) == 1

    if short_domain == "social":
        face_pct   = float(feat.get("face_visible_pct", 0.5))
        gaze_fwd   = float(feat.get("gaze_forward_pct", 0.5))
        head_move  = float(feat.get("head_movement_mean", 0.0))
        speech_r   = float(feat.get("speech_ratio", 0.5))

        if face_pct < 0.40:
            ev.append(f"Face was visible only {face_pct:.0%} of the session — child frequently looked away or turned away from camera")
        elif face_pct >= 0.75:
            ev.append(f"Face visible for {face_pct:.0%} of session — child generally faced the camera well")
        else:
            ev.append(f"Face visible for {face_pct:.0%} of session — some periods of looking away")

        if gaze_fwd < 0.30:
            ev.append(f"Eye contact was limited — gaze directed forward only {gaze_fwd:.0%} of observed time")
        elif gaze_fwd >= 0.60:
            ev.append(f"Good eye contact — gaze directed forward {gaze_fwd:.0%} of observed time")
        else:
            ev.append(f"Intermittent eye contact observed — gaze forward {gaze_fwd:.0%} of time")

        if head_move > 0.25:
            ev.append("Frequent head movement observed during prompts — may indicate difficulty orienting to name calls")
        elif head_move < 0.10:
            ev.append("Head position was mostly still and stable during tasks")

        if speech_r < 0.05:
            ev.append("Child produced very little speech in this session — social responses may be gestural or non-verbal")

    elif short_domain == "language":
        pitch_m    = float(feat.get("pitch_mean", 0.0))
        pitch_std  = float(feat.get("pitch_std", 0.0))
        pitch_rng  = float(feat.get("pitch_range", 0.0))
        mfcc_delta = float(feat.get("mfcc_delta_mean", 0.0))
        speech_r   = float(feat.get("speech_ratio", 0.5))
        resp       = float(feat.get("response_present", 0.0))

        if resp < 0.5:
            ev.append("Child did not produce a detectable vocal response during prompted tasks")
        else:
            ev.append(f"Vocal responses were detected — speech present {speech_r:.0%} of session")

        if pitch_m > 0:
            if pitch_std < 20:
                ev.append(f"Speech had a flat, monotone quality — pitch stayed very consistent (std={pitch_std:.0f} Hz) with little expressive variation")
            elif pitch_std < 40:
                ev.append(f"Moderate pitch variation observed (std={pitch_std:.0f} Hz) — some expressive intonation present")
            else:
                ev.append(f"Good pitch variation (std={pitch_std:.0f} Hz) — voice has natural expressive quality")

            if pitch_rng < 50 and concern:
                ev.append(f"Narrow pitch range ({pitch_rng:.0f} Hz) — limited intonation contour during speech")
        else:
            ev.append("Insufficient voiced speech detected to analyse pitch patterns")

        if mfcc_delta < 0.5 and concern:
            ev.append("Speech rhythm shows low temporal variation — may indicate repetitive or echolalic speech patterns")

    elif short_domain == "rrb":
        rrb_s     = float(feat.get("rrb_score", 0.0))
        rrb_reg   = float(feat.get("rrb_regularity", 0.0))
        rrb_ac    = float(feat.get("rrb_autocorr", 0.0))
        body_mean = float(feat.get("body_movement_mean", 0.0))
        hand_mean = float(feat.get("hand_movement_mean", 0.0))

        if rrb_s < 0.15:
            ev.append("No significant repetitive body movements detected during the session")
        elif rrb_s < 0.40:
            ev.append(f"Mild periodic body movements observed (score={rrb_s:.2f}) — below threshold for concern")
        else:
            ev.append(f"Repetitive body movements detected (score={rrb_s:.2f}) — periodic, rhythmic motion patterns present")

        if rrb_reg > 0.6 and concern:
            ev.append("Body movement pattern showed high regularity — consistent rhythm suggests possible stereotyped motion")
        elif rrb_reg < 0.3:
            ev.append("Body movement was irregular and variable — typical exploratory movement pattern")

        if hand_mean > 0.05 and concern:
            ev.append("Elevated hand movement detected — possible hand-flapping or repetitive gesturing")
        elif hand_mean < 0.02:
            ev.append("Hand movement was calm and purposeful during tasks")

    elif short_domain == "sensory":
        body_mean = float(feat.get("body_movement_mean", 0.0))
        body_max  = float(feat.get("body_movement_max",  0.0))
        silence_r = float(feat.get("silence_ratio", 0.5))
        speech_r  = float(feat.get("speech_ratio", 0.5))

        if body_max > 6.0 and concern:
            ev.append(f"High-intensity body movement bursts detected (max flow={body_max:.1f}) — may indicate sensory-driven movement or distress response")
        elif body_mean < 1.5:
            ev.append("Body movement was generally calm throughout the session")
        else:
            ev.append(f"Moderate body movement levels observed (mean flow={body_mean:.1f})")

        if silence_r > 0.85:
            ev.append(f"Child was predominantly silent ({silence_r:.0%} of session) — may withdraw from sensory-rich environments")
        elif speech_r > 0.50:
            ev.append(f"Child was verbally active ({speech_r:.0%} speech) — good engagement with the environment")

        if concern:
            ev.append("Sensory regulation indicators suggest the child may benefit from structured sensory breaks and predictable transitions")
        else:
            ev.append("Sensory regulation appears within expected range for this age group")

    # Always add the overall assessment as the last item
    if concern:
        ev.append(f"Overall assessment: This domain shows patterns that warrant monitoring (concern probability {prob_concern:.0%})")
    else:
        ev.append(f"Overall assessment: This domain is within typical range (concern probability {prob_concern:.0%})")

    return ev


# ===========================================================================
# Risk tier computation
# ===========================================================================
def _compute_risk_tier(
    overall_score: float,
    domain_scores: Dict,
) -> str:
    """
    Determine risk tier from overall score, with a safety escalation rule:
    if any single domain is >= DOMAIN_HIGH_FLAG, tier is at least MEDIUM.
    """
    # Primary: overall score thresholds
    if overall_score >= RISK_THRESHOLDS["HIGH"]:
        tier = "HIGH"
    elif overall_score >= RISK_THRESHOLDS["MEDIUM"]:
        tier = "MEDIUM"
    else:
        tier = "LOW"

    # Safety escalation: one very high domain can elevate tier
    max_domain_score = max(domain_scores.values())
    if max_domain_score >= DOMAIN_HIGH_FLAG and tier == "LOW":
        tier = "MEDIUM"
        logger.info(
            f"[RiskEngine] Tier escalated LOWÃ¢â€ â€™MEDIUM: "
            f"domain score {max_domain_score:.3f} >= {DOMAIN_HIGH_FLAG}"
        )

    return tier


# ===========================================================================
# Uncertainty estimation
# Flags cases where the risk engine has low confidence so the clinician
# portal can route them for human review
# ===========================================================================
def _estimate_uncertainty(features: Dict, domain_scores: Dict) -> float:
    """
    Returns 0.0 (high confidence) to 1.0 (very uncertain).

    High uncertainty when:
    - Quality gate failed (face not visible enough)
    - Two or more domains have borderline scores (0.30-0.45)
    - Session was very short
    """
    uncertainty = 0.0

    # Quality check
    quality = features.get("quality_metrics", {})
    face_pct = quality.get("face_visible_pct", 1.0)
    if face_pct < 0.50:
        uncertainty += 0.40

    # Short session
    duration = features.get("video_duration_seconds", 600)
    if duration < 300:    # less than 5 minutes
        uncertainty += 0.25
    elif duration < 180:  # less than 3 minutes
        uncertainty += 0.50

    # Borderline domain scores Ã¢â‚¬â€ hard to be confident
    borderline = sum(
        1 for s in domain_scores.values()
        if 0.30 <= s <= 0.50
    )
    if borderline >= 2:
        uncertainty += 0.20

    return round(min(uncertainty, 1.0), 4)


# ===========================================================================
# Next steps text (tier-driven, from production plan Section 12)
# ===========================================================================
def _get_next_steps(
    overall_direction: str,
    uncertainty: float,
    strengths: List[str],
    is_nonverbal: bool = False,
) -> str:
    base = {
        "Progressing": (
            "The child is developing well. Continue the current activity plan "
            "and keep observing in everyday classroom moments. "
            "Next screening recommended in 6-8 weeks."
        ),
        "Stable": (
            "The child is maintaining steady development. Keep the current support "
            "activities in place and consider adding one new activity from the plan. "
            "Next screening recommended in 4-6 weeks."
        ),
        "Needs Attention": (
            "Some areas need more focused support this period. "
            "Prioritise the recommended activities and do them consistently. "
            "Next screening recommended in 2-3 weeks to track progress."
        ),
    }.get(overall_direction, "")

    if strengths:
        strength_text = " and ".join(strengths[:2])
        base += (
            f" The child is showing strength in {strength_text} "
            f"-- use this as the starting point for all activities."
        )

    if is_nonverbal:
        base += (
            " Note: This child communicates non-verbally in this session. "
            "Focus on gestural, visual, and play-based activities rather than "
            "verbal prompts. Non-verbal does not mean no communication."
        )

    if uncertainty >= 0.50:
        base += (
            " Note: This session had low confidence indicators "
            "(poor video quality or short duration). "
            "Consider re-screening for more reliable results."
        )

    return base

# ===========================================================================
# Helpers
# ===========================================================================
def _error_result() -> Dict:
    return {
        "domain_scores": {
            "social_communication": 0.0,
            "rrb":                  0.0,
            "sensory_regulation":   0.0,
            "language_pragmatics":  0.0,
        },
        "domain_statuses": {
            "social_communication": "Emerging",
            "language_pragmatics":  "Emerging",
            "rrb":                  "Minimal",
            "sensory_regulation":   "Stable",
        },
        "overall_score":     0.0,
        "overall_direction": "Stable",
        "uncertainty":       1.0,
        "evidence":          {"error": ["Scoring failed -- manual review required"]},
        "strengths":         [],
        "is_nonverbal":      False,
        "age_band":          "3-6 years",
        "next_steps":        "Scoring failed. Please re-screen or review manually.",
    }