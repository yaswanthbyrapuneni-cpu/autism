"""
autism_video_analysis.py
========================
Autism-specific video feature extraction for all 7 protocol tasks.

Reuses VideoAnalyzer from face_detection.py for frame-level analysis
and adds gesture detection, repetitive motion, and per-task windowing.

Features extracted:
  1. head_pose_metrics        - Head turn latency, success, face-toward-camera %
  2. gaze_attention_metrics   - Gaze direction, joint attention follow, stability
  3. gesture_imitation_metrics- Clap/wave/tap detection, imitation success, latency
  4. repetitive_motion_metrics- Optical flow periodicity, RRB segments, intensity
  5. emotion_regulation_metrics- Emotion variance, distress events, flat affect
"""

import time

import cv2
import numpy as np
import mediapipe as mp
from typing import Dict, List, Optional, Tuple
from loguru import logger

from config import Config


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
HEAD_TURN_SUCCESS_DEG      = 15.0  # Min yaw change for a successful head turn
HEAD_TURN_WINDOW_S         = 60.0  # Seconds after prompt to look for response
                                    # Autistic children may have extended processing time
                                    # up to 1 minute — delayed response ≠ no response
GAZE_CENTER_TOLERANCE      = 0.15  # Iris ratio deviation = "center"

# Head oscillation (rhythmic head rotation = RRB signal, not attention failure)
HEAD_OSC_MIN_REVERSALS     = 6     # Min yaw direction reversals to qualify as oscillation
HEAD_OSC_YAW_THRESHOLD_DEG = 8.0  # Min yaw change per reversal to count
CLAP_DIST_THRESHOLD     = 0.18   # Normalised wrist distance for clap
WAVE_LATERAL_THRESHOLD  = 0.05   # Per-frame lateral wrist delta for wave
WAVE_MIN_REVERSALS      = 2      # Direction reversals to qualify as wave
TAP_VERTICAL_THRESHOLD  = 0.05   # Per-frame vertical wrist delta for tap
TAP_MIN_REPS            = 3      # Min repeats to qualify as tap
OPTICAL_FLOW_RRB_THRESH = 2.5    # Mean flow magnitude (px/frame) â†’ RRB motion
OPTICAL_FLOW_MIN_SECS   = 1.5    # Min duration of a repetitive segment
DISTRESS_FEAR_THRESH    = 0.40   # Fear/sadness spike = distress event
FLAT_AFFECT_VAR_THRESH  = 0.08   # Emotion variance below = flat affect

# Runtime performance controls
ANALYSIS_TARGET_FPS = max(
    1.0,
    float(getattr(Config, "AUTISM_ANALYSIS_TARGET_FPS", 5.0)),
)
ANALYSIS_MAX_WIDTH = max(
    320,
    int(getattr(Config, "AUTISM_ANALYSIS_MAX_WIDTH", 640)),
)
ANALYSIS_PROGRESS_INTERVAL_S = max(
    10,
    int(getattr(Config, "AUTISM_ANALYSIS_PROGRESS_INTERVAL_S", 30)),
)


