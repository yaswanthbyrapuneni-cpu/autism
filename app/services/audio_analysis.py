"""
autism_audio_analysis.py
========================
Autism-specific audio feature extraction for all 7 protocol tasks.

Reuses AudioAnalyzer from audio_analysis.py for low-level features
and adds per-task VAD, response timing, turn-taking, and prosody.

Features extracted:
  1. vad_timing_metrics     - VAD per task, response latency per trial
  2. turn_taking_metrics    - Exchanges, response time, overlap
  3. prosody_metrics        - F0 contour, intonation variance, monotone score
  4. mfcc_features          - Per-task MFCC statistics
"""

import numpy as np
import librosa
from typing import Dict, List, Optional, Tuple
from loguru import logger

from config import Config


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
HOP_LENGTH       = 512          # librosa default hop length
RESPONSE_WINDOW_S= 60.0         # seconds to look for response after prompt
                                 # Autistic children can have extended processing time
                                 # A response at 45s is still a response — not a failure
MIN_SPEECH_DUR_S = 0.25         # min speech segment duration to count as response
TURN_GAP_S       = 1.5          # silence gap between turns
MONOTONE_STD_HZ  = 20.0         # pitch std below = monotone speech
NORMAL_PITCH_STD = 60.0         # expected pitch std for expressive speech


class AudioAnalyzer:
    """
    Lightweight in-module audio analyzer used by AutismAudioAnalyzer and
    MediaProcessingService. This replaces the missing legacy `audio_analysis.AudioAnalyzer`.
    """

    def __init__(self, audio_path: str):
        self.audio_path = audio_path
        self.y: Optional[np.ndarray] = None
        self.sr: int = Config.AUDIO_SAMPLE_RATE

    def load_audio(self) -> bool:
        try:
            y, sr = librosa.load(self.audio_path, sr=Config.AUDIO_SAMPLE_RATE)
            if y is None or len(y) == 0:
                self.y = None
                return False
            self.y = y
            self.sr = int(sr)
            return True
        except Exception as e:
            logger.error(f"Audio load failed: {e}")
            self.y = None
            return False

    def extract_rms_energy(self) -> Tuple[np.ndarray, np.ndarray]:
        if self.y is None and not self.load_audio():
            return np.array([], dtype=np.float32), np.array([], dtype=np.float32)
        rms = librosa.feature.rms(y=self.y, hop_length=HOP_LENGTH)[0]
        times = librosa.frames_to_time(np.arange(len(rms)), sr=self.sr, hop_length=HOP_LENGTH)
        return rms.astype(np.float32), times.astype(np.float32)

    def detect_speech_segments(self, rms: np.ndarray) -> List[Tuple[int, int]]:
        if rms is None or len(rms) == 0:
            return []

        # Use a permissive threshold suitable for classroom/school recordings:
        # - mean * 0.3 catches speech even when silence dominates the recording
        # - percentile(25) * 1.2 anchors to the lower end of the distribution
        # - The old mean*0.9 was too aggressive and caused 0 detections in real sessions
        thr = max(
            float(np.mean(rms) * 0.3),
            float(np.percentile(rms, 25) * 1.2),
            1e-6,
        )
        active = rms >= thr
        min_frames = max(1, int(np.ceil(MIN_SPEECH_DUR_S * self.sr / HOP_LENGTH)))

        segments: List[Tuple[int, int]] = []
        start = None
        for idx, flag in enumerate(active):
            if flag and start is None:
                start = idx
            elif not flag and start is not None:
                end = idx - 1
                if end - start + 1 >= min_frames:
                    segments.append((start, end))
                start = None
        if start is not None:
            end = len(active) - 1
            if end - start + 1 >= min_frames:
                segments.append((start, end))

        return segments

    def analyze(self) -> Dict:
        if not self.load_audio():
            return {
                "speech_score": 0.0,
                "features": {
                    "speech_ratio": 0.0,
                    "total_speech_seconds": 0.0,
                    "speech_segment_count": 0,
                },
            }

        rms, _ = self.extract_rms_energy()
        segs = self.detect_speech_segments(rms)

        total_s = max(len(self.y) / max(self.sr, 1), 1e-6)
        speech_s = float(sum(((e - s + 1) * HOP_LENGTH / self.sr) for s, e in segs))
        speech_ratio = float(np.clip(speech_s / total_s, 0.0, 1.0))
        speech_score = float(np.clip(speech_ratio / 0.60, 0.0, 1.0))

        return {
            "speech_score": round(speech_score, 4),
            "features": {
                "speech_ratio": round(speech_ratio, 4),
                "total_speech_seconds": round(speech_s, 2),
                "speech_segment_count": len(segs),
            },
        }


