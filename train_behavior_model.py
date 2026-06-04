"""
train_behavior_model.py
=======================
Step 1: Extract MediaPipe features from all 45 training videos.
Step 2: Train 4 domain classifiers with a small model sweep per domain.
Step 3: Save winning models to /models/ folder.

Run:
    python train_behavior_model.py

Requirements:
    pip install mediapipe opencv-python librosa scikit-learn joblib pandas numpy xgboost
"""

import csv
import json
import os
import warnings
from typing import Callable, Dict, List, Optional

import cv2
import joblib
import librosa
import mediapipe as mp
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    f1_score,
)
from sklearn.model_selection import LeaveOneOut
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

try:
    from xgboost import XGBClassifier
except Exception:
    XGBClassifier = None


# ===========================================================================
# CONFIG
# ===========================================================================
VIDEO_FOLDER = r"C:\Users\yaswa\Downloads\autism\baalvikas\AUTISM VIDS1-20260306T065146Z-1-001\AUTISM VIDS1"
LABELS_CSV = os.path.join(os.path.dirname(__file__), "labels.csv")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "models")
FEATURES_CSV = os.path.join(os.path.dirname(__file__), "training_features.csv")

os.makedirs(OUTPUT_DIR, exist_ok=True)

mp_face_mesh = mp.solutions.face_mesh
mp_hands = mp.solutions.hands


# ===========================================================================
# STEP 1: FEATURE EXTRACTION
# ===========================================================================

