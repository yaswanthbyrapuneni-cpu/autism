"""
train_lstm_model.py
===================
LSTM-based behavior classifier for Baal Vikas.
Extracts per-frame feature sequences and trains one LSTM per domain.

Run:
    python train_lstm_model.py

Requirements:
    pip install mediapipe opencv-python librosa scikit-learn joblib pandas numpy tensorflow
"""

import os
import cv2
import csv
import json
import joblib
import numpy as np
import pandas as pd
import librosa
import mediapipe as mp
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import LeaveOneOut
from sklearn.metrics import accuracy_score, classification_report
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, Dropout, Masking
from tensorflow.keras.callbacks import EarlyStopping
from tensorflow.keras.utils import to_categorical

# ===========================================================================
# CONFIG
# ===========================================================================
VIDEO_FOLDER  = r"C:\Users\yaswa\Downloads\autism\baalvikas\AUTISM VIDS1-20260306T065146Z-1-001\AUTISM VIDS1"
LABELS_CSV    = os.path.join(os.path.dirname(__file__), "labels.csv")
OUTPUT_DIR    = os.path.join(os.path.dirname(__file__), "models")
SEQ_CSV_DIR   = os.path.join(os.path.dirname(__file__), "sequences")

MAX_FRAMES    = 300   # pad/truncate all sequences to this length
EPOCHS        = 100
BATCH_SIZE    = 4     # small batch for small dataset

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(SEQ_CSV_DIR, exist_ok=True)

mp_face_mesh = mp.solutions.face_mesh
mp_hands     = mp.solutions.hands


# ===========================================================================
# STEP 1: PER-FRAME SEQUENCE EXTRACTION
# Each video → (MAX_FRAMES x N_FEATURES) array
# ===========================================================================

N_FEATURES = 10  # features per frame

def extract_frame_sequence(video_path: str) -> np.ndarray:
    """
    Extract per-frame features. Returns array of shape (MAX_FRAMES, N_FEATURES).
    Padded with zeros if video is shorter than MAX_FRAMES.
    """
    frames_data = []

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"  [WARN] Could not open: {video_path}")
        return np.zeros((MAX_FRAMES, N_FEATURES))

    prev_gray     = None
    prev_hand_pos = None

    with mp_face_mesh.FaceMesh(
        max_num_faces=1, refine_landmarks=True,
        min_detection_confidence=0.4, min_tracking_confidence=0.4,
    ) as face_mesh, mp_hands.Hands(
        max_num_hands=2,
        min_detection_confidence=0.4, min_tracking_confidence=0.4,
    ) as hands:

        while len(frames_data) < MAX_FRAMES:
            ret, frame = cap.read()
            if not ret:
                break

            rgb  = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            # Per-frame feature vector
            fv = np.zeros(N_FEATURES)

            # Face visible (0 or 1)
            face_result = face_mesh.process(rgb)
            if face_result.multi_face_landmarks:
                fv[0] = 1.0  # face visible
                lms         = face_result.multi_face_landmarks[0].landmark
                nose_x      = lms[1].x
                left_ear_x  = lms[234].x
                right_ear_x = lms[454].x
                face_width  = abs(right_ear_x - left_ear_x)
                if face_width > 0.01:
                    yaw  = (nose_x - (left_ear_x + right_ear_x) / 2) / face_width
                    fv[1] = float(yaw)                      # head yaw
                    fv[2] = 1.0 if abs(yaw) < 0.15 else 0.0  # gaze forward

                # Mouth openness (lip distance)
                upper_lip = lms[13].y
                lower_lip = lms[14].y
                fv[3] = abs(lower_lip - upper_lip)  # mouth open

            # Optical flow magnitude
            if prev_gray is not None:
                flow = cv2.calcOpticalFlowFarneback(
                    prev_gray, gray, None, 0.5, 3, 15, 3, 5, 1.2, 0)
                fv[4] = float(np.mean(np.sqrt(flow[..., 0]**2 + flow[..., 1]**2)))
            prev_gray = gray.copy()

            # Hand position + movement
            hand_result = hands.process(rgb)
            if hand_result.multi_hand_landmarks:
                wrist    = hand_result.multi_hand_landmarks[0].landmark[0]
                fv[5] = wrist.x   # hand x position
                fv[6] = wrist.y   # hand y position
                if prev_hand_pos is not None:
                    fv[7] = abs(wrist.x - prev_hand_pos[0])  # hand delta x
                    fv[8] = abs(wrist.y - prev_hand_pos[1])  # hand delta y
                prev_hand_pos = (wrist.x, wrist.y)
            else:
                prev_hand_pos = None

            # Frame index normalized (0-1) — gives LSTM sense of time position
            fv[9] = len(frames_data) / MAX_FRAMES

            frames_data.append(fv)

    cap.release()

    # Pad or truncate to MAX_FRAMES
    seq = np.array(frames_data) if frames_data else np.zeros((1, N_FEATURES))
    if len(seq) < MAX_FRAMES:
        pad = np.zeros((MAX_FRAMES - len(seq), N_FEATURES))
        seq = np.vstack([seq, pad])
    else:
        seq = seq[:MAX_FRAMES]

    return seq.astype(np.float32)