class VideoAnalyzer:
    """
    Lightweight in-module video analyzer used by AutismVideoAnalyzer.
    This replaces the missing legacy `face_detection.VideoAnalyzer`.
    """

    def __init__(self, video_path: str):
        self.video_path = video_path
        self.video_capture = None
        self.fps = 30.0
        self.total_frames = 0
        self._face_mesh = mp.solutions.face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=getattr(Config, "MEDIAPIPE_MIN_DETECTION_CONFIDENCE", 0.5),
            min_tracking_confidence=getattr(Config, "MEDIAPIPE_MIN_TRACKING_CONFIDENCE", 0.5),
        )

    def open_video(self, hint_metadata: dict = None) -> bool:
        self.video_capture = cv2.VideoCapture(self.video_path)
        if not self.video_capture or not self.video_capture.isOpened():
            return False

        raw_fps    = float(self.video_capture.get(cv2.CAP_PROP_FPS) or 0)
        raw_frames = int(self.video_capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        # Chrome WebM gives fps=1000 (timebase) and frame_count=-9223372036854775808
        # Use pre-computed ffprobe metadata when available, otherwise fall back to 30
        if hint_metadata:
            self.fps          = float(hint_metadata.get("fps", raw_fps) or 30.0)
            self.total_frames = int(hint_metadata.get("frame_count", 0) or 0)
        else:
            # Sanity-check raw OpenCV values
            self.fps          = raw_fps if (1.0 < raw_fps < 500.0) else 30.0
            self.total_frames = raw_frames if raw_frames > 0 else 0

        if self.fps <= 0:
            self.fps = 30.0

        return True

    def close_video(self):
        if self.video_capture is not None:
            self.video_capture.release()
            self.video_capture = None
        try:
            self._face_mesh.close()
        except Exception:
            pass

    def analyze_frame(self, frame: np.ndarray, frame_number: int) -> Dict:
        out = {
            "frame_number": frame_number,
            "face_detected": False,
            "mesh_detected": False,
            "yaw": 0.0,
            "pitch": 0.0,
            "roll": 0.0,
            "yaw_angle": 0.0,
            "pitch_angle": 0.0,
            "roll_angle": 0.0,
            "gaze_ok": 0.0,
            "gaze_horizontal": 0.5,
            "gaze_vertical": 0.5,
            "smile_score": 0.0,
            "sadness_score": 0.0,
            "fear_score": 0.0,
            "nervousness_score": 0.0,
            "mouth_openness": 0.0,
        }

        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = self._face_mesh.process(rgb)
            if not result.multi_face_landmarks:
                return out

            lms = result.multi_face_landmarks[0].landmark
            # Landmark indices from MediaPipe FaceMesh.
            nose = lms[1]
            left_face = lms[234]
            right_face = lms[454]
            top_face = lms[10]
            bottom_face = lms[152]
            left_eye = lms[33]
            right_eye = lms[263]
            mouth_left = lms[61]
            mouth_right = lms[291]
            mouth_upper = lms[13]
            mouth_lower = lms[14]

            face_w = max(abs(right_face.x - left_face.x), 1e-4)
            face_h = max(abs(bottom_face.y - top_face.y), 1e-4)
            face_cx = (left_face.x + right_face.x) * 0.5
            face_cy = (top_face.y + bottom_face.y) * 0.5

            yaw = float(np.clip(((nose.x - face_cx) / face_w) * 120.0, -45.0, 45.0))
            pitch = float(np.clip(((nose.y - face_cy) / face_h) * 120.0, -35.0, 35.0))
            roll = float(
                np.degrees(
                    np.arctan2((right_eye.y - left_eye.y), (right_eye.x - left_eye.x + 1e-6))
                )
            )

            eye_w = max(abs(right_eye.x - left_eye.x), 1e-4)
            gaze_h = float(np.clip((nose.x - left_eye.x) / eye_w, 0.0, 1.0))
            gaze_v = float(np.clip((nose.y - top_face.y) / face_h, 0.0, 1.0))
            mouth_open = float(np.clip(abs(mouth_lower.y - mouth_upper.y) / face_h, 0.0, 1.0))
            smile_extent = float(np.clip(abs(mouth_right.x - mouth_left.x) / face_w, 0.0, 1.0))
            smile_score = float(np.clip((smile_extent - 0.35) * 2.0, 0.0, 1.0))

            fear_score = float(np.clip((mouth_open - 0.25) * 2.0, 0.0, 1.0))
            sadness_score = float(np.clip((0.7 - smile_score) * 0.5 + max(0.0, pitch / 35.0) * 0.3, 0.0, 1.0))
            nervousness_score = float(np.clip(0.4 * fear_score + 0.3 * abs(yaw) / 45.0 + 0.2 * (1.0 - smile_score), 0.0, 1.0))

            out.update(
                {
                    "face_detected": True,
                    "mesh_detected": True,
                    "yaw": round(yaw, 4),
                    "pitch": round(pitch, 4),
                    "roll": round(roll, 4),
                    "yaw_angle": round(yaw, 4),
                    "pitch_angle": round(pitch, 4),
                    "roll_angle": round(roll, 4),
                    "gaze_ok": 1.0,
                    "gaze_horizontal": round(gaze_h, 4),
                    "gaze_vertical": round(gaze_v, 4),
                    "smile_score": round(smile_score, 4),
                    "sadness_score": round(sadness_score, 4),
                    "fear_score": round(fear_score, 4),
                    "nervousness_score": round(nervousness_score, 4),
                    "mouth_openness": round(mouth_open, 4),
                }
            )
        except Exception:
            # Keep defaults for failed frame analysis.
            pass

        return out


class AutismVideoAnalyzer:
    """
    Extracts all autism-relevant video features from a single 12-minute
    recording. Call analyze() once and receive all 5 feature groups.
    """

    def __init__(self, video_path: str):
        self.video_path = video_path

        # Reuse existing VideoAnalyzer for per-frame face/gaze/emotion
        self._analyzer = VideoAnalyzer(video_path)

        # Separate MediaPipe hands instance for full 21-kp landmarks
        self._mp_hands = mp.solutions.hands
        self._hands = self._mp_hands.Hands(
            max_num_hands=2,
            min_detection_confidence=getattr(Config, "MEDIAPIPE_MIN_DETECTION_CONFIDENCE", 0.5),
            min_tracking_confidence=getattr(Config, "MEDIAPIPE_MIN_TRACKING_CONFIDENCE", 0.5),
        )

        # Populated after open_video()
        self.fps: float = 30.0
        self.total_frames: int = 0
        self.frame_stride: int = 1
        self.analysis_fps: float = 30.0

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def open(self, hint_metadata: dict = None) -> bool:
        ok = self._analyzer.open_video(hint_metadata=hint_metadata)
        if ok:
            self.fps = self._analyzer.fps
            self.total_frames = self._analyzer.total_frames
            self.frame_stride = _compute_frame_stride(self.fps, ANALYSIS_TARGET_FPS)
            self.analysis_fps = self.fps / self.frame_stride if self.fps > 0 else ANALYSIS_TARGET_FPS
        return ok

    def close(self):
        try:
            self._analyzer.close_video()
        except Exception:
            pass
        try:
            self._hands.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------
    def analyze(self, task_executions: List[Dict], hint_metadata: dict = None) -> Dict:
        """
        Full autism feature extraction for a session.

        Args:
            task_executions: list of task dicts from autism_task_executions,
                each has:  task_name, task_number, start_time, end_time,
                           trial_data (optional)

        Returns:
            Dict matching autism_features_metrics columns:
            {
              head_pose_metrics, gaze_attention_metrics,
              gesture_imitation_metrics, repetitive_motion_metrics,
              emotion_regulation_metrics, quality_metrics
            }
        """
        if not self.open(hint_metadata=hint_metadata):
            return _empty_features()

        try:
            logger.info(
                "[AutismVideo] Analysis started - "
                f"source_frames={self.total_frames}, source_fps={self.fps:.1f}, "
                f"stride={self.frame_stride}, analysis_fps={self.analysis_fps:.2f}, "
                f"max_width={ANALYSIS_MAX_WIDTH}"
            )

            # ---- Step 1: Single pass - collect per-frame data ----
            all_frames = []   # face/gaze/emotion per analyzed frame
            hand_frames = []  # hand keypoints per analyzed frame
            flow_frames = []  # optical flow mag + timestamp per analyzed frame

            cap = self._analyzer.video_capture  # already opened

            prev_gray: Optional[np.ndarray] = None
            source_frame_idx = 0
            analyzed_frames = 0
            pass_start = time.perf_counter()
            next_progress_at = float(ANALYSIS_PROGRESS_INTERVAL_S)

            while True:
                ret, frame = cap.read()
                if not ret:
                    break

                # Keep source timeline in sync but only run expensive inference
                # on a sampled subset of frames.
                if self.frame_stride > 1 and (source_frame_idx % self.frame_stride) != 0:
                    source_frame_idx += 1
                    continue

                analysis_frame = _resize_for_analysis(frame, ANALYSIS_MAX_WIDTH)

                # (a) Face + gaze + emotion via existing analyzer
                face_data = self._analyzer.analyze_frame(analysis_frame, source_frame_idx)
                all_frames.append(face_data)

                # (b) Hand keypoints (full 21-kp per hand)
                rgb = cv2.cvtColor(analysis_frame, cv2.COLOR_BGR2RGB)
                hand_result = self._hands.process(rgb)
                hand_frame = _extract_hand_frame(hand_result, analysis_frame.shape)
                hand_frame["time"] = source_frame_idx / self.fps if self.fps else 0.0
                hand_frames.append(hand_frame)

                # (c) Optical flow for repetitive motion
                gray = cv2.cvtColor(analysis_frame, cv2.COLOR_BGR2GRAY)
                if prev_gray is not None and prev_gray.shape == gray.shape:
                    flow = cv2.calcOpticalFlowFarneback(
                        prev_gray, gray, None,
                        pyr_scale=0.5, levels=3, winsize=15,
                        iterations=3, poly_n=5, poly_sigma=1.2, flags=0
                    )
                    mag = float(np.mean(np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2)))
                else:
                    mag = 0.0
                flow_frames.append({"time": hand_frame["time"], "mag": mag})
                prev_gray = gray

                analyzed_frames += 1
                source_frame_idx += 1

                elapsed = time.perf_counter() - pass_start
                if elapsed >= next_progress_at:
                    source_seconds = source_frame_idx / self.fps if self.fps else 0.0
                    logger.info(
                        "[AutismVideo] Progress - "
                        f"analyzed={analyzed_frames} frames, source_time={source_seconds:.1f}s, "
                        f"elapsed={elapsed:.1f}s"
                    )
                    next_progress_at += float(ANALYSIS_PROGRESS_INTERVAL_S)

            total_elapsed = time.perf_counter() - pass_start
            logger.info(
                "[AutismVideo] Frame pass complete - "
                f"source_frames={source_frame_idx}, analyzed_frames={analyzed_frames}, "
                f"elapsed={total_elapsed:.1f}s"
            )

            # ---- Step 2: Build task index lookup ----
            task_map = _build_task_map(task_executions)

            # ---- Step 3: Extract per-feature-group metrics ----
            head_pose       = self._extract_head_pose_metrics(all_frames, task_map)
            gaze_attention  = self._extract_gaze_attention_metrics(all_frames, task_map)
            gesture_imitation = self._extract_gesture_imitation_metrics(
                all_frames, hand_frames, task_map
            )
            repetitive_motion = self._extract_repetitive_motion_metrics(
                flow_frames, hand_frames, task_map
            )
            emotion_regulation = self._extract_emotion_regulation_metrics(
                all_frames, task_map
            )
            quality = self._compute_quality_metrics(
                all_frames,
                task_map,
                analyzed_frames=analyzed_frames,
                source_frames_seen=source_frame_idx,
            )

            return {
                "head_pose_metrics":         head_pose,
                "gaze_attention_metrics":    gaze_attention,
                "gesture_imitation_metrics": gesture_imitation,
                "repetitive_motion_metrics": repetitive_motion,
                "emotion_regulation_metrics": emotion_regulation,
                "quality_metrics":           quality,
            }

        except Exception as e:
            logger.error(f"Autism video analysis failed: {e}")
            return _empty_features()

        finally:
            self.close()

    # ==================================================================
    # 1. HEAD POSE METRICS
    #    - Per-trial head turn latency for response_to_name
    #    - Success flag (turned â‰¥ HEAD_TURN_SUCCESS_DEG within window)
    #    - Face-toward-camera % for each task
    # ==================================================================
    def _extract_head_pose_metrics(
        self, all_frames: List[Dict], task_map: Dict
    ) -> Dict:

        result: Dict = {"tasks": {}, "overall": {}}

        # ---- response_to_name: per-trial head turn latency ----
        rtn = task_map.get("response_to_name")
        if rtn:
            trials_out = []
            trial_data = (rtn.get("trial_data") or {}).get("trials", [])
            task_frames = _frames_in_window(all_frames, rtn["start_time"], rtn["end_time"], self.fps)
            baseline_yaw = _compute_baseline_yaw(task_frames)

            for trial in trial_data:
                prompt_t = float(trial.get("prompt_time", 0.0))
                window_end = prompt_t + HEAD_TURN_WINDOW_S

                # frames after this prompt
                response_frames = [
                    f for f in task_frames
                    if f["frame_number"] / self.fps >= prompt_t
                    and f["frame_number"] / self.fps <= window_end
                    and f.get("mesh_detected")
                ]

                latency, turn_deg, success = _compute_head_turn_response(
                    response_frames, baseline_yaw, self.fps, prompt_t
                )

                trials_out.append({
                    "trial": int(trial.get("trial", 0)),
                    "prompt_time": float(prompt_t),
                    "latency_seconds": latency,
                    "turn_degrees": float(turn_deg),
                    "success": bool(success),
                })

            successes = [t["success"] for t in trials_out]
            latencies = [t["latency_seconds"] for t in trials_out if t["latency_seconds"] is not None]

            result["tasks"]["response_to_name"] = {
                "success_rate": float(sum(successes) / len(successes)) if successes else 0.0,
                "avg_latency_seconds": float(np.mean(latencies)) if latencies else None,
                "trials": trials_out,
            }

        # ---- per-task face toward camera % + avg head angles ----
        for task_name, task_info in task_map.items():
            frames = _frames_in_window(
                all_frames, task_info["start_time"], task_info["end_time"], self.fps
            )
            mesh_frames = [f for f in frames if f.get("mesh_detected")]
            if not mesh_frames:
                continue

            yaws   = [f["yaw_angle"]   for f in mesh_frames]
            pitches= [f["pitch_angle"] for f in mesh_frames]
            rolls  = [f["roll_angle"]  for f in mesh_frames]

            forward = sum(
                1 for f in mesh_frames
                if abs(f["yaw_angle"]) <= HEAD_TURN_SUCCESS_DEG
            )

            result["tasks"].setdefault(task_name, {})
            result["tasks"][task_name]["face_toward_camera_pct"] = float(forward / len(mesh_frames))
            result["tasks"][task_name]["avg_yaw"]   = float(np.mean(yaws))
            result["tasks"][task_name]["avg_pitch"] = float(np.mean(pitches))
            result["tasks"][task_name]["avg_roll"]  = float(np.mean(rolls))

        # ---- overall ----
        mesh_all = [f for f in all_frames if f.get("mesh_detected")]
        if mesh_all:
            # Detect rhythmic head oscillation across full session
            # This is an RRB signal — periodic head rotation, not just distraction
            all_yaws = [f["yaw_angle"] for f in mesh_all]
            head_oscillation_score = _detect_head_oscillation(all_yaws, self.fps)

            result["overall"] = {
                "avg_yaw":   float(np.mean(all_yaws)),
                "avg_pitch": float(np.mean([f["pitch_angle"] for f in mesh_all])),
                "face_toward_camera_pct": float(
                    sum(1 for f in mesh_all if abs(f["yaw_angle"]) <= HEAD_TURN_SUCCESS_DEG)
                    / len(mesh_all)
                ),
                # 0.0 = no oscillation, 1.0 = continuous rhythmic head rotation
                # Fed into RRB domain scoring, NOT social communication
                "head_oscillation_score": round(head_oscillation_score, 4),
            }

        return result

    # ==================================================================
    # 2. GAZE & ATTENTION METRICS
    #    - Per-trial joint attention follow (gaze shift after point gesture)
    #    - Gaze direction distribution per task
    #    - Gaze stability per task
    # ==================================================================
    def _extract_gaze_attention_metrics(
        self, all_frames: List[Dict], task_map: Dict
    ) -> Dict:

        result: Dict = {"tasks": {}, "overall": {}}

        # ---- joint_attention: per-trial gaze shift after pointing ----
        ja = task_map.get("joint_attention")
        if ja:
            trials_out = []
            trial_data = (ja.get("trial_data") or {}).get("trials", [])
            task_frames = _frames_in_window(all_frames, ja["start_time"], ja["end_time"], self.fps)

            for trial in trial_data:
                prompt_t = float(trial.get("prompt_time", 0.0))
                direction = trial.get("point_direction", "center")  # "left"/"right"/"center"
                window_end = prompt_t + HEAD_TURN_WINDOW_S

                response_frames = [
                    f for f in task_frames
                    if f["frame_number"] / self.fps >= prompt_t
                    and f["frame_number"] / self.fps <= window_end
                    and f.get("mesh_detected")
                    and f.get("gaze_ok", 0.0) > 0
                ]

                followed, latency, gaze_dir = _compute_gaze_follow(
                    response_frames, direction, self.fps, prompt_t
                )

                trials_out.append({
                    "trial": int(trial.get("trial", 0)),
                    "point_direction": direction,
                    "followed": bool(followed),
                    "latency_seconds": latency,
                    "observed_gaze_direction": gaze_dir,
                })

            follows = [t["followed"] for t in trials_out]
            latencies = [t["latency_seconds"] for t in trials_out if t["latency_seconds"] is not None]

            result["tasks"]["joint_attention"] = {
                "follow_success_rate": float(sum(follows) / len(follows)) if follows else 0.0,
                "avg_latency_seconds": float(np.mean(latencies)) if latencies else None,
                "trials": trials_out,
            }

        # ---- per-task gaze distribution + stability ----
        for task_name, task_info in task_map.items():
            frames = _frames_in_window(
                all_frames, task_info["start_time"], task_info["end_time"], self.fps
            )
            gaze_frames = [
                f for f in frames
                if f.get("mesh_detected") and f.get("gaze_ok", 0.0) > 0
            ]
            if not gaze_frames:
                continue

            dist = _gaze_direction_distribution(gaze_frames)
            stability = _gaze_stability_score(gaze_frames)

            result["tasks"].setdefault(task_name, {})
            result["tasks"][task_name]["gaze_distribution"] = dist
            result["tasks"][task_name]["gaze_stability_score"] = float(stability)

        # ---- overall gaze stats ----
        gaze_all = [
            f for f in all_frames
            if f.get("mesh_detected") and f.get("gaze_ok", 0.0) > 0
        ]
        if gaze_all:
            result["overall"] = {
                "gaze_distribution": _gaze_direction_distribution(gaze_all),
                "gaze_stability_score": float(_gaze_stability_score(gaze_all)),
            }

        return result

    # ==================================================================
    # 3. GESTURE & IMITATION METRICS
    #    - Per-trial gesture detection (clap / wave / tap)
    #    - Imitation success + latency
    #    - Uses full 21-keypoint hand landmarks
    # ==================================================================
    def _extract_gesture_imitation_metrics(
        self,
        all_frames: List[Dict],
        hand_frames: List[Dict],
        task_map: Dict,
    ) -> Dict:

        result: Dict = {"tasks": {}}

        imitation = task_map.get("imitation")
        if not imitation:
            return result

        trial_data = (imitation.get("trial_data") or {}).get("trials", [])
        task_start = imitation["start_time"]
        task_end   = imitation["end_time"]

        # Hand frames for the imitation task window
        hand_window = _hand_frames_in_window(hand_frames, task_start, task_end, self.fps)

        trials_out = []
        for trial in trial_data:
            prompt_t   = float(trial.get("prompt_time", 0.0))
            action     = trial.get("action", "")      # "clap" / "wave" / "tap"
            window_end = prompt_t + HEAD_TURN_WINDOW_S + 1.0  # 4 sec window

            trial_hand = [
                h for h in hand_window
                if h["time"] >= prompt_t and h["time"] <= window_end
            ]

            detected, latency, quality = False, None, 0.0

            if action == "clap":
                detected, latency, quality = _detect_clap(trial_hand, self.fps, prompt_t)
            elif action == "wave":
                detected, latency, quality = _detect_wave(trial_hand, self.fps, prompt_t)
            elif action == "tap":
                detected, latency, quality = _detect_tap(trial_hand, self.fps, prompt_t)

            trials_out.append({
                "trial":    int(trial.get("trial", 0)),
                "action":   action,
                "detected": bool(detected),
                "latency_seconds": float(latency) if latency is not None else None,
                "quality":  float(quality),
            })

        success_flags = [t["detected"] for t in trials_out]
        latencies = [t["latency_seconds"] for t in trials_out if t["latency_seconds"] is not None]

        result["tasks"]["imitation"] = {
            "success_rate": float(sum(success_flags) / len(success_flags)) if success_flags else 0.0,
            "avg_latency_seconds": float(np.mean(latencies)) if latencies else None,
            "gestures": trials_out,
        }

        return result

    # ==================================================================
    # 4. REPETITIVE MOTION METRICS (RRB domain)
    #    - Optical flow magnitude â†’ periodicity (FFT)
    #    - Segments with sustained repetitive motion
    #    - Hand flapping vs body rocking classification
    # ==================================================================
    def _extract_repetitive_motion_metrics(
        self,
        flow_frames: List[Dict],
        hand_frames: List[Dict],
        task_map: Dict,
    ) -> Dict:

        if not flow_frames:
            return {"segments": [], "total_duration_seconds": 0.0, "rrb_score": 0.0}

        flow_arr = np.array(
            [float(frame.get("mag", 0.0) or 0.0) for frame in flow_frames],
            dtype=np.float32,
        )
        flow_times = np.array(
            [
                float(frame.get("time", idx / max(self.analysis_fps, 1.0)))
                for idx, frame in enumerate(flow_frames)
            ],
            dtype=np.float32,
        )

        if flow_times.size >= 2:
            deltas = np.diff(flow_times)
            positive = deltas[deltas > 1e-6]
            effective_fps = float(1.0 / np.median(positive)) if positive.size else max(self.analysis_fps, 1.0)
        else:
            effective_fps = max(self.analysis_fps, 1.0)

        # ---- Detect high-motion segments ----
        above = flow_arr > OPTICAL_FLOW_RRB_THRESH
        segments = []
        min_frames = max(1, int(OPTICAL_FLOW_MIN_SECS * effective_fps))

        i = 0
        while i < len(above):
            if above[i]:
                j = i
                while j < len(above) and above[j]:
                    j += 1
                if (j - i) >= min_frames:
                    t_start = float(flow_times[i])
                    t_end = float(flow_times[j - 1]) if (j - 1) < len(flow_times) else t_start
                    if t_end < t_start:
                        t_end = t_start
                    intensity = float(np.mean(flow_arr[i:j]))

                    # Classify via hand motion vs body
                    motion_type = _classify_motion_type(
                        hand_frames[i:j], flow_arr[i:j]
                    )

                    # Periodicity check via FFT
                    seg_flow = flow_arr[i:j]
                    is_periodic = _check_periodicity(seg_flow, effective_fps)

                    if is_periodic:
                        segments.append({
                            "start_seconds": round(t_start, 2),
                            "end_seconds":   round(t_end, 2),
                            "duration_seconds": round(t_end - t_start, 2),
                            "type":          motion_type,
                            "intensity":     round(intensity / 10.0, 3),  # normalise ~0-1
                        })
                i = j
            else:
                i += 1

        total_duration = sum(s["duration_seconds"] for s in segments)
        if self.total_frames and self.fps:
            video_duration = self.total_frames / self.fps
        elif len(flow_times) >= 2:
            video_duration = float(flow_times[-1] - flow_times[0])
        else:
            video_duration = 1.0

        # RRB score: proportion of video in repetitive motion, capped at 1.0
        rrb_score = float(np.clip(total_duration / max(video_duration * 0.5, 1.0), 0.0, 1.0))

        return {
            "segments":               segments,
            "total_duration_seconds": round(total_duration, 2),
            "rrb_score":              round(rrb_score, 4),
        }

    # ==================================================================
    # 5. EMOTION REGULATION METRICS
    #    - Per-task emotion profile (avg smile/sadness/fear/nervousness)
    #    - Emotion variance (range of expressions)
    #    - Distress events (fear/sadness spike during transitions)
    #    - Flat affect detection (low variance)
    # ==================================================================
    def _extract_emotion_regulation_metrics(
        self, all_frames: List[Dict], task_map: Dict
    ) -> Dict:

        result: Dict = {"tasks": {}, "distress_events": [], "overall": {}}

        for task_name, task_info in task_map.items():
            frames = _frames_in_window(
                all_frames, task_info["start_time"], task_info["end_time"], self.fps
            )
            face_frames = [f for f in frames if f.get("face_detected")]
            if not face_frames:
                continue

            smile_vals      = [f.get("smile_score", 0.0)      for f in face_frames]
            sadness_vals    = [f.get("sadness_score", 0.0)    for f in face_frames]
            fear_vals       = [f.get("fear_score", 0.0)       for f in face_frames]
            nervousness_vals= [f.get("nervousness_score", 0.0) for f in face_frames]
            mouth_vals      = [f.get("mouth_openness", 0.0)   for f in face_frames]

            avg_smile       = float(np.mean(smile_vals))
            avg_sadness     = float(np.mean(sadness_vals))
            avg_fear        = float(np.mean(fear_vals))
            avg_nervousness = float(np.mean(nervousness_vals))

            # Emotion variance â€” std of combined positive/negative expression
            combined = np.array(smile_vals) - np.array(sadness_vals) - np.array(fear_vals)
            emotion_variance = float(np.std(combined))

            # Flat affect: low smile variance and low overall expression
            flat_affect = bool(
                emotion_variance < FLAT_AFFECT_VAR_THRESH
                and avg_smile < 0.15
            )

            result["tasks"][task_name] = {
                "emotion_profile": {
                    "avg_smile":       round(avg_smile, 4),
                    "avg_sadness":     round(avg_sadness, 4),
                    "avg_fear":        round(avg_fear, 4),
                    "avg_nervousness": round(avg_nervousness, 4),
                    "avg_mouth_openness": round(float(np.mean(mouth_vals)), 4),
                },
                "emotion_variance": round(emotion_variance, 4),
                "flat_affect":      flat_affect,
            }

            # Distress events: sustained fear/sadness above threshold
            distress = _detect_distress_events(face_frames, task_name, self.fps)
            result["distress_events"].extend(distress)

        # ---- Overall emotion summary ----
        all_face = [f for f in all_frames if f.get("face_detected")]
        if all_face:
            combined_all = (
                np.array([f.get("smile_score", 0.0) for f in all_face])
                - np.array([f.get("sadness_score", 0.0) for f in all_face])
                - np.array([f.get("fear_score", 0.0) for f in all_face])
            )
            result["overall"] = {
                "avg_smile":       round(float(np.mean([f.get("smile_score", 0.0)      for f in all_face])), 4),
                "avg_fear":        round(float(np.mean([f.get("fear_score", 0.0)       for f in all_face])), 4),
                "avg_sadness":     round(float(np.mean([f.get("sadness_score", 0.0)    for f in all_face])), 4),
                "avg_nervousness": round(float(np.mean([f.get("nervousness_score", 0.0) for f in all_face])), 4),
                "emotion_variance": round(float(np.std(combined_all)), 4),
                "distress_event_count": len(result["distress_events"]),
            }

        return result

    # ==================================================================
    # QUALITY METRICS
    # ==================================================================
    def _compute_quality_metrics(
        self,
        all_frames: List[Dict],
        task_map: Dict,
        analyzed_frames: Optional[int] = None,
        source_frames_seen: Optional[int] = None,
    ) -> Dict:

        total_analyzed = int(analyzed_frames if analyzed_frames is not None else len(all_frames))
        if total_analyzed <= 0:
            return {}

        face_count = sum(1 for f in all_frames if f.get("face_detected"))
        mesh_count = sum(1 for f in all_frames if f.get("mesh_detected"))

        if source_frames_seen is None:
            source_frames_seen = total_analyzed * max(self.frame_stride, 1)
        expected_frames = int(self.total_frames or source_frames_seen or total_analyzed)
        if expected_frames > 0:
            frame_rate_stable = bool(
                abs(int(source_frames_seen) - expected_frames) <= max(1, expected_frames * 0.10)
            )
        else:
            frame_rate_stable = True

        if self.total_frames and self.fps:
            video_duration = self.total_frames / self.fps
        elif all_frames and self.fps:
            first_idx = all_frames[0].get("frame_number", 0)
            last_idx = all_frames[-1].get("frame_number", first_idx)
            video_duration = max(0.0, (last_idx - first_idx + 1) / self.fps)
        else:
            video_duration = 0.0

        return {
            "face_visible_pct":    round(face_count / total_analyzed, 4),
            "mesh_detected_pct":   round(mesh_count / total_analyzed, 4),
            "total_frames":        int(total_analyzed),
            "analyzed_frames":     int(total_analyzed),
            "source_frames_seen":  int(source_frames_seen),
            "frame_stride":        int(max(self.frame_stride, 1)),
            "analysis_fps":        round(self.analysis_fps, 2),
            "video_duration_seconds": round(video_duration, 2),
            "frame_rate_stable":   frame_rate_stable,
            "fps":                 round(self.fps, 2),
        }


