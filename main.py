from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
import sys

# Import configuration
from config import Config

# Import API routers
from app.api import screening, children, users, followups
from app.services import autism_screening
from app.services.ml_prediction import get_ml_service
from app.api.activity_review import router as activity_review_router   # ← NEW

# Configure loguru logger
logger.remove()  # Remove default handler
logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
    level="INFO" if not Config.DEBUG_MODE else "DEBUG"
)

# Initialize the FastAPI app
app = FastAPI(
    title="Baal Vikas Screening API",
    description="AI-powered early developmental screening system for Anganwadi centers",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Configure CORS (Cross-Origin Resource Sharing)
# This allows mobile app to communicate with API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routers with prefixes
app.include_router(
    screening.router,
    prefix="/api/screening",
    tags=["Screening"]
)

app.include_router(
    children.router,
    prefix="/api/children",
    tags=["Children"]
)

app.include_router(
    users.router,
    prefix="/api/users",
    tags=["Users"]
)

app.include_router(
    followups.router,
    prefix="/api/followups",
    tags=["Follow-ups"]
)

app.include_router(
    autism_screening.router,
    prefix="/api/autism-screening",
    tags=["Autism Screening"]
)

app.include_router(                          # ← NEW
    activity_review_router,                  # ← NEW
    prefix="/api/activity-review",           # ← NEW
    tags=["Activity Review"],                # ← NEW
)                                            # ← NEW


@app.on_event("startup")
async def startup_event():
    """
    Execute on application startup.
    """
    logger.info("=" * 60)
    logger.info("🚀 Baal Vikas Screening API Starting...")
    logger.info("=" * 60)
    
    # Validate configuration
    try:
        Config.validate()
        logger.info("✅ Configuration validated successfully")
    except ValueError as e:
        logger.error(f"❌ Configuration validation failed: {e}")
        raise
    
    # Ensure required directories exist
    Config.ensure_directories()
    logger.info(f"✅ Directories created: {Config.TEMP_DIR}, {Config.UPLOAD_DIR}")
    
    # Log configuration (without sensitive data)
    logger.info(f"📍 API Host: {Config.API_HOST}")
    logger.info(f"📍 API Port: {Config.API_PORT}")
    logger.info(f"🐛 Debug Mode: {Config.DEBUG_MODE}")
    logger.info(f"📦 Max Video Size: {Config.MAX_VIDEO_SIZE_MB}MB")
    logger.info(f"⚙️  MediaPipe Confidence: {Config.MEDIAPIPE_MIN_DETECTION_CONFIDENCE}")
    logger.info(f"🎯 AT_RISK Threshold: {Config.THRESHOLD_AT_RISK}")
    logger.info(f"🎯 HIGH_POTENTIAL Threshold: {Config.THRESHOLD_HIGH_POTENTIAL}")

    # Log LLM provider status                                              ← NEW
    gemini_key = (Config.GEMINI_API_KEY or "").strip()                    # ← NEW
    groq_key   = (Config.GROQ_API_KEY   or "").strip()                    # ← NEW
    if gemini_key:                                                         # ← NEW
        logger.info(f"🤖 LLM Primary  : Gemini ({Config.GEMINI_MODEL})") # ← NEW
    else:                                                                  # ← NEW
        logger.warning("⚠️  GEMINI_API_KEY not set — Gemini disabled")    # ← NEW
    if groq_key:                                                           # ← NEW
        logger.info(f"🤖 LLM Fallback : Groq ({Config.GROQ_MODEL})")     # ← NEW
    else:                                                                  # ← NEW
        logger.warning("⚠️  GROQ_API_KEY not set — Groq disabled")        # ← NEW
    if not gemini_key and not groq_key:                                    # ← NEW
        logger.warning(                                                    # ← NEW
            "⚠️  No LLM configured — activity generator will use "        # ← NEW
            "static library fallback"                                      # ← NEW
        )                                                                  # ← NEW

    # Schedule cleanup task for privacy compliance
    from app.utils.file_utils import schedule_cleanup_task
    schedule_cleanup_task()
    logger.info("✅ Scheduled cleanup task started (runs hourly)")

    # Preload ML service early so DeepFace import side-effects don't break model loading later.
    try:
        ml_service = get_ml_service()
        if ml_service.model_loaded:
            logger.info("✅ ML model preloaded successfully at startup")
        else:
            logger.warning("⚠️ ML model preload failed; API will fall back to rule-based categorization")
    except Exception as e:
        logger.warning(f"⚠️ ML service preload failed: {e}")
    
    logger.info("=" * 60)
    logger.info("✨ Baal Vikas API Ready!")
    logger.info("📚 API Documentation: http://localhost:8000/docs")
    logger.info("=" * 60)


@app.on_event("shutdown")
async def shutdown_event():
    """
    Execute on application shutdown.
    """
    logger.info("🛑 Baal Vikas Screening API Shutting Down...")
    
    # Cleanup any remaining temporary files
    from app.utils.file_utils import FileUtils
    deleted_temp = FileUtils.cleanup_directory(Config.TEMP_DIR, max_age_hours=0)
    deleted_upload = FileUtils.cleanup_directory(Config.UPLOAD_DIR, max_age_hours=0)
    
    logger.info(f"🧹 Cleanup complete: {deleted_temp + deleted_upload} files deleted")
    logger.info("👋 Goodbye!")


@app.get("/")
async def root():
    """
    Root endpoint - API health check.
    """
    return {
        "message": "Welcome to Baal Vikas Screening API",
        "version": "2.0.0",
        "status": "healthy",
        "docs": "/docs"
    }


@app.get("/health")
async def health_check():
    """
    Health check endpoint for monitoring.
    """
    return {
        "status": "healthy",
        "service": "baal-vikas-api",
        "version": "2.0.0"
    }


# For development: run with `uvicorn main:app --reload`
if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host=Config.API_HOST,
        port=Config.API_PORT,
        reload=Config.DEBUG_MODE,
        log_level="info"
    )