def extract_all_sequences(labels):
    """Extract sequences for all videos. Returns dict {video_id: sequence}."""
    print("\n" + "="*60)
    print("STEP 1: PER-FRAME SEQUENCE EXTRACTION")
    print("="*60)

    sequences = {}
    for label in labels:
        video_id = label["video_id"]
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
            continue

        print(f"  [{video_id}] {filename}...")
        seq = extract_frame_sequence(video_path)
        sequences[video_id] = seq
        np.save(os.path.join(SEQ_CSV_DIR, f"{video_id}.npy"), seq)

    print(f"\nExtracted {len(sequences)} sequences")
    return sequences


# ===========================================================================
# STEP 2: TRAIN LSTM PER DOMAIN
# ===========================================================================

DOMAIN_FEATURES_IDX = {
    # Which feature indices are most relevant per domain
    "social":   [0, 1, 2, 3, 4, 9],        # face, yaw, gaze, mouth, flow, time
    "rrb":      [4, 5, 6, 7, 8, 9],         # flow, hand pos, hand deltas, time
    "sensory":  [0, 1, 2, 4, 7, 8, 9],      # face, yaw, gaze, flow, hand deltas, time
    "language": [0, 2, 3, 4, 9],            # face, gaze, mouth, flow, time
}


def build_lstm_model(n_features: int, n_timesteps: int) -> tf.keras.Model:
    model = Sequential([
        Masking(mask_value=0.0, input_shape=(n_timesteps, n_features)),
        LSTM(32, return_sequences=True),
        Dropout(0.3),
        LSTM(16),
        Dropout(0.3),
        Dense(8, activation='relu'),
        Dense(1, activation='sigmoid'),
    ])
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
        loss='binary_crossentropy',
        metrics=['accuracy'],
    )
    return model


