"""
train_xgboost.py
================
Full pipeline — mirrors train_lstm_augmented.py structure:
  Step 1 : Extract MediaPipe + audio features from raw videos
  Step 2 : Data augmentation (3x samples per domain)
  Step 3 : XGBoost with StratifiedKFold (5-fold CV)
  Step 4 : Save final models to ./models/

Run:
    python train_xgboost.py

Requirements:
    pip install mediapipe opencv-python librosa scikit-learn xgboost joblib pandas numpy
"""

import csv
import json
import os
import warnings

import cv2
import joblib
import librosa
import mediapipe as mp
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    f1_score,
)
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

warnings.filterwarnings("ignore")

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------
VIDEO_FOLDER    = r"C:\Users\yaswa\Downloads\autism\baalvikas\AUTISM VIDS1-20260306T065146Z-1-001\AUTISM VIDS1"
LABELS_CSV      = os.path.join(os.path.dirname(__file__), "labels.csv")
FEATURES_CSV    = os.path.join(os.path.dirname(__file__), "training_features.csv")
OUTPUT_DIR      = os.path.join(os.path.dirname(__file__), "models")

N_ESTIMATORS    = 10
MAX_DEPTH       = 2
LEARNING_RATE   = 0.3
N_AUGMENTATIONS = 2     # per sample → 3x total
N_FOLDS         = 5
MAX_SPW         = 2.0   # cap scale_pos_weight to avoid prediction collapse

os.makedirs(OUTPUT_DIR, exist_ok=True)

mp_face_mesh = mp.solutions.face_mesh
mp_hands     = mp.solutions.hands


# ===========================================================================
# STEP 1: FEATURE EXTRACTION  (same as train_behavior_model.py)
# ===========================================================================

