import cv2
import subprocess
import json
import shutil
from pathlib import Path
from typing import Dict, Optional, List
from loguru import logger

from config import Config


def _ffprobe_metadata(video_path: str) -> Dict:
    """Use ffprobe to get robust video metadata, including WebM edge cases."""

    def _parse_fraction(raw: str) -> float:
        if not raw or raw == "0/0":
            return 0.0
        try:
            num, den = raw.split("/")
            den_val = float(den)
            if den_val == 0:
                return 0.0
            return float(num) / den_val
        except Exception:
            return 0.0

    def _read_frame_count(path: str) -> int:
        count_cmd = [
            "ffprobe", "-v", "quiet", "-count_frames",
            "-select_streams", "v:0",
            "-show_entries", "stream=nb_read_frames",
            "-print_format", "csv=p=0", path
        ]
        cr = subprocess.run(count_cmd, capture_output=True, text=True, timeout=120)
        if cr.returncode != 0:
            return 0
        raw = (cr.stdout or "").strip()
        return int(raw) if raw.isdigit() else 0

    try:
        cmd = [
            "ffprobe", "-v", "quiet", "-print_format", "json",
            "-show_streams", "-show_format", video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            return {}

        data = json.loads(result.stdout)
        video_stream = next(
            (s for s in data.get("streams", []) if s.get("codec_type") == "video"),
            None
        )
        fmt = data.get("format", {}) or {}

        # Prefer sane stream fps values (ignore timebase-like 1000/1).
        stream_fps = 0.0
        if video_stream:
            for key in ("avg_frame_rate", "r_frame_rate"):
                candidate = _parse_fraction(str(video_stream.get(key, "")))
                if 1.0 <= candidate <= 120.0:
                    stream_fps = candidate
                    break

        # Duration: format, then stream.
        duration = 0.0
        for src in (fmt, video_stream or {}):
            raw = src.get("duration")
            if raw and raw != "N/A":
                try:
                    parsed = float(raw)
                    if parsed > 0:
                        duration = parsed
                        break
                except (ValueError, TypeError):
                    pass

        # Frame count from stream if available.
        nb_frames = 0
        if video_stream:
            raw_nb = str(video_stream.get("nb_frames", "")).strip()
            if raw_nb.isdigit():
                nb_frames = int(raw_nb)

        # If no duration, count frames and estimate with sane fps.
        if duration <= 0:
            logger.warning(f"ffprobe duration N/A for {video_path} - counting frames")
            if nb_frames <= 0:
                nb_frames = _read_frame_count(video_path)
            fps_calc = stream_fps if stream_fps > 0 else 25.0
            duration = (nb_frames / fps_calc) if nb_frames > 0 else 0.0
            if nb_frames > 0:
                logger.info(
                    f"Frame-counted duration: {nb_frames} frames @ {fps_calc:.1f} fps = {duration:.1f}s"
                )

        # If duration implies impossible fps, correct duration from frame_count and sane fps.
        if duration > 0 and nb_frames > 0:
            implied_fps = nb_frames / duration
            if implied_fps > 120.0 or implied_fps < 1.0:
                corrected_fps = stream_fps if stream_fps > 0 else 25.0
                corrected_duration = nb_frames / corrected_fps
                logger.warning(
                    f"Duration/FPS mismatch for {video_path}: implied_fps={implied_fps:.1f}. "
                    f"Using duration={corrected_duration:.1f}s from {nb_frames}/{corrected_fps:.1f}."
                )
                duration = corrected_duration

        fps = stream_fps
        if fps <= 0 and duration > 0 and nb_frames > 0:
            derived = nb_frames / duration
            if 1.0 <= derived <= 120.0:
                fps = derived
        if fps <= 0:
            fps = 25.0

        if nb_frames <= 0 and duration > 0:
            nb_frames = int(duration * fps)

        return {
            "width": int((video_stream or {}).get("width", 0)),
            "height": int((video_stream or {}).get("height", 0)),
            "fps": float(fps),
            "frame_count": int(nb_frames),
            "duration": float(duration),
        }
    except Exception as e:
        logger.error(f"ffprobe metadata failed: {e}")
        return {}

class MediaProcessingService:
    """
    Media processing service for video and audio extraction.
    Coordinates between video analysis and audio analysis.
    """

    @staticmethod
    def extract_audio_from_video(video_path: str) -> Optional[str]:
        """Extract audio using ffmpeg subprocess — handles Chrome WebM (Duration: N/A)."""
        try:
            video_path_obj = Path(video_path)
            if not video_path_obj.exists():
                logger.error(f"Video file not found: {video_path}")
                return None

            audio_path = str(video_path_obj.with_suffix('.wav'))
            logger.info(f"Extracting audio from: {video_path}")

            cmd = [
                "ffmpeg", "-y",
                "-i", video_path,
                "-vn",                          # no video
                "-acodec", "pcm_s16le",
                "-ar", str(Config.AUDIO_SAMPLE_RATE),
                "-ac", "1",                     # mono
                audio_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

            if result.returncode != 0:
                logger.error(f"ffmpeg audio extraction failed: {result.stderr[-500:]}")
                return None

            if not Path(audio_path).exists() or Path(audio_path).stat().st_size == 0:
                logger.error("Audio file not created or empty")
                return None

            logger.info(f"Audio extracted successfully: {audio_path}")
            return audio_path

        except Exception as e:
            logger.error(f"Audio extraction failed: {e}")
            return None

    @staticmethod
    def get_video_metadata(video_path: str) -> Dict:
        """Get video metadata via ffprobe (handles Chrome WebM with no duration header)."""
        meta = _ffprobe_metadata(video_path)
        if meta and meta.get("duration", 0) > 0:
            logger.debug(f"Video metadata: {meta}")
            return meta

        # Fallback: OpenCV (works for non-WebM files)
        try:
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                logger.error(f"Failed to open video: {video_path}")
                return meta or {}

            fps         = float(cap.get(cv2.CAP_PROP_FPS)) or 25.0
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            if frame_count <= 0:
                # Count frames manually
                frame_count = 0
                while cap.read()[0]:
                    frame_count += 1
            duration = frame_count / fps if fps > 0 else 0

            metadata = {
                "width":       int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                "height":      int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                "fps":         fps,
                "frame_count": frame_count,
                "duration":    duration,
            }
            cap.release()
            logger.debug(f"Video metadata (OpenCV fallback): {metadata}")
            return metadata

        except Exception as e:
            logger.error(f"Failed to get video metadata: {e}")
            return {}

    @staticmethod
    def sanitize_cues(cues: List[Dict], video_duration: float) -> List[Dict]:
        """
        Keep only cues that are valid for this specific video.
        Invalid cues are skipped instead of dropping the full cue set.
        """
        valid_cues: List[Dict] = []
        try:
            for cue in cues:
                t_start = cue.get("t_start", 0)
                t_end = cue.get("t_end", 0)
                side = cue.get("side")

                if side not in ("L", "R"):
                    logger.warning(f"Invalid cue side: {side!r}")
                    continue

                if t_start < 0 or t_end > video_duration:
                    logger.warning(f"Cue timestamp out of range: {t_start}-{t_end}s (duration: {video_duration}s)")
                    continue
                if t_start >= t_end:
                    logger.warning(f"Invalid cue: start >= end ({t_start} >= {t_end})")
                    continue

                valid_cues.append({"t_start": t_start, "t_end": t_end, "side": side})

        except Exception as e:
            logger.error(f"Cue sanitization failed: {e}")
            return []

        if len(valid_cues) != len(cues):
            logger.warning(f"Using {len(valid_cues)}/{len(cues)} valid cues after sanitization")
        return valid_cues

    @staticmethod
    def process_video_complete(
        video_path: str,
        cues: Optional[List[Dict]] = None
    ) -> Dict:
        """
        Complete video + audio processing pipeline.

        Coordinates:
            1. Video metadata extraction
            2. Audio extraction
            3. Video analysis  -> attention_score, hearing_score, expression_score
            4. Audio analysis  -> speech_language_score

        Returns all scores, all sub-metrics, emotion_profile, video metadata,
        AND file paths for ML model integration.
        """
        try:
            logger.info(f"Starting complete media processing: {video_path}")

            # ── metadata ──
            metadata = MediaProcessingService.get_video_metadata(video_path)
            if not metadata:
                return {"error": "Failed to read video metadata"}

            # ── cue validation ──
            if cues:
                cues = MediaProcessingService.sanitize_cues(cues, metadata["duration"])
                if not cues:
                    logger.warning("No valid cues for this video, proceeding without cues")
                    cues = None

            # ── audio extraction ──
            audio_path = MediaProcessingService.extract_audio_from_video(video_path)

            # ── imports ──
            from app.services.face_detection import analyze_autism_video
            from app.services.audio_analysis import AudioAnalyzer

            # ── video analysis (attention + hearing + expression) ──
            logger.info("Starting video analysis...")
            autism_task_stub = [{
                "task_name": "session_observation",
                "start_time": 0.0,
                "end_time": float(metadata.get("duration", 0.0) or 0.0),
                "trial_data": {},
            }]
            autism_video = analyze_autism_video(video_path, autism_task_stub)

            quality_metrics = autism_video.get("quality_metrics", {}) or {}
            head_pose = autism_video.get("head_pose_metrics", {}) or {}
            gaze_attention = autism_video.get("gaze_attention_metrics", {}) or {}
            emotion_regulation = autism_video.get("emotion_regulation_metrics", {}) or {}

            head_overall = head_pose.get("overall", {}) or {}
            gaze_overall = gaze_attention.get("overall", {}) or {}
            emotion_overall = emotion_regulation.get("overall", {}) or {}
            gaze_dist = gaze_overall.get("gaze_distribution", {}) or {}

            face_visible = float(quality_metrics.get("face_visible_pct", 0.0) or 0.0)
            gaze_center = float(gaze_dist.get("center", 0.0) or 0.0)
            rname_success = float(
                (head_pose.get("tasks", {}) or {}).get("response_to_name", {}).get("success_rate", 0.0) or 0.0
            )
            joint_success = float(
                (gaze_attention.get("tasks", {}) or {}).get("joint_attention", {}).get("follow_success_rate", 0.0) or 0.0
            )
            distress_events = float(emotion_overall.get("distress_event_count", 0.0) or 0.0)
            avg_smile = float(emotion_overall.get("avg_smile", 0.0) or 0.0)

            attention_score = max(0.0, min(1.0, 0.55 * gaze_center + 0.45 * face_visible))
            hearing_score = max(0.0, min(1.0, 0.60 * rname_success + 0.40 * joint_success))
            expression_score = max(0.0, min(1.0, 0.70 * avg_smile + 0.30 * max(0.0, 1.0 - distress_events / 4.0)))

            video_results = {
                "attention_score": attention_score,
                "hearing_score": hearing_score,
                "expression_score": expression_score,
                "attention_metrics": gaze_attention,
                "hearing_metrics": head_pose,
                "expression_metrics": emotion_regulation,
                "total_frames_processed": int(quality_metrics.get("total_frames", 0) or 0),
            }

            attention_score  = video_results.get("attention_score",  0.0)
            hearing_score    = video_results.get("hearing_score",    0.0)
            expression_score = video_results.get("expression_score", 0.0)

            # ── pull emotion profile out of expression_metrics ──
            expression_metrics = video_results.get("expression_metrics", {})
            emotion_profile    = expression_metrics.get("emotion_profile", {
                "avg_smile": 0.0, "avg_sadness": 0.0,
                "avg_fear": 0.0, "avg_nervousness": 0.0
            })

            # ── audio analysis (speech) ──
            speech_score   = 0.0
            audio_features = {}

            if audio_path and Path(audio_path).exists():
                logger.info("Starting audio analysis...")
                audio_analyzer = AudioAnalyzer(audio_path)
                audio_results  = audio_analyzer.analyze()
                speech_score   = audio_results.get("speech_score", 0.0)
                audio_features = audio_results.get("features", {})
            else:
                logger.warning("Audio analysis skipped – no audio extracted")

            # ── combine ──
            results = {
                # ═══ SCORES ═══
                "speech_language_score":       speech_score,
                "attention_engagement_score":  attention_score,
                "hearing_response_score":      hearing_score,
                "expression_engagement_score": expression_score,
                
                # ═══ EMOTION PROFILE ═══
                "emotion_profile":             emotion_profile,
                
                # ═══ FILE PATHS FOR ML MODEL ═══  ← ADDED
                "video_path":                  video_path,
                "audio_path":                  audio_path,
                
                # ═══ METRICS ═══
                "video_metadata":     metadata,
                "attention_metrics":  video_results.get("attention_metrics",  {}),
                "hearing_metrics":    video_results.get("hearing_metrics",    {}),
                "expression_metrics": expression_metrics,
                "audio_features":     audio_features,
                "frames_processed":   video_results.get("total_frames_processed", 0),
            }

            logger.info(
                f"Processing complete – Speech: {speech_score:.3f}, "
                f"Attention: {attention_score:.3f}, Hearing: {hearing_score:.3f}, "
                f"Expression: {expression_score:.3f}  |  "
                f"Emotions: smile={emotion_profile.get('avg_smile',0):.2f} "
                f"sad={emotion_profile.get('avg_sadness',0):.2f} "
                f"fear={emotion_profile.get('avg_fear',0):.2f} "
                f"nerv={emotion_profile.get('avg_nervousness',0):.2f}"
            )
            return results

        except Exception as e:
            logger.error(f"Media processing failed: {e}")
            return {
                "error":                       str(e),
                "speech_language_score":       0.0,
                "attention_engagement_score":  0.0,
                "hearing_response_score":      0.0,
                "expression_engagement_score": 0.0,
                "emotion_profile":             {
                    "avg_smile": 0.0, "avg_sadness": 0.0,
                    "avg_fear": 0.0, "avg_nervousness": 0.0
                },
                "video_path":                  video_path,    # ← ADDED
                "audio_path":                  None,           # ← ADDED
            }


# Legacy helper
def process_video_for_features(video_filename: str, cues: list) -> Dict[str, float]:
    from app.services.face_detection import process_face_detection
    attention_score = process_face_detection(video_filename, cues)
    return {"attention_score": attention_score}