def train_domain_lstm(labels, sequences, domain: str):
    domain_labels = [l for l in labels if l["domain"] == domain]
    domain_ids    = [l["video_id"] for l in domain_labels if l["video_id"] in sequences]

    if len(domain_ids) < 4:
        print(f"\n  [SKIP] {domain}: only {len(domain_ids)} samples")
        return None

    feat_idx   = DOMAIN_FEATURES_IDX[domain]
    n_features = len(feat_idx)

    label_map  = {l["video_id"]: int(l["is_concern"]) for l in domain_labels}
    X = np.array([sequences[vid][:, feat_idx] for vid in domain_ids])
    y = np.array([label_map[vid] for vid in domain_ids])

    n_concern = int(sum(y == 1))
    n_typical = int(sum(y == 0))

    print(f"\n{'='*50}")
    print(f"Domain: {domain.upper()}  ({n_concern} concern, {n_typical} typical)")
    print(f"Input shape: {X.shape}  (samples x frames x features)")
    print(f"{'='*50}")

    # Scale per-feature across all samples
    scaler = StandardScaler()
    X_flat = X.reshape(-1, n_features)
    X_flat = scaler.fit_transform(X_flat)
    X_scaled = X_flat.reshape(X.shape)

    # Class weights
    class_weight = {
        0: len(y) / (2 * max(n_typical, 1)),
        1: len(y) / (2 * max(n_concern, 1)),
    }

    # LOOCV
    loo   = LeaveOneOut()
    preds = []
    trues = []

    print(f"\n  Running LOOCV ({len(domain_ids)} folds)...")
    for fold, (train_idx, test_idx) in enumerate(loo.split(X_scaled)):
        X_train, X_test = X_scaled[train_idx], X_scaled[test_idx]
        y_train, y_test = y[train_idx], y[test_idx]

        model = build_lstm_model(n_features, MAX_FRAMES)
        model.fit(
            X_train, y_train,
            epochs=EPOCHS,
            batch_size=min(BATCH_SIZE, len(X_train)),
            class_weight=class_weight,
            verbose=0,
            callbacks=[EarlyStopping(patience=15, restore_best_weights=True,
                                      monitor='loss')],
        )
        prob  = model.predict(X_test, verbose=0)[0][0]
        pred  = 1 if prob >= 0.5 else 0
        preds.append(pred)
        trues.append(y_test[0])
        print(f"    Fold {fold+1}/{len(domain_ids)}: true={y_test[0]} pred={pred} prob={prob:.2f}")

    acc = accuracy_score(trues, preds)
    print(f"\n  LSTM LOOCV Accuracy: {acc:.1%}")
    print(classification_report(trues, preds, target_names=["typical", "concern"]))

    # Train final model on ALL data
    print(f"  Training final model on all {len(domain_ids)} samples...")
    final_model = build_lstm_model(n_features, MAX_FRAMES)
    final_model.fit(
        X_scaled, y,
        epochs=EPOCHS,
        batch_size=BATCH_SIZE,
        class_weight=class_weight,
        verbose=0,
        callbacks=[EarlyStopping(patience=20, restore_best_weights=True,
                                  monitor='loss')],
    )

    # Save
    model_path  = os.path.join(OUTPUT_DIR, f"lstm_{domain}.keras")
    scaler_path = os.path.join(OUTPUT_DIR, f"scaler_lstm_{domain}.pkl")
    meta_path   = os.path.join(OUTPUT_DIR, f"meta_lstm_{domain}.json")

    final_model.save(model_path)
    joblib.dump(scaler, scaler_path)

    meta = {
        "domain":         domain,
        "model_type":     "LSTM",
        "feature_indices": feat_idx,
        "n_features":     n_features,
        "max_frames":     MAX_FRAMES,
        "loocv_accuracy": round(acc, 4),
        "n_samples":      len(domain_ids),
        "n_concern":      n_concern,
        "n_typical":      n_typical,
        "epochs":         EPOCHS,
    }
    with open(meta_path, "w") as f:
        json.dump(meta, f, indent=2)

    print(f"  Saved: {model_path}")
    return meta


def train_all_lstm(labels, sequences):
    print("\n\n" + "="*60)
    print("STEP 2: LSTM TRAINING  (100 epochs per fold)")
    print("="*60)

    summary = []
    for domain in ["social", "rrb", "sensory", "language"]:
        meta = train_domain_lstm(labels, sequences, domain)
        if meta:
            summary.append(meta)

    print("\n\n" + "="*60)
    print("FINAL SUMMARY")
    print("="*60)
    print(f"{'Domain':<12} {'Model':<8} {'LOOCV Acc':>10}  {'Status'}")
    print("-"*48)
    for m in summary:
        flag = "✓ Good" if m["loocv_accuracy"] >= 0.80 else "⚠ Needs more data"
        print(f"{m['domain']:<12} {'LSTM':<8} {m['loocv_accuracy']:.1%}  {flag}")

    print(f"\nModels saved to: {OUTPUT_DIR}/")
    return summary


# ===========================================================================
# MAIN
# ===========================================================================
if __name__ == "__main__":
    print("Baal Vikas — LSTM Behavior Model Training")
    print(f"Video folder : {VIDEO_FOLDER}")
    print(f"Labels CSV   : {LABELS_CSV}")
    print(f"Epochs       : {EPOCHS}")
    print(f"Max frames   : {MAX_FRAMES}")

    with open(LABELS_CSV, newline="", encoding="utf-8") as f:
        labels = list(csv.DictReader(f))

    # Check for cached sequences
    cached = all(
        os.path.exists(os.path.join(SEQ_CSV_DIR, f"{l['video_id']}.npy"))
        for l in labels
    )

    if cached:
        print(f"\nCached sequences found in: {SEQ_CSV_DIR}")
        ans = input("Re-extract sequences? (y/n): ").strip().lower()
        if ans == "y":
            sequences = extract_all_sequences(labels)
        else:
            print("Loading cached sequences...")
            sequences = {
                l["video_id"]: np.load(os.path.join(SEQ_CSV_DIR, f"{l['video_id']}.npy"))
                for l in labels
                if os.path.exists(os.path.join(SEQ_CSV_DIR, f"{l['video_id']}.npy"))
            }
    else:
        sequences = extract_all_sequences(labels)

    train_all_lstm(labels, sequences)