class AutismAudioAnalyzer:
    """
    Extracts all autism-relevant audio features from a 12-minute recording.
    Call analyze() once and receive all 4 feature groups.
    """

    def __init__(self, audio_path: str):
        self.audio_path = audio_path
        self._base = AudioAnalyzer(audio_path)

        # Populated after load()
        self.y:  Optional[np.ndarray] = None
        self.sr: int = Config.AUDIO_SAMPLE_RATE

        # Cached RMS (computed once, reused across methods)
        self._rms:      Optional[np.ndarray] = None
        self._segments: Optional[List[Tuple[int, int]]] = None  # speech segments (frame indices)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def _load(self) -> bool:
        ok = self._base.load_audio()
        if ok:
            self.y  = self._base.y
            self.sr = self._base.sr
            # Pre-compute RMS and speech segments once
            self._rms, _       = self._base.extract_rms_energy()
            self._segments     = self._base.detect_speech_segments(self._rms)
            logger.info(
                f"Audio loaded: {len(self.y)/self.sr:.1f}s, "
                f"{len(self._segments)} speech segments detected"
            )
        return ok

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------
    def analyze(self, task_executions: List[Dict]) -> Dict:
        """
        Full autism audio feature extraction for a session.

        Args:
            task_executions: list of task dicts from autism_task_executions,
                each has: task_name, start_time, end_time, trial_data

        Returns:
            Dict matching autism_features_metrics audio columns:
            {
              vad_timing_metrics, prosody_metrics, mfcc_features
            }
        """
        if not self._load():
            return _empty_audio_features()

        try:
            task_map = _build_task_map(task_executions)

            vad_timing  = self._extract_vad_timing_metrics(task_map)
            prosody     = self._extract_prosody_metrics(task_map)
            mfcc        = self._extract_mfcc_features(task_map)

            return {
                "vad_timing_metrics": vad_timing,
                "prosody_metrics":    prosody,
                "mfcc_features":      mfcc,
            }

        except Exception as e:
            logger.error(f"Autism audio analysis failed: {e}")
            return _empty_audio_features()

    # ==================================================================
    # 1. VAD & TIMING METRICS
    #    - Per-task speech segments, response rate, total speech duration
    #    - Per-trial response latency for speech_prompts and turn_taking
    #    - Turn-taking: exchanges, avg response time, overlap count
    # ==================================================================
    def _extract_vad_timing_metrics(self, task_map: Dict) -> Dict:
        result: Dict = {"tasks": {}, "overall": {}}

        for task_name, task_info in task_map.items():
            t_start = task_info["start_time"]
            t_end   = task_info["end_time"]

            # Speech segments within this task window
            task_segs = _segments_in_window(
                self._segments, t_start, t_end, self.sr, HOP_LENGTH
            )

            total_speech_s = _segments_total_duration(task_segs, self.sr, HOP_LENGTH)
            task_duration  = max(t_end - t_start, 1.0)
            speech_ratio   = float(np.clip(total_speech_s / task_duration, 0.0, 1.0))

            task_result: Dict = {
                "speech_segment_count":   len(task_segs),
                "total_speech_seconds":   round(total_speech_s, 2),
                "speech_ratio":           round(speech_ratio, 4),
            }

            # ---- response latency for prompted tasks ----
            trial_data = (task_info.get("trial_data") or {}).get("trials", [])

            if task_name == "speech_prompts" and trial_data:
                response_latencies = []
                for trial in trial_data:
                    prompt_t = float(trial.get("prompt_time", 0.0))
                    latency  = _find_response_latency(
                        self._segments, prompt_t,
                        prompt_t + RESPONSE_WINDOW_S,
                        self.sr, HOP_LENGTH, MIN_SPEECH_DUR_S
                    )
                    response_latencies.append(latency)

                responded = [l for l in response_latencies if l is not None]
                task_result["response_latencies_seconds"]= [
                    round(l, 3) if l is not None else None
                    for l in response_latencies
                ]
                task_result["response_rate"]   = round(len(responded) / max(len(response_latencies), 1), 4)
                task_result["avg_latency_seconds"] = round(float(np.mean(responded)), 3) if responded else None

            # ---- turn-taking metrics ----
            if task_name == "turn_taking":
                tt = _compute_turn_taking_metrics(
                    task_segs, t_start, t_end, self.sr, HOP_LENGTH
                )
                task_result.update(tt)

            result["tasks"][task_name] = task_result

        # ---- overall ----
        total_duration = self.y.shape[0] / self.sr if self.y is not None else 1.0
        all_speech_s   = _segments_total_duration(self._segments, self.sr, HOP_LENGTH)

        result["overall"] = {
            "total_speech_seconds":  round(all_speech_s, 2),
            "total_silence_seconds": round(total_duration - all_speech_s, 2),
            "speech_ratio":          round(float(np.clip(all_speech_s / total_duration, 0, 1)), 4),
            "total_speech_segments": len(self._segments),
        }

        return result

    # ==================================================================
    # 2. PROSODY METRICS
    #    - Pitch mean, std, range per task
    #    - Intonation variance (F0 contour shape)
    #    - Monotone score
    #    - Overall prosody abnormality score
    # ==================================================================
    def _extract_prosody_metrics(self, task_map: Dict) -> Dict:
        result: Dict = {"tasks": {}, "overall": {}}

        # Compute full-signal pitch once
        pitches_all, times_all = _extract_pitch_track(self.y, self.sr)

        for task_name, task_info in task_map.items():
            t_start = task_info["start_time"]
            t_end   = task_info["end_time"]

            # Pitch values within this task window
            task_pitches = [
                p for p, t in zip(pitches_all, times_all)
                if t_start <= t <= t_end and p > 0
            ]

            if not task_pitches:
                result["tasks"][task_name] = _empty_prosody()
                continue

            pitch_arr = np.array(task_pitches)
            pitch_mean  = float(np.mean(pitch_arr))
            pitch_std   = float(np.std(pitch_arr))
            pitch_range = float(np.max(pitch_arr) - np.min(pitch_arr))

            # Intonation variance: std of pitch changes (contour shape)
            pitch_deltas     = np.diff(pitch_arr)
            intonation_var   = float(np.std(pitch_deltas)) if len(pitch_deltas) > 0 else 0.0

            # Monotone score: 0 = very expressive, 1 = fully monotone
            monotone_score   = float(np.clip(1.0 - (pitch_std / NORMAL_PITCH_STD), 0.0, 1.0))

            # Prosody abnormality: combined indicator
            prosody_abnormal = float(np.clip(
                0.6 * monotone_score +
                0.4 * (1.0 - np.clip(intonation_var / 30.0, 0.0, 1.0)),
                0.0, 1.0
            ))

            result["tasks"][task_name] = {
                "pitch_mean_hz":         round(pitch_mean, 2),
                "pitch_std_hz":          round(pitch_std, 2),
                "pitch_range_hz":        round(pitch_range, 2),
                "intonation_variance":   round(intonation_var, 4),
                "monotone_score":        round(monotone_score, 4),
                "prosody_abnormality":   round(prosody_abnormal, 4),
            }

        # ---- overall prosody ----
        voiced = [p for p in pitches_all if p > 0]
        if voiced:
            pitch_arr   = np.array(voiced)
            pitch_std   = float(np.std(pitch_arr))
            pitch_range = float(np.max(pitch_arr) - np.min(pitch_arr))
            pitch_deltas = np.diff(pitch_arr)
            intonation_var = float(np.std(pitch_deltas)) if len(pitch_deltas) > 0 else 0.0
            monotone_score = float(np.clip(1.0 - (pitch_std / NORMAL_PITCH_STD), 0.0, 1.0))

            result["overall"] = {
                "pitch_mean_hz":       round(float(np.mean(pitch_arr)), 2),
                "pitch_std_hz":        round(pitch_std, 2),
                "pitch_range_hz":      round(pitch_range, 2),
                "intonation_variance": round(intonation_var, 4),
                "monotone_score":      round(monotone_score, 4),
            }
        else:
            result["overall"] = _empty_prosody()

        return result

    # ==================================================================
    # 3. MFCC FEATURES
    #    - Per-task MFCC mean + std (13 coefficients)
    #    - Overall MFCC for full session
    # ==================================================================
    def _extract_mfcc_features(self, task_map: Dict) -> Dict:
        result: Dict = {"tasks": {}, "overall": {}}

        for task_name, task_info in task_map.items():
            t_start = task_info["start_time"]
            t_end   = task_info["end_time"]

            task_audio = _slice_audio(self.y, self.sr, t_start, t_end)
            if task_audio is None or len(task_audio) < self.sr * 0.5:
                continue

            mfcc_stats = _compute_mfcc_stats(task_audio, self.sr)
            result["tasks"][task_name] = {
                "mfcc_mean": _round_float_list(mfcc_stats.get("mfcc_mean")),
                "mfcc_std":  _round_float_list(mfcc_stats.get("mfcc_std")),
                "delta_mean": _round_float_list(mfcc_stats.get("delta_mean")),
                "delta_std": _round_float_list(mfcc_stats.get("delta_std")),
                "delta2_mean": _round_float_list(mfcc_stats.get("delta2_mean")),
                "delta2_std": _round_float_list(mfcc_stats.get("delta2_std")),
                "temporal_expressiveness": round(
                    float(mfcc_stats.get("temporal_expressiveness", 0.0)), 4
                ),
            }

        # ---- overall MFCC ----
        if self.y is not None:
            mfcc_stats = _compute_mfcc_stats(self.y, self.sr)
            result["overall"] = {
                "mfcc_mean": _round_float_list(mfcc_stats.get("mfcc_mean")),
                "mfcc_std":  _round_float_list(mfcc_stats.get("mfcc_std")),
                "delta_mean": _round_float_list(mfcc_stats.get("delta_mean")),
                "delta_std": _round_float_list(mfcc_stats.get("delta_std")),
                "delta2_mean": _round_float_list(mfcc_stats.get("delta2_mean")),
                "delta2_std": _round_float_list(mfcc_stats.get("delta2_std")),
                "temporal_expressiveness": round(
                    float(mfcc_stats.get("temporal_expressiveness", 0.0)), 4
                ),
            }

        return result