# ============================================================================
# Helper: build task map from task executions
# ============================================================================
def _build_task_map(task_executions: List[Dict]) -> Dict[str, Dict]:
    """Index tasks by name for quick lookup."""
    task_map = {}
    for t in task_executions:
        # Use the highest attempt number (final attempt)
        name = t.get("task_name")
        existing = task_map.get(name)
        if existing is None or t.get("attempt_number", 1) > existing.get("attempt_number", 1):
            task_map[name] = t
    return task_map


# ============================================================================
# Helper: frame windowing
# ============================================================================
def _frames_in_window(
    all_frames: List[Dict],
    start_time: float,
    end_time: float,
    fps: float,
) -> List[Dict]:
    """Return frames whose timestamp falls within [start_time, end_time]."""
    start_f = int(start_time * fps)
    end_f   = int(end_time   * fps)
    return [f for f in all_frames if start_f <= f["frame_number"] <= end_f]


def _hand_frames_in_window(
    hand_frames: List[Dict],
    start_time: float,
    end_time: float,
    fps: float,
) -> List[Dict]:
    """Return hand frames within task window (hand_frame includes 'time' key)."""
    return [h for h in hand_frames if start_time <= h["time"] <= end_time]


def _compute_frame_stride(source_fps: float, target_fps: float) -> int:
    """Map source FPS to a stride that keeps analysis near target_fps."""
    if source_fps <= 0 or target_fps <= 0:
        return 1
    return max(1, int(round(source_fps / target_fps)))


