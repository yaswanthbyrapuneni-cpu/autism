import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
# Force .env values to override any stale OS/session env vars.
load_dotenv(override=True)

_PROJECT_ROOT = Path(__file__).resolve().parent


def _resolve_storage_dir(env_value: str, default_posix: str, default_windows_subdir: str) -> Path:
    """
    Resolve storage directory robustly across OSes.
    On Windows, remap /tmp-style paths to a writable project-local runtime folder.
    """
    raw = (env_value or "").strip()
    if not raw:
        if os.name == "nt":
            return (_PROJECT_ROOT / "runtime" / default_windows_subdir).resolve()
        return Path(default_posix)

    if os.name == "nt" and (raw.startswith("/tmp") or raw.startswith("\\tmp")):
        return (_PROJECT_ROOT / "runtime" / default_windows_subdir).resolve()

    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = (_PROJECT_ROOT / path).resolve()
    return path

class Config:
    """
    Configuration class to manage all environment variables.
    Provides type-safe access to configuration values with validation.
    """
    
    # Supabase Configuration
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_ANON_KEY: str = os.getenv("SUPABASE_ANON_KEY", "")
    SUPABASE_SERVICE_KEY: str = os.getenv("SUPABASE_SERVICE_KEY", "")
    
    # API Configuration
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "8000"))
    DEBUG_MODE: bool = os.getenv("DEBUG_MODE", "True").lower() == "true"
    
    # File Upload Configuration
    MAX_VIDEO_SIZE_MB: int = int(os.getenv("MAX_VIDEO_SIZE_MB", "100"))
    UPLOAD_DIR: Path = _resolve_storage_dir(
        os.getenv("UPLOAD_DIR", ""),
        default_posix="/tmp/uploads",
        default_windows_subdir="uploads",
    )
    TEMP_DIR: Path = _resolve_storage_dir(
        os.getenv("TEMP_DIR", ""),
        default_posix="/tmp/processing",
        default_windows_subdir="processing",
    )
    
    # Processing Configuration
    VIDEO_PROCESSING_TIMEOUT: int = int(os.getenv("VIDEO_PROCESSING_TIMEOUT", "120"))
    AUDIO_SAMPLE_RATE: int = int(os.getenv("AUDIO_SAMPLE_RATE", "16000"))
    AUTISM_ANALYSIS_TARGET_FPS: float = float(os.getenv("AUTISM_ANALYSIS_TARGET_FPS", "5.0"))
    AUTISM_ANALYSIS_MAX_WIDTH: int = int(os.getenv("AUTISM_ANALYSIS_MAX_WIDTH", "640"))
    AUTISM_ANALYSIS_PROGRESS_INTERVAL_S: int = int(
        os.getenv("AUTISM_ANALYSIS_PROGRESS_INTERVAL_S", "30")
    )
    
    # Model Configuration
    MEDIAPIPE_MIN_DETECTION_CONFIDENCE: float = float(os.getenv("MEDIAPIPE_MIN_DETECTION_CONFIDENCE", "0.2"))
    MEDIAPIPE_MIN_TRACKING_CONFIDENCE: float = float(os.getenv("MEDIAPIPE_MIN_TRACKING_CONFIDENCE", "0.2"))

    # Attention Scoring Configuration
    ATTENTION_YAW_THRESHOLD_DEG: float = float(os.getenv("ATTENTION_YAW_THRESHOLD_DEG", "10"))
    ATTENTION_FACE_PRESENCE_WEIGHT: float = float(os.getenv("ATTENTION_FACE_PRESENCE_WEIGHT", "0.2"))
    ATTENTION_FORWARD_FACING_WEIGHT: float = float(os.getenv("ATTENTION_FORWARD_FACING_WEIGHT", "0.5"))
    ATTENTION_GAZE_STABILITY_WEIGHT: float = float(os.getenv("ATTENTION_GAZE_STABILITY_WEIGHT", "0.3"))

    # -----------------------------------------------------------------------
    # Gemini API Configuration (Primary LLM)
    # -----------------------------------------------------------------------
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str   = os.getenv("GEMINI_MODEL", "gemini-2.5-pro-preview-05-06")

    # -----------------------------------------------------------------------
    # Groq API Configuration (Fallback LLM)
    # -----------------------------------------------------------------------
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL: str   = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    
    # Categorization Thresholds
    THRESHOLD_AT_RISK: float = float(os.getenv("THRESHOLD_AT_RISK", "0.4"))
    THRESHOLD_HIGH_POTENTIAL: float = float(os.getenv("THRESHOLD_HIGH_POTENTIAL", "0.75"))

    # DeepFace Configuration (optional, for emotion analysis)
    USE_DEEPFACE: bool = os.getenv("USE_DEEPFACE", "True").lower() == "true"
    DEEPFACE_SAMPLE_FPS: float = float(os.getenv("DEEPFACE_SAMPLE_FPS", "2.0"))
    DEEPFACE_EMA_ALPHA: float = float(os.getenv("DEEPFACE_EMA_ALPHA", "0.40"))
    DEEPFACE_FEAR_DAMP: float = float(os.getenv("DEEPFACE_FEAR_DAMP", "1.0"))
    DEEPFACE_BACKEND: str = os.getenv("DEEPFACE_BACKEND", "opencv")
    DEEPFACE_CROP_MARGIN: float = float(os.getenv("DEEPFACE_CROP_MARGIN", "0.20"))

    @classmethod
    def validate(cls) -> bool:
        """
        Validate that required configuration values are set.
        Returns True if valid, raises ValueError if not.
        """
        required_fields = [
            ("SUPABASE_URL",      cls.SUPABASE_URL),
            ("SUPABASE_ANON_KEY", cls.SUPABASE_ANON_KEY),
        ]
        
        missing_fields = [field for field, value in required_fields if not value]
        
        if missing_fields:
            raise ValueError(
                f"Missing required environment variables: {', '.join(missing_fields)}\n"
                f"Please set them in your .env file"
            )

        # Warn (don't fail) if neither LLM is configured
        if not cls.GEMINI_API_KEY and not cls.GROQ_API_KEY:
            import warnings
            warnings.warn(
                "Neither GEMINI_API_KEY nor GROQ_API_KEY is set. "
                "Activity generator will fall back to static library.",
                RuntimeWarning,
            )
        
        return True
    
    @classmethod
    def ensure_directories(cls):
        """Ensure required directories exist."""
        cls.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        cls.TEMP_DIR.mkdir(parents=True, exist_ok=True)
    
    @classmethod
    def get_max_video_size_bytes(cls) -> int:
        """Get maximum video size in bytes."""
        return cls.MAX_VIDEO_SIZE_MB * 1024 * 1024


# Initialize directories on import
Config.ensure_directories()