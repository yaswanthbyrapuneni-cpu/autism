"""
Shared ML feature extraction for training and inference.

This module is the single source of truth for sequence features:
- Video: (240, 1410)
- Audio: (80, 41)
"""

from pathlib import Path
from typing import Optional

import numpy as np
from loguru import logger

from config import Config

VIDEO_TARGET_FRAMES = 240
VIDEO_FEATURE_DIM = 1410  # 468*3 landmarks + 2 hand presence + 4 pose visibility

AUDIO_TARGET_WINDOWS = 80
AUDIO_FEATURE_DIM = 41    # 13 MFCC + 13 delta + 13 delta2 + RMS + ZCR


def _fit_or_pad_2d(array: np.ndarray, target_rows: int, target_cols: int) -> np.ndarray:
    """Resize 2D array to fixed shape using trim/pad."""
    out = np.asarray(array, dtype=np.float32)
    if out.ndim != 2:
        out = np.zeros((target_rows, target_cols), dtype=np.float32)

    if out.shape[0] > target_rows:
        idx = np.linspace(0, out.shape[0] - 1, target_rows, dtype=int)
        out = out[idx]
    elif out.shape[0] < target_rows:
        row_pad = np.zeros((target_rows - out.shape[0], out.shape[1]), dtype=np.float32)
        out = np.vstack([out, row_pad])

    if out.shape[1] > target_cols:
        out = out[:, :target_cols]
    elif out.shape[1] < target_cols:
        col_pad = np.zeros((out.shape[0], target_cols - out.shape[1]), dtype=np.float32)
        out = np.hstack([out, col_pad])

    return out.astype(np.float32, copy=False)


def extract_video_features(
    video_path: str,
    target_frames: int = VIDEO_TARGET_FRAMES,
) -> Optional[np.ndarray]:
    """
    Extract video sequence features with shape (target_frames, 1410).
    """
    try:
        import cv2
        import mediapipe as mp

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            logger.error(f"Failed to open video: {video_path}")
            return None

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if total_frames <= 0:
            cap.release()
            logger.warning(f"Video has no decodable frames: {video_path}")
            return np.zeros((target_frames, VIDEO_FEATURE_DIM), dtype=np.float32)

        frame_indices = np.linspace(0, total_frames - 1, target_frames, dtype=int)
        sequence = []

        mp_face_mesh = mp.solutions.face_mesh
        mp_hands = mp.solutions.hands
        mp_pose = mp.solutions.pose

        with (
            mp_face_mesh.FaceMesh(
                max_num_faces=1,
                refine_landmarks=False,  # 468 landmarks
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            ) as face_mesh,
            mp_hands.Hands(
                max_num_hands=2,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            ) as hands,
            mp_pose.Pose(
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            ) as pose,
        ):
            for frame_idx in frame_indices:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(frame_idx))
                ret, frame = cap.read()
                if not ret:
                    sequence.append(np.zeros((VIDEO_FEATURE_DIM,), dtype=np.float32))
                    continue

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                face_results = face_mesh.process(rgb)
                hand_results = hands.process(rgb)
                pose_results = pose.process(rgb)

                frame_features = []

                # 468 * 3 = 1404
                if face_results.multi_face_landmarks:
                    face = face_results.multi_face_landmarks[0]
                    for lm in face.landmark:
                        frame_features.extend([lm.x, lm.y, lm.z])
                else:
                    frame_features.extend([0.0] * 1404)

                # hand presence (2)
                left_hand = 1.0 if hand_results.multi_hand_landmarks else 0.0
                right_hand = 1.0 if (
                    hand_results.multi_hand_landmarks
                    and len(hand_results.multi_hand_landmarks) > 1
                ) else 0.0
                frame_features.extend([left_hand, right_hand])

                # pose visibility (4)
                if pose_results.pose_landmarks:
                    nose = pose_results.pose_landmarks.landmark[0]
                    left_shoulder = pose_results.pose_landmarks.landmark[11]
                    right_shoulder = pose_results.pose_landmarks.landmark[12]
                    avg_vis = (nose.visibility + left_shoulder.visibility + right_shoulder.visibility) / 3.0
                    frame_features.extend(
                        [nose.visibility, left_shoulder.visibility, right_shoulder.visibility, avg_vis]
                    )
                else:
                    frame_features.extend([0.0] * 4)

                if len(frame_features) != VIDEO_FEATURE_DIM:
                    if len(frame_features) > VIDEO_FEATURE_DIM:
                        frame_features = frame_features[:VIDEO_FEATURE_DIM]
                    else:
                        frame_features.extend([0.0] * (VIDEO_FEATURE_DIM - len(frame_features)))

                sequence.append(np.asarray(frame_features, dtype=np.float32))

        cap.release()
        video_features = np.asarray(sequence, dtype=np.float32)
        return _fit_or_pad_2d(video_features, target_frames, VIDEO_FEATURE_DIM)

    except Exception as e:
        logger.error(f"Video feature extraction failed: {e}")
        return None


def _extract_audio_window(window: np.ndarray, sr: int) -> np.ndarray:
    import librosa

    if len(window) == 0:
        return np.zeros((AUDIO_FEATURE_DIM,), dtype=np.float32)

    mfcc = librosa.feature.mfcc(
        y=window,
        sr=sr,
        n_mfcc=13,
        n_fft=512,
        hop_length=160,
    )

    if mfcc.size == 0:
        return np.zeros((AUDIO_FEATURE_DIM,), dtype=np.float32)

    mfcc_mean = np.mean(mfcc, axis=1)

    delta = librosa.feature.delta(mfcc)
    delta_mean = np.mean(delta, axis=1) if delta.size > 0 else np.zeros((13,), dtype=np.float32)

    delta2 = librosa.feature.delta(mfcc, order=2)
    delta2_mean = np.mean(delta2, axis=1) if delta2.size > 0 else np.zeros((13,), dtype=np.float32)

    rms = float(librosa.feature.rms(y=window)[0, 0])
    zcr = float(librosa.feature.zero_crossing_rate(window)[0, 0])

    feature = np.concatenate([mfcc_mean, delta_mean, delta2_mean, [rms, zcr]])
    if feature.shape[0] != AUDIO_FEATURE_DIM:
        feature = _fit_or_pad_2d(feature.reshape(1, -1), 1, AUDIO_FEATURE_DIM).reshape(-1)
    return feature.astype(np.float32, copy=False)


def extract_audio_features(
    audio_path: str,
    target_windows: int = AUDIO_TARGET_WINDOWS,
) -> Optional[np.ndarray]:
    """
    Extract audio sequence features with shape (target_windows, 41).
    """
    try:
        import librosa

        if not Path(audio_path).exists():
            logger.error(f"Audio file not found: {audio_path}")
            return None

        y, sr = librosa.load(audio_path, sr=Config.AUDIO_SAMPLE_RATE, duration=30.0)
        if y is None or len(y) == 0:
            return np.zeros((target_windows, AUDIO_FEATURE_DIM), dtype=np.float32)

        window_len = int(0.1 * sr)
        hop_len = window_len
        windows = []

        for i in range(0, len(y), hop_len):
            window = y[i:i + window_len]
            if len(window) < window_len:
                window = np.pad(window, (0, window_len - len(window)))
            windows.append(_extract_audio_window(window, sr))

        audio_seq = np.asarray(windows, dtype=np.float32)
        return _fit_or_pad_2d(audio_seq, target_windows, AUDIO_FEATURE_DIM)

    except Exception as e:
        logger.error(f"Audio feature extraction failed: {e}")
        return None