# ============================================================================
# Helpers: task map
# ============================================================================
def _build_task_map(task_executions: List[Dict]) -> Dict[str, Dict]:
    task_map = {}
    for t in task_executions:
        name = t.get("task_name")
        existing = task_map.get(name)
        if existing is None or t.get("attempt_number", 1) > existing.get("attempt_number", 1):
            task_map[name] = t
    return task_map


# ============================================================================
# Helpers: audio windowing
# ============================================================================
def _slice_audio(
    y: np.ndarray, sr: int, t_start: float, t_end: float
) -> Optional[np.ndarray]:
    """Slice audio array between t_start and t_end seconds."""
    s = int(t_start * sr)
    e = int(t_end   * sr)
    e = min(e, len(y))
    if e <= s:
        return None
    return y[s:e]


def _frame_to_time(frame_idx: int, sr: int, hop: int) -> float:
    """Convert RMS frame index to time in seconds."""
    return (frame_idx * hop) / sr


def _time_to_frame(t: float, sr: int, hop: int) -> int:
    """Convert time in seconds to RMS frame index."""
    return int((t * sr) / hop)


def _segments_in_window(
    segments: List[Tuple[int, int]],
    t_start: float,
    t_end: float,
    sr: int,
    hop: int,
) -> List[Tuple[int, int]]:
    """Return speech segments (frame indices) that fall within a time window."""
    f_start = _time_to_frame(t_start, sr, hop)
    f_end   = _time_to_frame(t_end,   sr, hop)
    result  = []
    for s, e in segments:
        # Include segment if it overlaps with the window
        if e > f_start and s < f_end:
            # Clip to window bounds
            result.append((max(s, f_start), min(e, f_end)))
    return result


