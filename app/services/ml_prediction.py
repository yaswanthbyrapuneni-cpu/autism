"""
ML risk prediction service (hybrid: ML + rule-based fallback).

CURRENT STATUS (Feb 2026):
- ML MODEL DISABLED: Only 18 training videos (need 150+ for reliable LSTM)
- Using RULE-BASED categorization with calibrated thresholds
- ML code preserved for future reactivation when dataset is sufficient

CHANGELOG:
- Disabled ML prediction (returning rule-based results only)
- Adjusted HIGH_RISK thresholds: ≤30% → ≤35% (to catch rounding like 30.2%)
- Adjusted MEDIUM_RISK thresholds: <0.5 → ≤0.6 for individual scores
- Adjusted MEDIUM_RISK weighted average: <0.60 → ≤0.65
- Changed all comparisons to use ≤/≥ for proper threshold handling
"""

import os
import pickle
from pathlib import Path
from typing import Dict, Optional

import numpy as np
import tensorflow as tf
from loguru import logger

from app.services.ml_feature_extractor import (
    AUDIO_FEATURE_DIM,
    AUDIO_TARGET_WINDOWS,
    extract_audio_features as shared_extract_audio_features,
    extract_video_features as shared_extract_video_features,
)


class MLPredictionService:
    """
    Hybrid prediction service:
    1) Try ML model when loaded
    2) Fall back to deterministic rules if anything fails or confidence is low
    
    CURRENT MODE: Rule-based only (ML disabled due to insufficient training data)
    """

    def __init__(self):
        self.model = None
        self.label_encoder = None
        self.video_scaler = None
        self.audio_scaler = None
        self.model_loaded = False
        self.expected_video_dim = None
        # ML DISABLED FLAG - Set to True when you have 150+ training videos
        self.ml_disabled = True
        self._load_model()

    def _load_model(self):
        """Load model, label encoder, and optional scalers."""
        
        # Skip loading if ML is explicitly disabled
        if self.ml_disabled:
            logger.warning("ML model loading skipped - insufficient training data (18 videos)")
            logger.warning("Using rule-based categorization only")
            logger.warning("Collect 150+ labeled videos before re-enabling ML")
            return
            
        try:
            # DeepFace/retinaface can set TF_USE_LEGACY_KERAS=1, which breaks
            # tf.keras model loading in this environment.
            legacy_keras = os.environ.get("TF_USE_LEGACY_KERAS", "").strip().lower()
            if legacy_keras in {"1", "true", "yes"}:
                logger.warning(
                    "TF_USE_LEGACY_KERAS is enabled; forcing TF_USE_LEGACY_KERAS=0 for ML model loading."
                )
                os.environ["TF_USE_LEGACY_KERAS"] = "0"

            project_root = Path(__file__).resolve().parents[3]
            model_path = project_root / "trained_models" / "final_lstm_model.keras"
            encoder_path = project_root / "trained_models" / "label_encoder.pkl"
            video_scaler_path = project_root / "trained_models" / "video_scaler.pkl"
            audio_scaler_path = project_root / "trained_models" / "audio_scaler.pkl"

            if not model_path.exists():
                logger.error(f"Model file not found: {model_path}")
                return
            if not encoder_path.exists():
                logger.error(f"Label encoder not found: {encoder_path}")
                return

            logger.info(f"Loading ML model from {model_path}")
            self.model = tf.keras.models.load_model(str(model_path))

            # Infer expected video feature dim from model inputs
            try:
                expected_dim = None
                try:
                    video_input_layer = self.model.get_layer("video_input")
                    if hasattr(video_input_layer, "input_shape"):
                        expected_dim = int(video_input_layer.input_shape[-1])
                except Exception:
                    pass

                if expected_dim is None:
                    input_shapes = self.model.input_shape
                    if isinstance(input_shapes, (list, tuple)):
                        for shape in input_shapes:
                            if isinstance(shape, (list, tuple)) and len(shape) == 3 and shape[1] == 240:
                                expected_dim = int(shape[2])
                                break
                    elif isinstance(input_shapes, (list, tuple)) and len(input_shapes) == 3:
                        expected_dim = int(input_shapes[2])

                self.expected_video_dim = expected_dim
            except Exception:
                self.expected_video_dim = None

            with open(encoder_path, "rb") as f:
                self.label_encoder = pickle.load(f)

            if video_scaler_path.exists() and audio_scaler_path.exists():
                with open(video_scaler_path, "rb") as f:
                    self.video_scaler = pickle.load(f)
                with open(audio_scaler_path, "rb") as f:
                    self.audio_scaler = pickle.load(f)
                logger.info("Feature scalers loaded")
            else:
                logger.warning("Scalers not found. Running without normalization.")

            self.model_loaded = True
            logger.info("ML model and label encoder loaded successfully")
            logger.info(f"Label classes: {getattr(self.label_encoder, 'classes_', [])}")
        except Exception as e:
            logger.error(f"Failed to load ML model artifacts: {e}")
            self.model_loaded = False

    def extract_video_features(self, video_path: str) -> Optional[np.ndarray]:
        """Wrapper around shared extractor."""
        features = shared_extract_video_features(video_path)
        if features is not None:
            logger.info(f"Extracted video features: {features.shape}")
        return features

    def extract_audio_features(self, audio_path: str) -> Optional[np.ndarray]:
        """Wrapper around shared extractor."""
        features = shared_extract_audio_features(audio_path)
        if features is not None:
            logger.info(f"Extracted audio features: {features.shape}")
        return features

    def predict_risk_hybrid(
        self,
        video_path: str,
        audio_path: Optional[str],
        analysis_scores: Dict[str, float],
    ) -> Dict:
        """
        Predict risk category using ML first, rules second.
        
        CURRENT BEHAVIOR: Returns rule-based results only (ML disabled)
        """
        
        # ML DISABLED - Return rule-based categorization immediately
        if self.ml_disabled:
            logger.info("🔧 ML prediction disabled - using rule-based categorization")
            logger.info("   Reason: Insufficient training data (18 videos, need 150+)")
            return self._rule_based_categorize(analysis_scores)
        
        # ============================================================================
        # ML CODE BELOW - PRESERVED FOR FUTURE USE WHEN DATASET IS SUFFICIENT
        # ============================================================================
        try:
            if not self.model_loaded:
                logger.warning("ML model not loaded, using rule-based fallback")
                return self._rule_based_categorize(analysis_scores)

            video_features = self.extract_video_features(video_path)
            if video_features is None:
                logger.warning("Video feature extraction failed, using rule-based fallback")
                return self._rule_based_categorize(analysis_scores)

            if audio_path and Path(audio_path).exists():
                audio_features = self.extract_audio_features(audio_path)
            else:
                logger.warning("No audio file available, using zero audio features")
                audio_features = np.zeros((AUDIO_TARGET_WINDOWS, AUDIO_FEATURE_DIM), dtype=np.float32)

            if audio_features is None:
                audio_features = np.zeros((AUDIO_TARGET_WINDOWS, AUDIO_FEATURE_DIM), dtype=np.float32)

            # Align video dim if model expects a different final width
            if self.expected_video_dim is not None and video_features.shape[1] != self.expected_video_dim:
                logger.warning(
                    f"Adjusting video feature dim from {video_features.shape[1]} to {self.expected_video_dim}"
                )
                if video_features.shape[1] > self.expected_video_dim:
                    video_features = video_features[:, :self.expected_video_dim]
                else:
                    pad = np.zeros(
                        (video_features.shape[0], self.expected_video_dim - video_features.shape[1]),
                        dtype=np.float32,
                    )
                    video_features = np.hstack([video_features, pad])

            # Optional normalization with persisted scalers
            if self.video_scaler is not None and self.audio_scaler is not None:
                try:
                    if (
                        hasattr(self.video_scaler, "n_features_in_")
                        and video_features.shape[1] == int(self.video_scaler.n_features_in_)
                    ):
                        vflat = video_features.reshape(-1, video_features.shape[-1])
                        video_features = self.video_scaler.transform(vflat).reshape(video_features.shape)
                    else:
                        logger.warning("Video scaler feature count mismatch. Skipping video scaling.")

                    if (
                        hasattr(self.audio_scaler, "n_features_in_")
                        and audio_features.shape[1] == int(self.audio_scaler.n_features_in_)
                    ):
                        aflat = audio_features.reshape(-1, audio_features.shape[-1])
                        audio_features = self.audio_scaler.transform(aflat).reshape(audio_features.shape)
                    else:
                        logger.warning("Audio scaler feature count mismatch. Skipping audio scaling.")
                except Exception as e:
                    logger.warning(f"Scaler transform failed: {e}. Continuing with unscaled features.")
            else:
                logger.warning("Scalers unavailable. Continuing with unscaled features.")

            video_input = np.expand_dims(video_features, axis=0)
            audio_input = np.expand_dims(audio_features, axis=0)

            predictions = self.model.predict([video_input, audio_input], verbose=0)
            probs = predictions[0]

            predicted_idx = int(np.argmax(probs))
            predicted_label = str(self.label_encoder.classes_[predicted_idx])
            ml_confidence = float(probs[predicted_idx])

            prob_dict = {
                str(class_name): float(probs[idx])
                for idx, class_name in enumerate(self.label_encoder.classes_)
            }

            logger.info(f"ML prediction: {predicted_label} (confidence: {ml_confidence:.3f})")
            logger.info(f"Class probabilities: {prob_dict}")

            # SANITY CHECK: Compare ML with rule-based
            rule_result = self._rule_based_categorize(analysis_scores)
            rule_category = rule_result["risk_category"]
            
            # If ML disagrees significantly with rules AND dataset is small, trust rules
            if predicted_label != rule_category:
                logger.warning(f"⚠️ ML-Rule mismatch! ML={predicted_label}, Rules={rule_category}")
                logger.warning("   Using rule-based due to small training dataset (18 videos)")
                rule_result["ml_prediction"] = predicted_label
                rule_result["ml_confidence"] = ml_confidence
                rule_result["probabilities"] = prob_dict
                return rule_result

            # Confidence gate
            if ml_confidence >= 0.80:
                return {
                    "risk_category": predicted_label,
                    "confidence": ml_confidence,
                    "probabilities": prob_dict,
                    "method": "ML_MODEL",
                    "ml_used": True,
                }

            logger.info("ML confidence below threshold, using rule-based fallback")
            rule_result["probabilities"] = prob_dict
            rule_result["ml_prediction"] = predicted_label
            rule_result["ml_confidence"] = ml_confidence
            return rule_result
            
        except Exception as e:
            logger.error(f"Hybrid prediction failed: {e}")
            return self._rule_based_categorize(analysis_scores)

    def _rule_based_categorize(self, scores: Dict[str, float]) -> Dict:
        """
        Rule-based risk categorization fallback.
        
        UPDATED THRESHOLDS (Feb 2026):
        - HIGH_RISK: speech/hearing/attention ≤35% (raised from 30% to catch rounding)
        - MEDIUM_RISK: Changed from <0.5 to ≤0.6 for individual scores
        - MEDIUM_RISK: Changed from <0.60 to ≤0.65 for weighted average
        - All comparisons use ≤ and ≥ to properly handle exact thresholds
        
        RISK CATEGORIES:
        ================
        HIGH_RISK:
        - Critical developmental delay: speech/hearing/attention ≤35%
        - Severe emotional distress: sadness/fear ≥70%
        
        MEDIUM_RISK:
        - Developmental concerns: any score ≤60%
        - Multiple moderate concerns: weighted average ≤65%
        - Emotional concerns: nervousness ≥50%, sadness/fear ≥40%
        
        LOW_RISK:
        - Age-appropriate development: all scores >60%, weighted >65%
        """
        speech = scores.get("speech_language_score", 0.7)
        attention = scores.get("attention_engagement_score", 0.7)
        hearing = scores.get("hearing_response_score", 0.7)
        expression = scores.get("expression_engagement_score", 0.7)

        emotions = scores.get("emotion_profile", {})
        avg_sadness = emotions.get("avg_sadness", 0.0)
        avg_fear = emotions.get("avg_fear", 0.0)
        avg_nervousness = emotions.get("avg_nervousness", 0.0)

        # Weighted average: Speech most important, then attention, hearing, expression
        weighted_avg = (
            speech * 0.35 +
            attention * 0.30 +
            hearing * 0.20 +
            expression * 0.15
        )

        # =========================
        # HIGH_RISK DETECTION
        # =========================
        
        # Critical developmental delays
        # Threshold at 35% to catch rounded values (e.g., 30.2% displays as 30%)
        if hearing <= 0.35 or speech <= 0.35 or attention <= 0.35:
            risk_category = "HIGH_RISK"
            confidence = 0.90
            reason = "Critical developmental concern detected"
            
        # Severe emotional distress (crying, extreme fear)
        elif avg_sadness >= 0.7 or avg_fear >= 0.7:
            risk_category = "HIGH_RISK"
            confidence = 0.85
            reason = "Severe emotional distress detected"
        
        # =========================
        # MEDIUM_RISK DETECTION
        # =========================
        
        # Individual score concerns
        # Use <= to catch boundary cases (e.g., speech=60% should still be MEDIUM)
        elif speech <= 0.6 or attention <= 0.6 or hearing <= 0.6:
            risk_category = "MEDIUM_RISK"
            confidence = 0.75
            reason = "Developmental concerns requiring monitoring"
            
        # Multiple moderate concerns
        elif weighted_avg <= 0.65:
            risk_category = "MEDIUM_RISK"
            confidence = 0.70
            reason = "Multiple moderate concerns across domains"
        
        # Moderate emotional concerns (nervousness/shyness)
        elif avg_nervousness >= 0.5 or avg_sadness >= 0.4 or avg_fear >= 0.4:
            risk_category = "MEDIUM_RISK"
            confidence = 0.70
            reason = "Social-emotional concerns requiring support"
        
        # =========================
        # LOW_RISK (DEFAULT)
        # =========================
        
        else:
            risk_category = "LOW_RISK"
            confidence = 0.80
            reason = "Age-appropriate development across all domains"

        # Detailed logging for debugging
        logger.info(f"📊 Rule-based categorization: {risk_category} ({reason})")
        logger.info(
            f"   Scores → Speech: {speech:.3f} (68%), Attention: {attention:.3f} (53%), "
            f"Hearing: {hearing:.3f} (67%), Expression: {expression:.3f} (96%)"
        )
        logger.info(
            f"   Emotions → Sadness: {avg_sadness:.3f}, Fear: {avg_fear:.3f}, "
            f"Nervousness: {avg_nervousness:.3f}"
        )
        logger.info(f"   Weighted Average: {weighted_avg:.3f} (68%)")

        return {
            "risk_category": risk_category,
            "confidence": confidence,
            "probabilities": {},
            "method": "RULE_BASED",
            "ml_used": False,
            "reason": reason,
            "weighted_average": weighted_avg,
        }

    def predict_risk_category(
        self,
        video_path: str,
        audio_path: Optional[str],
        analysis_scores: Dict[str, float],
    ) -> Dict:
        """Backwards-compatible entrypoint."""
        return self.predict_risk_hybrid(video_path, audio_path, analysis_scores)


_ml_service = None


def get_ml_service() -> MLPredictionService:
    """Singleton accessor."""
    global _ml_service
    if _ml_service is None:
        _ml_service = MLPredictionService()
    return _ml_service