def extract_features_from_video(video_path: str) -> dict:
    features = {
        "face_visible_pct": 0.0, "gaze_forward_pct": 0.0,
        "head_movement_std": 0.0, "head_movement_mean": 0.0,
        "eye_contact_pct": 0.0,
        "body_movement_mean": 0.0, "body_movement_std": 0.0,
        "body_movement_max": 0.0,
        "rrb_score": 0.0, "rrb_autocorr": 0.0,
        "rrb_regularity": 0.0, "rrb_peak_ratio": 0.0,
        "hand_movement_mean": 0.0, "hand_movement_std": 0.0,
        "hand_movement_max": 0.0,
        "emotion_variance": 0.0, "neutral_pct": 0.0, "distress_pct": 0.0,
        "speech_ratio": 0.0, "silence_ratio": 0.0,
        "pitch_mean": 0.0, "pitch_std": 0.0, "pitch_range": 0.0,
        "mfcc_variance_mean": 0.0, "mfcc_delta_mean": 0.0,
        "response_present": 0.0, "video_duration_s": 0.0,
    }

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"  [WARN] Could not open: {video_path}")
        return features

    fps     = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_f = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    features["video_duration_s"] = total_f / fps if fps > 0 else 0.0

    face_visible_frames = 0
    gaze_forward_frames = 0
    head_yaw_values     = []
    prev_gray           = None
    flow_magnitudes     = []
    hand_deltas         = []
    prev_hand_pos       = None

    with mp_face_mesh.FaceMesh(
        max_num_faces=1, refine_landmarks=True,
        min_detection_confidence=0.4, min_tracking_confidence=0.4,
    ) as face_mesh, mp_hands.Hands(
        max_num_hands=2,
        min_detection_confidence=0.4, min_tracking_confidence=0.4,
    ) as hands:

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            rgb  = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            # Face / gaze
            face_result = face_mesh.process(rgb)
            if face_result.multi_face_landmarks:
                face_visible_frames += 1
                lms         = face_result.multi_face_landmarks[0].landmark
                nose_x      = lms[1].x
                left_ear_x  = lms[234].x
                right_ear_x = lms[454].x
                face_width  = abs(right_ear_x - left_ear_x)
                if face_width > 0.01:
                    yaw = (nose_x - (left_ear_x + right_ear_x) / 2) / face_width
                    head_yaw_values.append(yaw)
                    if abs(yaw) < 0.15:
                        gaze_forward_frames += 1

            # Optical flow
            if prev_gray is not None:
                flow = cv2.calcOpticalFlowFarneback(
                    prev_gray, gray, None, 0.5, 3, 15, 3, 5, 1.2, 0)
                mag = float(np.mean(np.sqrt(flow[..., 0]**2 + flow[..., 1]**2)))
                flow_magnitudes.append(mag)
            prev_gray = gray.copy()

            # Hands
            hand_result = hands.process(rgb)
            if hand_result.multi_hand_landmarks:
                wrist    = hand_result.multi_hand_landmarks[0].landmark[0]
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
        features["head_movement_std"]  = float(np.std(head_yaw_values))
        features["head_movement_mean"] = float(np.mean(np.abs(head_yaw_values)))

    # Aggregate flow + RRB
    if len(flow_magnitudes) > 5:
        fm = np.array(flow_magnitudes)
        features["body_movement_mean"] = float(np.mean(fm))
        features["body_movement_std"]  = float(np.std(fm))
        features["body_movement_max"]  = float(np.max(fm))

        if len(fm) > 10:
            fft_vals    = np.abs(np.fft.rfft(fm))
            fft_vals[0] = 0
            features["rrb_score"]      = min(
                float(np.max(fft_vals) / (np.mean(fft_vals) + 1e-6)) / 20.0, 1.0)
            features["rrb_peak_ratio"] = float(np.max(fft_vals) / (np.sum(fft_vals) + 1e-6))

        if len(fm) > 20:
            fm_norm  = (fm - np.mean(fm)) / (np.std(fm) + 1e-6)
            autocorr = np.correlate(fm_norm, fm_norm, mode="full")
            autocorr = autocorr[len(autocorr) // 2:]
            autocorr /= autocorr[0] + 1e-6
            features["rrb_autocorr"] = float(
                np.mean(np.abs(autocorr[3:min(10, len(autocorr))])))

        cov = float(np.std(fm) / (np.mean(fm) + 1e-6))
        features["rrb_regularity"] = max(0.0, 1.0 - min(cov, 1.0))

    # Aggregate hands
    if hand_deltas:
        hd = np.array(hand_deltas)
        features["hand_movement_mean"] = float(np.mean(hd))
        features["hand_movement_std"]  = float(np.std(hd))
        features["hand_movement_max"]  = float(np.max(hd))

    # Audio
    try:
        y, sr = librosa.load(video_path, sr=16000, mono=True, duration=15.0)
        rms   = librosa.feature.rms(y=y, frame_length=512, hop_length=256)[0]
        sp_frames = np.sum(rms > np.percentile(rms, 40))
        features["speech_ratio"]    = float(sp_frames / len(rms)) if len(rms) > 0 else 0.0
        features["silence_ratio"]   = 1.0 - features["speech_ratio"]
        features["response_present"] = 1.0 if features["speech_ratio"] > 0.05 else 0.0

        f0, voiced_flag, _ = librosa.pyin(
            y, fmin=80, fmax=400, sr=sr, frame_length=1024, hop_length=256)
        voiced_f0 = f0[voiced_flag & ~np.isnan(f0)] if f0 is not None else np.array([])
        if len(voiced_f0) > 3:
            features["pitch_mean"]  = float(np.mean(voiced_f0))
            features["pitch_std"]   = float(np.std(voiced_f0))
            features["pitch_range"] = float(np.ptp(voiced_f0))

        mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
        features["mfcc_variance_mean"] = float(np.mean(np.var(mfcc, axis=1)))
        features["mfcc_delta_mean"]    = float(np.mean(np.abs(librosa.feature.delta(mfcc))))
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
        filename   = label["filename"]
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
        rows.append({
            "video_id":   label["video_id"],
            "filename":   filename,
            "domain":     label["domain"],
            "is_concern": int(label["is_concern"]),
            **feats,
        })

    df = pd.DataFrame(rows)
    df.to_csv(FEATURES_CSV, index=False)
    print(f"\nSaved: {FEATURES_CSV}  ({len(rows)} rows, {len(skipped)} skipped)")
    return df


# ===========================================================================
# STEP 2: DOMAIN FEATURE SETS
# ===========================================================================

DOMAIN_FEATURES = {
    "social": [
        "face_visible_pct", "gaze_forward_pct", "eye_contact_pct",
        "head_movement_std", "head_movement_mean",
        "emotion_variance", "neutral_pct", "distress_pct",
        "body_movement_mean", "body_movement_std",
        "speech_ratio", "response_present",
    ],
    "language": [
        "speech_ratio", "silence_ratio", "pitch_mean", "pitch_std",
        "pitch_range", "mfcc_variance_mean", "mfcc_delta_mean",
        "response_present", "face_visible_pct", "eye_contact_pct",
    ],
    "rrb": [
        "rrb_score", "rrb_autocorr", "rrb_regularity", "rrb_peak_ratio",
        "body_movement_mean", "body_movement_std", "body_movement_max",
        "hand_movement_mean", "hand_movement_std", "hand_movement_max",
        "head_movement_std",
    ],
    "sensory": [
        "body_movement_mean", "body_movement_std", "body_movement_max",
        "head_movement_std", "head_movement_mean",
        "distress_pct", "emotion_variance",
        "hand_movement_mean", "hand_movement_std",
        "speech_ratio", "silence_ratio",
    ],
}


# ===========================================================================
# STEP 3: DATA AUGMENTATION
# ===========================================================================

def augment_features(X: np.ndarray, y: np.ndarray, n: int = N_AUGMENTATIONS):
    """
    Returns augmented (X_aug, y_aug) including originals.
    Applies Gaussian noise + scale jitter + feature dropout — same
    transforms as augment_video() in the LSTM script, adapted for flat features.
    """
    X_out, y_out = [X], [y]

    for _ in range(n):
        aug = X.copy()

        # Gaussian noise scaled to each feature's std
        if np.random.random() > 0.5:
            noise_scale = 0.01 * (np.std(aug, axis=0) + 1e-6)
            aug += (np.random.normal(0, 1, aug.shape) * noise_scale).astype(np.float32)

        # Scaling jitter (simulate camera / audio variance)
        if np.random.random() > 0.5:
            scale = (1.0 + np.random.uniform(-0.05, 0.05, aug.shape[1])).astype(np.float32)
            aug  *= scale

        # Random feature dropout (zero out ~5% of features)
        if np.random.random() > 0.5:
            mask = (np.random.random(aug.shape) > 0.05).astype(np.float32)
            aug *= mask

        X_out.append(aug.astype(np.float32))
        y_out.append(y)

    return np.vstack(X_out), np.concatenate(y_out)


# ===========================================================================
# STEP 4: TRAIN PER DOMAIN
# ===========================================================================

def train_domain(df: pd.DataFrame, domain: str):
    sub = df[df["domain"] == domain].copy()
    if len(sub) < 6:
        print(f"\n[SKIP] {domain}: only {len(sub)} samples (need >= 6)")
        return None

    feat_cols = [c for c in DOMAIN_FEATURES[domain] if c in sub.columns]
    X_raw     = sub[feat_cols].fillna(0.0).values.astype(np.float32)
    y         = sub["is_concern"].values.astype(int)

    n_concern = int((y == 1).sum())
    n_typical = int((y == 0).sum())
    scale_pos = min(n_typical / max(n_concern, 1), MAX_SPW)

    # Drop near-zero-variance columns
    keep = [i for i, v in enumerate(np.var(X_raw, axis=0)) if v > 1e-12]
    if keep and len(keep) < len(feat_cols):
        feat_cols = [feat_cols[i] for i in keep]
        X_raw     = X_raw[:, keep]

    print(f"\n{'='*56}")
    print(f"  Domain : {domain.upper()}  |  {n_concern} concern  {n_typical} typical")
    print(f"  XGBoost  n_estimators={N_ESTIMATORS}  lr={LEARNING_RATE}  depth={MAX_DEPTH}")
    print(f"{'='*56}")

    # Augmentation
    X_aug, y_aug = augment_features(X_raw, y, n=N_AUGMENTATIONS)
    print(f"  After augmentation : {len(y_aug)} samples  "
          f"(original {len(y)} x {N_AUGMENTATIONS + 1})")

    # StratifiedKFold — fall back to fewer folds if a class is too small
    min_class = int(np.bincount(y_aug).min())
    n_folds   = min(N_FOLDS, min_class)
    if n_folds < 2:
        print(f"  [SKIP] Not enough samples per class for CV")
        return None

    skf        = StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=42)
    all_preds  = []
    all_trues  = []

    print(f"  Running {n_folds}-fold StratifiedKFold...")

    for fold, (train_idx, val_idx) in enumerate(skf.split(X_aug, y_aug)):
        X_tr, X_val = X_aug[train_idx], X_aug[val_idx]
        y_tr, y_val = y_aug[train_idx], y_aug[val_idx]

        # Scaler fitted only on train fold — no leakage
        scaler = StandardScaler()
        X_tr   = scaler.fit_transform(X_tr)
        X_val  = scaler.transform(X_val)

        clf = XGBClassifier(
            n_estimators=N_ESTIMATORS,
            max_depth=MAX_DEPTH,
            learning_rate=LEARNING_RATE,
            subsample=0.9,
            colsample_bytree=0.9,
            reg_lambda=0.1,
            gamma=0,
            min_child_weight=0,
            scale_pos_weight=scale_pos,
            random_state=42,
            eval_metric="logloss",
            verbosity=0,
            use_label_encoder=False,
        )
        clf.fit(X_tr, y_tr)

        fold_preds = clf.predict(X_val).tolist()
        fold_acc   = accuracy_score(y_val, fold_preds)
        print(f"    Fold {fold+1}/{n_folds}: acc={fold_acc:.1%}")

        all_preds.extend(fold_preds)
        all_trues.extend(y_val.tolist())

    acc     = accuracy_score(all_trues, all_preds)
    bal_acc = balanced_accuracy_score(all_trues, all_preds)
    f1      = f1_score(all_trues, all_preds, zero_division=0)

    print(f"\n  CV Accuracy : {acc:.1%}  Balanced : {bal_acc:.1%}  F1 : {f1:.3f}")
    print(classification_report(all_trues, all_preds,
                                  target_names=["typical", "concern"]))

    # Final model trained on ALL augmented data
    print(f"  Training final model on all {len(y_aug)} augmented samples...")
    scaler_final = StandardScaler()
    X_final      = scaler_final.fit_transform(X_aug)

    final_clf = XGBClassifier(
        n_estimators=N_ESTIMATORS,
        max_depth=MAX_DEPTH,
        learning_rate=LEARNING_RATE,
        subsample=0.9,
        colsample_bytree=0.9,
        reg_lambda=0.1,
        gamma=0,
        min_child_weight=0,
        scale_pos_weight=scale_pos,
        random_state=42,
        eval_metric="logloss",
        verbosity=0,
        use_label_encoder=False,
    )
    final_clf.fit(X_final, y_aug)

    # Feature importance
    top = sorted(zip(feat_cols, final_clf.feature_importances_),
                 key=lambda x: -x[1])[:5]
    print(f"  Top features : {top}")

    # Save
    model_path  = os.path.join(OUTPUT_DIR, f"model_xgb_{domain}.pkl")
    scaler_path = os.path.join(OUTPUT_DIR, f"scaler_xgb_{domain}.pkl")
    joblib.dump(final_clf,    model_path)
    joblib.dump(scaler_final, scaler_path)
    print(f"  Saved -> {model_path}")

    meta = {
        "domain":               domain,
        "model_type":           "XGBoost",
        "n_estimators":         N_ESTIMATORS,
        "learning_rate":        LEARNING_RATE,
        "max_depth":            MAX_DEPTH,
        "n_augmentations":      N_AUGMENTATIONS,
        "n_folds":              n_folds,
        "feature_cols":         feat_cols,
        "cv_accuracy":          round(acc, 4),
        "cv_balanced_accuracy": round(bal_acc, 4),
        "cv_f1":                round(f1, 4),
        "n_original":           len(sub),
        "n_augmented":          len(y_aug),
        "n_concern":            n_concern,
        "n_typical":            n_typical,
    }
    with open(os.path.join(OUTPUT_DIR, f"meta_xgb_{domain}.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    return meta


# ===========================================================================
# MAIN
# ===========================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("  Baal Vikas -- XGBoost Full Pipeline")
    print(f"  Augmentations : {N_AUGMENTATIONS}x per sample -> {N_AUGMENTATIONS + 1}x total")
    print(f"  CV Folds      : {N_FOLDS}")
    print(f"  n_estimators  : {N_ESTIMATORS}")
    print("=" * 60)

    # Step 1: Feature extraction (with cache prompt like LSTM script)
    if os.path.exists(FEATURES_CSV):
        print(f"\nExisting features found: {FEATURES_CSV}")
        ans = input("Re-extract features? (y/n): ").strip().lower()
        df  = extract_all_features() if ans == "y" else pd.read_csv(FEATURES_CSV)
    else:
        df = extract_all_features()

    # Steps 2–4: Augment + train per domain
    print("\n\n" + "=" * 60)
    print("STEP 2-4: AUGMENTATION + XGBOOST TRAINING")
    print("=" * 60)

    summary = []
    for domain in ["social", "language", "rrb", "sensory"]:
        meta = train_domain(df, domain)
        if meta:
            summary.append(meta)

    print("\n\n" + "=" * 60)
    print("FINAL SUMMARY")
    print("=" * 60)
    print(f"{'Domain':<12} {'Original':>10} {'Augmented':>10} {'CV Acc':>8}  {'BalAcc':>8}  {'F1':>6}  Status")
    print("-" * 68)
    for m in summary:
        status = "Good" if m["cv_accuracy"] >= 0.70 else "Needs data"
        print(f"{m['domain']:<12} {m['n_original']:>10} {m['n_augmented']:>10} "
              f"{m['cv_accuracy']:>7.1%}  {m['cv_balanced_accuracy']:>7.1%}  "
              f"{m['cv_f1']:>5.3f}  {status}")

    print(f"\nAll models saved to: {OUTPUT_DIR}/")