def _segments_total_duration(
    segments: List[Tuple[int, int]], sr: int, hop: int
) -> float:
    """Total speech duration in seconds from frame-indexed segments."""
    total_frames = sum(e - s for s, e in segments)
    return (total_frames * hop) / sr


# ============================================================================
# Helpers: response latency
# ============================================================================
def _find_response_latency(
    segments: List[Tuple[int, int]],
    prompt_t: float,
    window_end_t: float,
    sr: int,
    hop: int,
    min_dur_s: float,
) -> Optional[float]:
    """
    Find first speech segment that starts after prompt_t and
    lasts at least min_dur_s. Returns latency in seconds or None.
    """
    f_prompt = _time_to_frame(prompt_t,    sr, hop)
    f_end    = _time_to_frame(window_end_t, sr, hop)
    min_frames = max(1, int((min_dur_s * sr) / hop))

    for s, e in segments:
        if s >= f_prompt and s < f_end and (e - s) >= min_frames:
            seg_start_t = _frame_to_time(s, sr, hop)
            return round(seg_start_t - prompt_t, 3)
    return None


# ============================================================================
# Helpers: turn-taking
# ============================================================================
def _compute_turn_taking_metrics(
    task_segs: List[Tuple[int, int]],
    t_start: float,
    t_end: float,
    sr: int,
    hop: int,
) -> Dict:
    """
    Compute turn-taking metrics for the turn_taking task.

    Assumes caregiver and child alternate turns. We detect speech segments
    and measure gaps between them as turn boundaries.
    """
    if len(task_segs) < 2:
        return {
            "turn_exchanges": 0,
            "avg_response_time_seconds": None,
            "overlap_count": 0,
        }

    # Convert segments to time pairs
    seg_times = [
        (_frame_to_time(s, sr, hop), _frame_to_time(e, sr, hop))
        for s, e in task_segs
    ]

    # Count exchanges (gaps between segments â‰¤ TURN_GAP_S = likely turn exchange)
    exchanges = 0
    response_times = []
    overlaps = 0

    for i in range(1, len(seg_times)):
        gap = seg_times[i][0] - seg_times[i-1][1]

        if gap < 0:
            # Overlap
            overlaps += 1
        elif gap <= TURN_GAP_S:
            # Turn exchange
            exchanges += 1
            response_times.append(round(gap, 3))

    avg_response = round(float(np.mean(response_times)), 3) if response_times else None

    return {
        "turn_exchanges":            exchanges,
        "avg_response_time_seconds": avg_response,
        "overlap_count":             overlaps,
    }


