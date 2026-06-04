# Baal Vikas - AI-Powered Early Developmental Screening System

Version 2.0 - Production Ready

## Overview

Baal Vikas is an AI-powered early screening system for children aged 3-5 at Anganwadi centers in Andhra Pradesh. The system identifies developmental delays and high-potential children through comprehensive assessment combining Telugu Q&A, video analysis, and speech recognition.

## Features

- **Video Analysis**: MediaPipe-based face detection, attention scoring, hearing response
- **Audio Analysis**: Speech clarity and vocalization assessment using Librosa
- **Multi-Signal Detection**: Differentiates between shyness and developmental delays
- **Privacy-First**: Automatic video deletion after processing
- **Telugu Support**: Recommendations and Q&A in Telugu
- **Three-Category Assessment**: LOW_RISK, AT_RISK, HIGH_POTENTIAL

## Tech Stack

- **Framework**: FastAPI 0.110.0
- **Video Processing**: MediaPipe 0.10.11, OpenCV
- **Audio Processing**: Librosa 0.10.1
- **Database**: Supabase
- **AI Models**: Google Gemini (for Telugu Q&A generation)
- **Logging**: Loguru

## Project Structure

```
baalvikas/
├── .env                      # Environment variables (DO NOT COMMIT)
├── config.py                 # Configuration management
├── main.py                   # FastAPI application entry point
├── requirements.txt          # Python dependencies
├── run_dev.sh               # Development server script
│
├── app/
│   ├── api/                 # API route handlers
│   │   ├── screening.py     # Main screening endpoint
│   │   ├── children.py      # Children management
│   │   ├── users.py         # Authentication
│   │   └── followups.py     # Follow-up tracking
│   │
│   ├── models/              # Pydantic data models
│   │   ├── screening.py     # Screening request/response schemas
│   │   ├── children.py      # Child data models
│   │   ├── users.py         # User/auth models
│   │   └── followups.py     # Follow-up models
│   │
│   ├── services/            # Business logic
│   │   ├── supabase.py      # Database operations
│   │   ├── face_detection.py    # MediaPipe video analysis
│   │   ├── audio_analysis.py    # Librosa audio processing
│   │   └── media_processing.py  # Video/audio extraction
│   │
│   └── utils/               # Utility functions
│       └── file_utils.py    # File handling & cleanup
│
└── venv/                    # Virtual environment
```

## Setup Instructions

### 1. Clone Repository

```bash
git clone <repository-url>
cd baalvikas
```

### 2. Create Virtual Environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create `.env` file in root directory:

```env
# Supabase Configuration
SUPABASE_URL=your_supabase_project_url
SUPABASE_ANON_KEY=your_supabase_anon_key
SUPABASE_SERVICE_KEY=your_supabase_service_role_key

# Gemini API (for Telugu Q&A)
GEMINI_API_KEY=your_gemini_api_key

# API Configuration (optional, has defaults)
API_HOST=0.0.0.0
API_PORT=8000
DEBUG_MODE=True

# Processing Configuration
MAX_VIDEO_SIZE_MB=100
VIDEO_PROCESSING_TIMEOUT=120

# Model Thresholds
THRESHOLD_AT_RISK=0.4
THRESHOLD_HIGH_POTENTIAL=0.75
```

### 5. Run Development Server

```bash
# Option 1: Using script
./run_dev.sh

# Option 2: Direct uvicorn
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# Option 3: Run main.py
python main.py
```

### 6. Access API Documentation

Open browser: http://localhost:8000/docs

## API Endpoints

### Screening
- `POST /api/screening/analyze` - Analyze screening video
- `GET /api/screening/health` - Health check

### Children
- `GET /api/children/?center_id={id}` - List children in center
- `GET /api/children/{child_id}` - Get child details
- `GET /api/children/{child_id}/screening-history` - Get screening history

### Users
- `POST /api/users/login` - Authenticate user
- `GET /api/users/me` - Get current user
- `GET /api/users/profile` - Get worker profile with stats
- `POST /api/users/logout` - Logout

### Follow-ups
- `GET /api/followups/?center_id={id}` - List follow-ups
- `GET /api/followups/pending?center_id={id}` - Pending follow-ups only
- `POST /api/followups/submit` - Submit follow-up notes
- `GET /api/followups/{session_id}` - Get follow-up details

## Usage Example

### Screening Analysis

```bash
curl -X POST "http://localhost:8000/api/screening/analyze" \
  -H "Content-Type: multipart/form-data" \
  -F "video=@screening_video.mp4" \
  -F "child_id=CHILD_001" \
  -F "worker_id=WORKER_123" \
  -F "age_months=48" \
  -F 'cues=[{"t_start": 5.0, "t_end": 7.0, "side": "L"}]' \
  -F "capture_lat=17.385044" \
  -F "capture_lng=78.486671"
```

Response:
```json
{
  "speech_language_score": 0.75,
  "attention_engagement_score": 0.82,
  "hearing_response_score": 0.68,
  "final_category": "LOW_RISK",
  "top_reasons": ["Age-appropriate development observed"],
  "output_summary": "Child shows age-appropriate developmental progress",
  "recommendations_worker_te": "రోజువారీ మాట్లాడే కార్యకలాపాలు కొనసాగించండి",
  "recommendations_parent_te": "ప్రతిరోజూ 10-15 నిమిషాలు శిశువుతో మాట్లాడండి",
  "session_id": "SESSION_001"
}
```

## Privacy & Security

- ✅ Videos automatically deleted after processing
- ✅ Scheduled cleanup runs hourly
- ✅ All operations logged for audit
- ✅ Row-Level Security (RLS) in Supabase
- ✅ JWT-based authentication
- ✅ No diagnostic language (government compliance)

## Development Guidelines

### Adding New Features

1. **Models**: Add Pydantic schemas in `app/models/`
2. **Services**: Add business logic in `app/services/`
3. **API Routes**: Add endpoints in `app/api/`
4. **Update main.py**: Include new router if needed

### Code Standards

- Use type hints for all functions
- Add docstrings to all public methods
- Use loguru for logging
- Handle errors with HTTPException
- Validate input with Pydantic models

### Testing

```bash
# Run tests (when test suite is added)
pytest tests/

# Manual API testing
# Use FastAPI docs at /docs for interactive testing
```

## Troubleshooting

### Issue: Import errors

**Solution**: Make sure you're in the virtual environment and all dependencies are installed

```bash
pip install -r requirements.txt
```

### Issue: Supabase connection fails

**Solution**: Check your `.env` file has correct Supabase credentials

### Issue: Video processing is slow

**Solution**: 
- Check video size (limit to 100MB in config)
- Ensure proper hardware (GPU recommended for MediaPipe)
- Adjust `VIDEO_PROCESSING_TIMEOUT` in .env

### Issue: Port 8000 already in use

**Solution**: Change port in `.env` or kill existing process

```bash
# Find process
lsof -i :8000

# Kill process
kill -9 <PID>
```

## Contributing

1. Create feature branch
2. Make changes
3. Test thoroughly
4. Submit pull request

## License

Government of Andhra Pradesh - Internal Use Only

## Contact

For issues or questions, contact the development team.

---

**Version**: 2.0.0  
**Last Updated**: January 2026