def _resize_for_analysis(frame: np.ndarray, max_width: int) -> np.ndarray:
    """Resize large frames for faster MediaPipe/flow inference."""
    if max_width <= 0:
        return frame
    height, width = frame.shape[:2]
    if width <= max_width:
        return frame

    scale = max_width / float(width)
    resized_w = max(1, int(round(width * scale)))
    resized_h = max(1, int(round(height * scale)))
    return cv2.resize(frame, (resized_w, resized_h), interpolation=cv2.INTER_AREA)


# ============================================================================
# Helper: extract hand data per frame
# ============================================================================
def _extract_hand_frame(hand_result, frame_shape: Tuple) -> Dict:
    """
    Extract full 21-keypoint hand landmarks for up to 2 hands.
    Normalised to frame dimensions.
    """
    h, w = frame_shape[:2]
    data = {
        "left":  None,   # list of (x,y,z) Ã— 21 or None
        "right": None,
        "time":  0.0,    # filled later if needed; here indexed by position
    }

    if not hand_result.multi_hand_landmarks:
        return data

    handedness = hand_result.multi_handedness or []

    for idx, landmarks in enumerate(hand_result.multi_hand_landmarks):
        if idx >= 2:
            break
        # Determine which hand
        label = "Unknown"
        if idx < len(handedness):
            label = handedness[idx].classification[0].label  # "Left" / "Right"

        kps = [
            (lm.x, lm.y, lm.z)
            for lm in landmarks.landmark
        ]

        if label == "Left":
            data["left"] = kps
        else:
            data["right"] = kps

    return data