# ============================================================================
# Helpers: pitch extraction
# ============================================================================
def _extract_pitch_track(
    y: np.ndarray, sr: int
) -> Tuple[List[float], List[float]]:
    """
    Extract per-frame voiced pitch values and their timestamps.
    Returns (pitch_values_hz, time_seconds) - only voiced frames.
    """
    try:
        pitches, magnitudes = librosa.piptrack(
            y=y, sr=sr,
            hop_length=HOP_LENGTH,
            fmin=50.0,    # children's pitch range
            fmax=500.0,
        )

        pitch_vals = []
        pitch_times = []

        for t_idx in range(pitches.shape[1]):
            idx   = magnitudes[:, t_idx].argmax()
            pitch = float(pitches[idx, t_idx])
            if pitch > 0:
                pitch_vals.append(pitch)
                pitch_times.append(float(t_idx * HOP_LENGTH / sr))

        return pitch_vals, pitch_times

    except Exception as e:
        logger.error(f"Pitch track extraction failed: {e}")
        return [], []


# ============================================================================
# Helpers: MFCC
# ============================================================================
def _compute_mfcc_stats(
    y: np.ndarray, sr: int, n_mfcc: int = 13
) -> Dict:
    """
    Compute MFCC statistics including delta and delta-delta coefficients.

    Why all 39 features matter for autism screening:
    - Base MFCCs (13): static spectral shape — what the vocal tract looks like
    - Delta (13):      rate of change — speech rhythm and temporal dynamics
    - Delta-delta (13): acceleration — onset/offset sharpness, prosodic transitions

    For autism, delta features are critical because stereotyped/echolalic speech
    and atypical prosody show up strongly in temporal dynamics, not just static shape.
    A flat delta profile = monotone, rhythm-less speech even if base MFCCs look normal.

    Returns dict with mean and std for all 39 features.
    """
    try:
        mfcc = librosa.feature.mfcc(
            y=y, sr=sr,
            n_mfcc=n_mfcc,
            n_fft=512,
            hop_length=HOP_LENGTH,
        )
        mfcc_delta  = librosa.feature.delta(mfcc)
        mfcc_delta2 = librosa.feature.delta(mfcc, order=2)

        return {
            # Base MFCCs — spectral shape
            "mfcc_mean":         np.mean(mfcc, axis=1).tolist(),
            "mfcc_std":          np.std(mfcc,  axis=1).tolist(),
            # Delta — speech temporal dynamics (rhythm, rate of change)
            "delta_mean":        np.mean(mfcc_delta,  axis=1).tolist(),
            "delta_std":         np.std(mfcc_delta,   axis=1).tolist(),
            # Delta-delta — speech acceleration (onset sharpness, prosodic transitions)
            "delta2_mean":       np.mean(mfcc_delta2, axis=1).tolist(),
            "delta2_std":        np.std(mfcc_delta2,  axis=1).tolist(),
            # Summary scalar: high delta_std = expressive, low = flat/stereotyped
            "temporal_expressiveness": round(
                float(np.mean(np.std(mfcc_delta, axis=1))), 4
            ),
        }

    except Exception as e:
        logger.error(f"MFCC extraction failed: {e}")
        empty = np.zeros(n_mfcc).tolist()
        return {
            "mfcc_mean": empty, "mfcc_std": empty,
            "delta_mean": empty, "delta_std": empty,
            "delta2_mean": empty, "delta2_std": empty,
            "temporal_expressiveness": 0.0,
        }