def extract_features_from_video(video_path: str) -> dict:
    features = {
        # Face and gaze
        "face_visible_pct": 0.0,
        "gaze_forward_pct": 0.0,
        "head_movement_std": 0.0,
        "head_movement_mean": 0.0,
        "eye_contact_pct": 0.0,
        # Body movement
        "body_movement_mean": 0.0,
        "body_movement_std": 0.0,
        "body_movement_max": 0.0,
        # RRB
        "rrb_score": 0.0,
        "rrb_autocorr": 0.0,
        "rrb_regularity": 0.0,
        "rrb_peak_ratio": 0.0,
        # Hands
        "hand_movement_mean": 0.0,
        "hand_movement_std": 0.0,
        "hand_movement_max": 0.0,
        # Emotion
        "emotion_variance": 0.0,
        "neutral_pct": 0.0,
        "distress_pct": 0.0,
        # Audio
        "speech_ratio": 0.0,
        "silence_ratio": 0.0,
        "pitch_mean": 0.0,
        "pitch_std": 0.0,
        "pitch_range": 0.0,
        "mfcc_variance_mean": 0.0,
        "mfcc_delta_mean": 0.0,
        "response_present": 0.0,
        # Meta
        "video_duration_s": 0.0,
    }

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"  [WARN] Could not open: {video_path}")
        return features

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_f = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    features["video_duration_s"] = total_f / fps if fps > 0 else 0.0

    face_visible_frames = 0
    gaze_forward_frames = 0
    head_yaw_values = []
    prev_gray = None
    flow_magnitudes = []
    hand_deltas = []
    prev_hand_pos = None

    with mp_face_mesh.FaceMesh(
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.4,
        min_tracking_confidence=0.4,
    ) as face_mesh, mp_hands.Hands(
        max_num_hands=2,
        min_detection_confidence=0.4,
        min_tracking_confidence=0.4,
    ) as hands:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            # Face and gaze
            face_result = face_mesh.process(rgb)
            if face_result.multi_face_landmarks:
                face_visible_frames += 1
                lms = face_result.multi_face_landmarks[0].landmark
                nose_x = lms[1].x
                left_ear_x = lms[234].x
                right_ear_x = lms[454].x
                face_width = abs(right_ear_x - left_ear_x)
                if face_width > 0.01:
                    yaw = (nose_x - (left_ear_x + right_ear_x) / 2) / face_width
                    head_yaw_values.append(yaw)
                    if abs(yaw) < 0.15:
                        gaze_forward_frames += 1

            # Optical flow
            if prev_gray is not None:
                flow = cv2.calcOpticalFlowFarneback(
                    prev_gray,
                    gray,
                    None,
                    0.5,
                    3,
                    15,
                    3,
                    5,
                    1.2,
                    0,
                )
                mag = float(np.mean(np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2)))
                flow_magnitudes.append(mag)
            prev_gray = gray.copy()

            # Hand deltas
            hand_result = hands.process(rgb)
            if hand_result.multi_hand_landmarks:
                wrist = hand_result.multi_hand_landmarks[0].landmark[0]
                curr_pos = (wrist.x, wrist.y)
                if prev_hand_pos is not None:
                    delta = abs(curr_pos[0] - prev_hand_pos[0]) + abs(curr_pos[1] - prev_hand_pos[1])
                    hand_deltas.append(delta)
                prev_hand_pos = curr_pos
            else:
                prev_hand_pos = None

    cap.release()

    # Aggregate face
    if total_f > 0:
        features["face_visible_pct"] = face_visible_frames / total_f
        features["gaze_forward_pct"] = (
            gaze_forward_frames / face_visible_frames if face_visible_frames > 0 else 0.0
        )
        features["eye_contact_pct"] = features["gaze_forward_pct"]

    if head_yaw_values:
        features["head_movement_std"] = float(np.std(head_yaw_values))
        features["head_movement_mean"] = float(np.mean(np.abs(head_yaw_values)))

    # Aggregate flow + RRB
    if len(flow_magnitudes) > 5:
        fm = np.array(flow_magnitudes)
        features["body_movement_mean"] = float(np.mean(fm))
        features["body_movement_std"] = float(np.std(fm))
        features["body_movement_max"] = float(np.max(fm))

        if len(fm) > 10:
            fft_vals = np.abs(np.fft.rfft(fm))
            fft_vals[0] = 0
            features["rrb_score"] = min(
                float(np.max(fft_vals) / (np.mean(fft_vals) + 1e-6)) / 20.0,
                1.0,
            )
            features["rrb_peak_ratio"] = float(np.max(fft_vals) / (np.sum(fft_vals) + 1e-6))

        if len(fm) > 20:
            fm_norm = (fm - np.mean(fm)) / (np.std(fm) + 1e-6)
            autocorr = np.correlate(fm_norm, fm_norm, mode="full")
            autocorr = autocorr[len(autocorr) // 2 :]
            autocorr /= autocorr[0] + 1e-6
            features["rrb_autocorr"] = float(np.mean(np.abs(autocorr[3 : min(10, len(autocorr))])))

        cov = float(np.std(fm) / (np.mean(fm) + 1e-6))
        features["rrb_regularity"] = max(0.0, 1.0 - min(cov, 1.0))

    # Aggregate hands
    if hand_deltas:
        hd = np.array(hand_deltas)
        features["hand_movement_mean"] = float(np.mean(hd))
        features["hand_movement_std"] = float(np.std(hd))
        features["hand_movement_max"] = float(np.max(hd))

    # Audio
    try:
        y, sr = librosa.load(video_path, sr=16000, mono=True, duration=15.0)
        rms = librosa.feature.rms(y=y, frame_length=512, hop_length=256)[0]
        sp_frames = np.sum(rms > np.percentile(rms, 40))
        features["speech_ratio"] = float(sp_frames / len(rms)) if len(rms) > 0 else 0.0
        features["silence_ratio"] = 1.0 - features["speech_ratio"]
        features["response_present"] = 1.0 if features["speech_ratio"] > 0.05 else 0.0

        f0, voiced_flag, _ = librosa.pyin(
            y,
            fmin=80,
            fmax=400,
            sr=sr,
            frame_length=1024,
            hop_length=256,
        )
        voiced_f0 = f0[voiced_flag & ~np.isnan(f0)] if f0 is not None else np.array([])
        if len(voiced_f0) > 3:
            features["pitch_mean"] = float(np.mean(voiced_f0))
            features["pitch_std"] = float(np.std(voiced_f0))
            features["pitch_range"] = float(np.ptp(voiced_f0))

        mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
        features["mfcc_variance_mean"] = float(np.mean(np.var(mfcc, axis=1)))
        features["mfcc_delta_mean"] = float(np.mean(np.abs(librosa.feature.delta(mfcc))))
    except Exception:
        pass

    return features


def extract_all_features() -> pd.DataFrame:
    print("\n" + "=" * 60)
    print("STEP 1: FEATURE EXTRACTION")
    print("=" * 60)

    rows, skipped = [], []

    with open(LABELS_CSV, newline="", encoding="utf-8") as f:
        labels = list(csv.DictReader(f))

    print(f"Labels: {len(labels)} entries\n")

    for label in labels:
        filename = label["filename"]
        video_path = None
        for candidate in [
            os.path.join(VIDEO_FOLDER, filename + ".mp4"),
            os.path.join(VIDEO_FOLDER, filename),
        ]:
            if os.path.exists(candidate):
                video_path = candidate
                break

        if not video_path:
            print(f"  [SKIP] Not found: {filename}")
            skipped.append(filename)
            continue

        print(f"  [{label['video_id']}] {filename}...")
        feats = extract_features_from_video(video_path)
        rows.append(
            {
                "video_id": label["video_id"],
                "filename": filename,
                "domain": label["domain"],
                "is_concern": int(label["is_concern"]),
                **feats,
            }
        )

    df = pd.DataFrame(rows)
    df.to_csv(FEATURES_CSV, index=False)
    print(f"\nSaved: {FEATURES_CSV}  ({len(rows)} rows)")
    if skipped:
        print(f"Skipped: {skipped}")
    return df


# ===========================================================================
# STEP 2: TRAIN - model sweep per domain
# ===========================================================================

DOMAIN_FEATURES = {
    "social": [
        "face_visible_pct",
        "gaze_forward_pct",
        "eye_contact_pct",
        "head_movement_std",
        "response_present",
        "speech_ratio",
        "silence_ratio",
    ],
    "rrb": [
        "rrb_score",
        "rrb_autocorr",
        "rrb_regularity",
        "rrb_peak_ratio",
        "body_movement_mean",
        "body_movement_std",
        "body_movement_max",
        "hand_movement_mean",
        "hand_movement_std",
        "head_movement_std",
    ],
    "sensory": [
        "body_movement_mean",
        "body_movement_std",
        "body_movement_max",
        "emotion_variance",
        "distress_pct",
        "face_visible_pct",
        "head_movement_std",
        "head_movement_mean",
    ],
    "language": [
        "speech_ratio",
        "silence_ratio",
        "pitch_mean",
        "pitch_std",
        "pitch_range",
        "mfcc_variance_mean",
        "mfcc_delta_mean",
        "response_present",
    ],
}


def get_model_factories(scale_pos_weight: float) -> Dict[str, Callable[[], object]]:
    factories: Dict[str, Callable[[], object]] = {
        "RandomForest": lambda: RandomForestClassifier(
            n_estimators=300,
            max_depth=5,
            min_samples_leaf=1,
            random_state=42,
            class_weight="balanced",
        ),
        "ExtraTrees": lambda: ExtraTreesClassifier(
            n_estimators=400,
            max_depth=None,
            min_samples_leaf=1,
            random_state=42,
            class_weight="balanced",
        ),
        "LogReg": lambda: LogisticRegression(
            C=1.0,
            max_iter=1000,
            class_weight="balanced",
            random_state=42,
        ),
        "SVC_LINEAR": lambda: SVC(
            kernel="linear",
            C=1.0,
            class_weight="balanced",
            random_state=42,
        ),
        "SVC_RBF_C03": lambda: SVC(
            kernel="rbf",
            C=0.3,
            gamma="scale",
            class_weight="balanced",
            random_state=42,
        ),
        "SVC_RBF_C10": lambda: SVC(
            kernel="rbf",
            C=1.0,
            gamma="scale",
            class_weight="balanced",
            random_state=42,
        ),
    }

    if XGBClassifier is not None:
        factories["XGBoost"] = lambda: XGBClassifier(
            n_estimators=250,
            max_depth=3,
            learning_rate=0.04,
            subsample=0.9,
            colsample_bytree=0.9,
            reg_lambda=1.0,
            min_child_weight=1,
            scale_pos_weight=scale_pos_weight,
            random_state=42,
            eval_metric="logloss",
            verbosity=0,
        )

    return factories


def run_loocv_with_fold_scaling(
    X_raw: np.ndarray,
    y: np.ndarray,
    clf_factory: Callable[[], object],
) -> Optional[dict]:
    """Run LOOCV while fitting scaler inside each fold to avoid data leakage."""
    loo = LeaveOneOut()
    preds: List[int] = []
    trues: List[int] = []

    for train_idx, test_idx in loo.split(X_raw):
        X_train_raw, X_test_raw = X_raw[train_idx], X_raw[test_idx]
        y_train, y_test = y[train_idx], y[test_idx]

        scaler = StandardScaler()
        X_train = scaler.fit_transform(X_train_raw)
        X_test = scaler.transform(X_test_raw)

        clf = clf_factory()
        try:
            clf.fit(X_train, y_train)
            pred = int(clf.predict(X_test)[0])
        except Exception:
            return None

        preds.append(pred)
        trues.append(int(y_test[0]))

    return {
        "accuracy": float(accuracy_score(trues, preds)),
        "balanced_accuracy": float(balanced_accuracy_score(trues, preds)),
        "f1": float(f1_score(trues, preds, zero_division=0)),
        "preds": preds,
        "trues": trues,
    }


def train_domain_model(df: pd.DataFrame, domain: str) -> Optional[dict]:
    domain_df = df[df["domain"] == domain].copy()
    if len(domain_df) < 4:
        print(f"\n  [SKIP] {domain}: only {len(domain_df)} samples")
        return None

    feat_cols = [c for c in DOMAIN_FEATURES[domain] if c in domain_df.columns]
    X_raw = domain_df[feat_cols].fillna(0.0).values
    y = domain_df["is_concern"].values.astype(int)
    n_concern = int(sum(y == 1))
    n_typical = int(sum(y == 0))
    scale_pos = n_typical / max(n_concern, 1)

    # Remove near-constant columns in this domain slice.
    variances = np.var(X_raw, axis=0)
    keep_idx = [i for i, v in enumerate(variances) if v > 1e-12]
    if keep_idx and len(keep_idx) < len(feat_cols):
        feat_cols = [feat_cols[i] for i in keep_idx]
        X_raw = X_raw[:, keep_idx]

    print(f"\n{'=' * 52}")
    print(f"Domain: {domain.upper()}  ({n_concern} concern, {n_typical} typical)")
    print(f"{'=' * 52}")

    model_factories = get_model_factories(scale_pos)
    candidate_results = []

    for model_name, factory in model_factories.items():
        result = run_loocv_with_fold_scaling(X_raw, y, factory)
        if not result:
            print(f"  {model_name:<12}: skipped (fit failed)")
            continue

        candidate_results.append({"model_name": model_name, "factory": factory, **result})
        print(
            f"  {model_name:<12}: "
            f"acc={result['accuracy']:.1%}  "
            f"bal_acc={result['balanced_accuracy']:.1%}  "
            f"f1={result['f1']:.3f}"
        )

    if not candidate_results:
        print(f"  [SKIP] {domain}: all candidate models failed")
        return None

    # Winner rule: maximize accuracy, then balanced accuracy, then F1.
    best = max(candidate_results, key=lambda r: (r["accuracy"], r["balanced_accuracy"], r["f1"]))

    winner_name = best["model_name"]
    winner_acc = best["accuracy"]
    best_preds = best["preds"]
    best_trues = best["trues"]

    print(f"\n  Winner: {winner_name} ({winner_acc:.1%})")
    print(classification_report(best_trues, best_preds, target_names=["typical", "concern"]))

    # Train final winner on all domain data.
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_raw)
    final_clf = best["factory"]()
    final_clf.fit(X_scaled, y)

    # Feature importance summary where available.
    if hasattr(final_clf, "feature_importances_"):
        importances = np.asarray(final_clf.feature_importances_)
    elif hasattr(final_clf, "coef_"):
        importances = np.abs(np.ravel(final_clf.coef_))
    else:
        importances = None

    if importances is not None and len(importances) == len(feat_cols):
        top = sorted(zip(feat_cols, importances), key=lambda x: -x[1])[:5]
        print(f"  Top features: {top}")

    # Save
    joblib.dump(final_clf, os.path.join(OUTPUT_DIR, f"model_{domain}.pkl"))
    joblib.dump(scaler, os.path.join(OUTPUT_DIR, f"scaler_{domain}.pkl"))

    meta = {
        "domain": domain,
        "model_type": winner_name,
        "feature_cols": feat_cols,
        "loocv_accuracy": round(winner_acc, 4),
        "loocv_balanced_accuracy": round(best["balanced_accuracy"], 4),
        "loocv_f1": round(best["f1"], 4),
        "n_samples": len(domain_df),
        "n_concern": n_concern,
        "n_typical": n_typical,
        "selection_rule": "max(accuracy, balanced_accuracy, f1)",
        "candidate_scores": [
            {
                "model_name": r["model_name"],
                "accuracy": round(r["accuracy"], 4),
                "balanced_accuracy": round(r["balanced_accuracy"], 4),
                "f1": round(r["f1"], 4),
            }
            for r in candidate_results
        ],
    }
    with open(os.path.join(OUTPUT_DIR, f"meta_{domain}.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    return meta


def train_all_models(df: pd.DataFrame) -> None:
    print("\n\n" + "=" * 60)
    print("STEP 2: MODEL TRAINING (model sweep per domain)")
    print("=" * 60)

    summary = []
    for domain in ["social", "rrb", "sensory", "language"]:
        meta = train_domain_model(df, domain)
        if meta:
            summary.append(meta)

    print("\n\n" + "=" * 60)
    print("FINAL SUMMARY")
    print("=" * 60)
    print(f"{'Domain':<12} {'Model':<12} {'LOOCV Acc':>10}  {'Status'}")
    print("-" * 46)
    for m in summary:
        flag = "Good" if m["loocv_accuracy"] >= 0.80 else "Needs more data"
        print(f"{m['domain']:<12} {m['model_type']:<12} {m['loocv_accuracy']:.1%}  {flag}")
    print(f"\nModels saved to: {OUTPUT_DIR}/")


# ===========================================================================
# MAIN
# ===========================================================================
if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=UserWarning)

    print("Baal Vikas Behavior Model Training (4 domains)")
    print(f"Video folder : {VIDEO_FOLDER}")
    print(f"Labels CSV   : {LABELS_CSV}")

    if os.path.exists(FEATURES_CSV):
        print(f"\nExisting features found: {FEATURES_CSV}")
        ans = input("Re-extract features? (y/n): ").strip().lower()
        df = extract_all_features() if ans == "y" else pd.read_csv(FEATURES_CSV)
    else:
        df = extract_all_features()

    train_all_models(df)