def _inject_time_into_hand_frames(hand_frames: List[Dict], fps: float):
    """Assign timestamps to hand frames after collection."""
    for i, h in enumerate(hand_frames):
        h["time"] = i / fps


# ============================================================================
# Helper: head pose calculations
# ============================================================================
def _compute_baseline_yaw(task_frames: List[Dict]) -> float:
    """Compute baseline yaw from first 20% of task frames."""
    mesh = [f for f in task_frames if f.get("mesh_detected")]
    baseline = mesh[:max(1, len(mesh) // 5)]
    if not baseline:
        return 0.0
    return float(np.mean([f["yaw_angle"] for f in baseline]))


def _compute_head_turn_response(
    response_frames: List[Dict],
    baseline_yaw: float,
    fps: float,
    prompt_time: float,
) -> Tuple[Optional[float], float, bool]:
    """
    Check if head turned â‰¥ HEAD_TURN_SUCCESS_DEG within HEAD_TURN_WINDOW_S.

    Returns:
        (latency_seconds or None, max_turn_degrees, success_bool)
    """
    if not response_frames:
        return None, 0.0, False

    max_turn = 0.0
    latency  = None

    for f in response_frames:
        if not f.get("mesh_detected"):
            continue
        turn = abs(f["yaw_angle"] - baseline_yaw)
        if turn > max_turn:
            max_turn = turn
        if latency is None and turn >= HEAD_TURN_SUCCESS_DEG:
            frame_time = f["frame_number"] / fps
            latency    = round(frame_time - prompt_time, 3)

    success = max_turn >= HEAD_TURN_SUCCESS_DEG
    return latency, round(max_turn, 2), success


# ============================================================================
# Helper: gaze calculations
# ============================================================================
def _gaze_direction_label(gaze_h: float, gaze_v: float) -> str:
    """Convert iris ratio to coarse direction label."""
    if gaze_h < 0.5 - GAZE_CENTER_TOLERANCE:
        return "left"
    if gaze_h > 0.5 + GAZE_CENTER_TOLERANCE:
        return "right"
    if gaze_v < 0.5 - GAZE_CENTER_TOLERANCE:
        return "up"
    if gaze_v > 0.5 + GAZE_CENTER_TOLERANCE:
        return "down"
    return "center"


def _gaze_direction_distribution(frames: List[Dict]) -> Dict[str, float]:
    """Proportion of frames in each gaze direction."""
    counts: Dict[str, int] = {"left": 0, "center": 0, "right": 0, "up": 0, "down": 0}
    total = 0
    for f in frames:
        label = _gaze_direction_label(
            f.get("gaze_horizontal", 0.5),
            f.get("gaze_vertical", 0.5),
        )
        counts[label] = counts.get(label, 0) + 1
        total += 1

    if total == 0:
        return {k: 0.0 for k in counts}
    return {k: round(v / total, 4) for k, v in counts.items()}


def _gaze_stability_score(frames: List[Dict]) -> float:
    """1 - normalised mean gaze deviation from centre."""
    devs = []
    for f in frames:
        dh = abs(f.get("gaze_horizontal", 0.5) - 0.5)
        dv = abs(f.get("gaze_vertical",   0.5) - 0.5)
        devs.append(np.sqrt(dh**2 + dv**2))
    if not devs:
        return 0.5
    return float(np.clip(1.0 - np.mean(devs) * 2.0, 0.0, 1.0))


def _compute_gaze_follow(
    response_frames: List[Dict],
    expected_direction: str,
    fps: float,
    prompt_time: float,
) -> Tuple[bool, Optional[float], str]:
    """
    Determine if gaze shifted toward expected_direction after pointing cue.

    Returns: (followed, latency_seconds, observed_direction)
    """
    if not response_frames:
        return False, None, "none"

    for f in response_frames:
        gh = f.get("gaze_horizontal", 0.5)
        gv = f.get("gaze_vertical",   0.5)
        label = _gaze_direction_label(gh, gv)

        if label == expected_direction:
            frame_time = f["frame_number"] / fps
            latency = round(frame_time - prompt_time, 3)
            return True, latency, label

    # Not followed â€” report majority direction
    if response_frames:
        dist = _gaze_direction_distribution(response_frames)
        observed = max(dist, key=lambda k: dist[k])
    else:
        observed = "none"

    return False, None, observed


# ============================================================================
# Helper: gesture detectors
# ============================================================================
def _wrist_positions(hand_frame: Dict) -> Optional[Tuple[Tuple, Tuple]]:
    """Return (left_wrist_xy, right_wrist_xy) from hand frame or None."""
    WRIST_IDX = 0
    lw = rw = None
    if hand_frame.get("left"):
        lw = hand_frame["left"][WRIST_IDX][:2]
    if hand_frame.get("right"):
        rw = hand_frame["right"][WRIST_IDX][:2]
    return (lw, rw)


def _detect_clap(
    trial_hand: List[Dict], fps: float, prompt_time: float
) -> Tuple[bool, Optional[float], float]:
    """
    Detect clap: both hands present and wrist distance < CLAP_DIST_THRESHOLD.
    """
    for h in trial_hand:
        lw, rw = _wrist_positions(h) if _wrist_positions(h) else (None, None)
        if lw and rw:
            dist = np.sqrt((lw[0]-rw[0])**2 + (lw[1]-rw[1])**2)
            if dist < CLAP_DIST_THRESHOLD:
                latency = round(h["time"] - prompt_time, 3)
                # Quality: smaller distance = better clap
                quality = float(np.clip(1.0 - dist / CLAP_DIST_THRESHOLD, 0.0, 1.0))
                return True, latency, quality
    return False, None, 0.0


def _detect_wave(
    trial_hand: List[Dict], fps: float, prompt_time: float
) -> Tuple[bool, Optional[float], float]:
    """
    Detect wave: one hand moving laterally with â‰¥ WAVE_MIN_REVERSALS direction changes.
    """
    # Collect lateral wrist positions over time for either hand
    for hand_key in ("left", "right"):
        positions = []
        times     = []
        for h in trial_hand:
            kps = h.get(hand_key)
            if kps:
                wx = kps[0][0]  # wrist x
                positions.append(wx)
                times.append(h["time"])

        if len(positions) < 4:
            continue

        deltas = np.diff(positions)
        # Count direction reversals
        signs = np.sign(deltas[np.abs(deltas) > WAVE_LATERAL_THRESHOLD])
        if len(signs) < 2:
            continue

        reversals = int(np.sum(np.diff(signs) != 0))
        if reversals >= WAVE_MIN_REVERSALS:
            latency = round(times[0] - prompt_time, 3)
            quality = float(np.clip(reversals / 6.0, 0.0, 1.0))
            return True, latency, quality

    return False, None, 0.0


def _detect_tap(
    trial_hand: List[Dict], fps: float, prompt_time: float
) -> Tuple[bool, Optional[float], float]:
    """
    Detect tap: repeated vertical hand movement â‰¥ TAP_MIN_REPS times.
    """
    for hand_key in ("left", "right"):
        positions = []
        times     = []
        for h in trial_hand:
            kps = h.get(hand_key)
            if kps:
                wy = kps[0][1]   # wrist y
                positions.append(wy)
                times.append(h["time"])

        if len(positions) < 4:
            continue

        deltas = np.diff(positions)
        signs  = np.sign(deltas[np.abs(deltas) > TAP_VERTICAL_THRESHOLD])
        if len(signs) < 2:
            continue

        reversals = int(np.sum(np.diff(signs) != 0))
        taps = reversals // 2  # each tap = 1 down + 1 up

        if taps >= TAP_MIN_REPS:
            latency = round(times[0] - prompt_time, 3)
            quality = float(np.clip(taps / 6.0, 0.0, 1.0))
            return True, latency, quality

    return False, None, 0.0


# ============================================================================
# Helper: repetitive motion
# ============================================================================
def _classify_motion_type(hand_window: List[Dict], flow_seg: np.ndarray) -> str:
    """
    Classify a repetitive motion segment as hand_flapping, rocking, or other
    based on whether hands are moving vs whole-body motion.
    """
    hands_present = sum(
        1 for h in hand_window
        if h.get("left") is not None or h.get("right") is not None
    )
    hand_ratio = hands_present / max(len(hand_window), 1)

    if hand_ratio > 0.6:
        return "hand_flapping"
    elif float(np.std(flow_seg)) < 1.0:
        return "rocking"  # smooth rhythmic whole-body
    else:
        return "other_repetitive"


def _detect_head_oscillation(yaw_angles: List[float], fps: float) -> float:
    """
    Detect rhythmic head rotation (side-to-side oscillation) as an RRB signal.

    Different from distracted head movement:
    - Distracted: random direction changes, irregular timing
    - RRB oscillation: periodic reversals, consistent amplitude, sustained

    Returns 0.0 (no oscillation) to 1.0 (continuous rhythmic rotation).
    This feeds into RRB domain scoring, NOT social communication.
    """
    if len(yaw_angles) < int(fps * 2):  # need at least 2 seconds
        return 0.0

    yaw_arr = np.array(yaw_angles, dtype=np.float32)
    deltas  = np.diff(yaw_arr)

    # Count meaningful direction reversals (ignore tiny noise movements)
    significant = np.abs(deltas) > HEAD_OSC_YAW_THRESHOLD_DEG
    signs = np.sign(deltas[significant])

    if len(signs) < HEAD_OSC_MIN_REVERSALS:
        return 0.0

    reversals = int(np.sum(np.diff(signs) != 0))
    if reversals < HEAD_OSC_MIN_REVERSALS:
        return 0.0

    # Check if the oscillation is periodic using FFT on yaw signal
    spectrum = np.abs(np.fft.rfft(yaw_arr - yaw_arr.mean()))
    freqs    = np.fft.rfftfreq(len(yaw_arr), d=1.0 / fps)

    # Human head rocking: 0.3 Hz to 3 Hz
    mask = (freqs >= 0.3) & (freqs <= 3.0)
    if not np.any(mask):
        return 0.0

    peak_power  = float(np.max(spectrum[mask]))
    total_power = float(np.sum(spectrum)) + 1e-6
    periodicity = peak_power / total_power

    if periodicity < 0.25:
        return 0.0

    # Score = how periodic × how frequent the reversals are
    reversal_rate = min(reversals / (len(yaw_angles) / fps), 1.0)
    score = float(np.clip(periodicity * reversal_rate * 3.0, 0.0, 1.0))
    return round(score, 4)


def _check_periodicity(seg_flow: np.ndarray, fps: float) -> bool:
    """
    Return True if the flow segment has a dominant periodic frequency
    (indicating repetitive stereotyped motion, not random movement).
    """
    if len(seg_flow) < int(fps):  # need at least 1 second
        return False

    # FFT
    spectrum = np.abs(np.fft.rfft(seg_flow - seg_flow.mean()))
    freqs    = np.fft.rfftfreq(len(seg_flow), d=1.0 / fps)

    # Look for dominant frequency between 0.5 Hz and 8 Hz (human motion range)
    mask = (freqs >= 0.5) & (freqs <= 8.0)
    if not np.any(mask):
        return False

    masked_spectrum = spectrum[mask]
    peak_power      = float(np.max(masked_spectrum))
    total_power     = float(np.sum(spectrum)) + 1e-6

    # Periodic if dominant peak has > 30% of total power
    return (peak_power / total_power) > 0.30


# ============================================================================
# Helper: emotion / distress
# ============================================================================
def _detect_distress_events(
    face_frames: List[Dict], task_name: str, fps: float
) -> List[Dict]:
    """
    Find sustained fear/sadness spikes (â‰¥ 1 second above threshold).
    """
    events = []
    min_frames = max(1, int(fps))  # 1 second
    in_event   = False
    event_start= 0

    for i, f in enumerate(face_frames):
        distress_level = max(
            f.get("fear_score", 0.0),
            f.get("sadness_score", 0.0)
        )
        if distress_level >= DISTRESS_FEAR_THRESH:
            if not in_event:
                in_event    = True
                event_start = i
        else:
            if in_event:
                duration_frames = i - event_start
                if duration_frames >= min_frames:
                    start_t = face_frames[event_start]["frame_number"] / fps
                    end_t   = face_frames[i - 1]["frame_number"] / fps
                    severity = float(np.mean([
                        max(f2.get("fear_score", 0.0), f2.get("sadness_score", 0.0))
                        for f2 in face_frames[event_start:i]
                    ]))
                    events.append({
                        "task":     task_name,
                        "start_seconds": round(start_t, 2),
                        "end_seconds":   round(end_t, 2),
                        "duration_seconds": round(end_t - start_t, 2),
                        "severity": round(severity, 4),
                    })
                in_event = False

    return events


# ============================================================================
# Helper: empty feature skeleton
# ============================================================================
def _empty_features() -> Dict:
    return {
        "head_pose_metrics":          {"tasks": {}, "overall": {}},
        "gaze_attention_metrics":     {"tasks": {}, "overall": {}},
        "gesture_imitation_metrics":  {"tasks": {}},
        "repetitive_motion_metrics":  {"segments": [], "total_duration_seconds": 0.0, "rrb_score": 0.0},
        "emotion_regulation_metrics": {"tasks": {}, "distress_events": [], "overall": {}},
        "quality_metrics":            {},
    }


# ============================================================================
# Public entry point
# ============================================================================
def analyze_autism_video(video_path: str, task_executions: List[Dict], hint_metadata: dict = None) -> Dict:
    """
    Main entry point for autism video analysis.

    Args:
        video_path:      Path to the screening video
        task_executions: List of dicts from autism_task_executions table
        hint_metadata:   Pre-computed metadata dict (fps, frame_count, duration, width, height)
                         from ffprobe — avoids OpenCV misreading Chrome WebM files
    """
    analyzer = AutismVideoAnalyzer(video_path)
    result = analyzer.analyze(task_executions, hint_metadata=hint_metadata)
    return result