def _round_float_list(values: Optional[List[float]], digits: int = 4) -> List[float]:
    """Safely round a numeric list for JSON output."""
    return [round(float(v), digits) for v in (values or [])]


# ============================================================================
# Helpers: empty skeletons
# ============================================================================
def _empty_prosody() -> Dict:
    return {
        "pitch_mean_hz":       0.0,
        "pitch_std_hz":        0.0,
        "pitch_range_hz":      0.0,
        "intonation_variance": 0.0,
        "monotone_score":      0.0,
        "prosody_abnormality": 0.0,
    }


def _empty_audio_features() -> Dict:
    return {
        "vad_timing_metrics": {"tasks": {}, "overall": {}},
        "prosody_metrics":    {"tasks": {}, "overall": {}},
        "mfcc_features":      {"tasks": {}, "overall": {}},
    }


# ============================================================================
# Public entry point
# ============================================================================
def analyze_autism_audio(audio_path: str, task_executions: List[Dict]) -> Dict:
    """
    Main entry point for autism audio analysis.

    Args:
        audio_path:      Path to extracted audio file (.wav)
        task_executions: List of dicts from autism_task_executions table

    Returns:
        Dict with vad_timing_metrics, prosody_metrics, mfcc_features
    """
    analyzer = AutismAudioAnalyzer(audio_path)
    return analyzer.analyze(task_executions)