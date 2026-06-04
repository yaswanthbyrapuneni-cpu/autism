# Baal Vikas – How to Run

## Prerequisites

| Tool | Version | Download |
|------|---------|----------|
| Python | **3.13** | https://python.org/downloads |
| Node.js | 18+ | https://nodejs.org |
| npm | 9+ | included with Node.js |

---

## IMPORTANT – Delete the `venv` Folder First

The zip file includes a `venv/` folder that was built on a different machine.
**It will not work on your machine.** Delete it and create a fresh one:

```bash
# Windows
rmdir /s /q baalvikas\venv

# Mac / Linux
rm -rf baalvikas/venv
```

---

## 1. Backend Setup (FastAPI)

### Step 1 – Create a fresh virtual environment

```bash
cd baalvikas

# Create venv with Python 3.13
python -m venv venv
```

### Step 2 – Activate the virtual environment

```bash
# Windows (PowerShell)
venv\Scripts\Activate.ps1

# Windows (Command Prompt)
venv\Scripts\activate.bat

# Mac / Linux
source venv/bin/activate
```

### Step 3 – Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

> **TensorFlow note:** If `tensorflow` fails to install on Python 3.13, try:
> ```bash
> pip install tensorflow-cpu>=2.18.0
> ```

> **MediaPipe note:** If `mediapipe` fails, try:
> ```bash
> pip install mediapipe --pre
> ```

### Step 4 – Configure environment

The `.env` file is already included at `baalvikas/.env`. It contains:
- `SUPABASE_URL` and `SUPABASE_ANON_KEY` / `SUPABASE_SERVICE_KEY`
- `GEMINI_API_KEY` and `GROQ_API_KEY` for AI recommendations
- `API_HOST=0.0.0.0`, `API_PORT=8000`

No changes needed unless you are using your own API keys.

### Step 5 – Run the backend

```bash
# From the baalvikas/ directory with venv activated
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

- API: **http://localhost:8000**
- Swagger docs: **http://localhost:8000/docs**

---

## 2. Frontend Setup (React + Vite)

### Step 1 – Install dependencies

```bash
cd baalvikas/baalvikas-main
npm install
```

### Step 2 – Configure environment

The `.env.local` file is already present at `baalvikas/baalvikas-main/.env.local`:

```
VITE_API_BASE_URL=http://localhost:8000
```

No changes needed.

### Step 3 – Run the frontend

```bash
# From the baalvikas/baalvikas-main/ directory
npm run dev
```

- Frontend: **http://localhost:8080** (or **http://localhost:8081** if 8080 is taken)

---

## 3. Running Both Together

Open **two separate terminals**:

**Terminal 1 – Backend**
```bash
cd baalvikas
venv\Scripts\Activate.ps1          # Windows PowerShell
# source venv/bin/activate         # Mac / Linux
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 – Frontend**
```bash
cd baalvikas/baalvikas-main
npm run dev
```

Then open **http://localhost:8080** (or 8081) in your browser.

---

## 4. Login Credentials (Demo)

| Field | Value |
|-------|-------|
| Phone | Any 10-digit number (e.g. `5555555555`) |
| OTP   | Any 4-digit code (e.g. `5555`) |

---

## 5. Key Dependencies

### Backend (Python 3.13)
| Package | Purpose |
|---------|---------|
| `fastapi` + `uvicorn` | API server |
| `supabase` | Database client (Supabase/Postgres) |
| `mediapipe` + `opencv-python` | Facial / gesture video analysis |
| `tensorflow>=2.18` + `keras` | ML risk prediction model |
| `librosa` | Audio feature extraction |
| `moviepy>=2.0` | Video processing |
| `google-generativeai` | Gemini AI recommendations |
| `groq` | Groq LLM fallback |
| `loguru` | Structured logging |

### Frontend (Node.js 18+)
| Package | Purpose |
|---------|---------|
| `react` + `react-router-dom` | UI framework |
| `@tanstack/react-query` | Server state / data fetching |
| `axios` | HTTP client |
| `tailwindcss` + `shadcn/ui` | Styling (Radix primitives) |
| `recharts` | Charts and growth graphs |
| `zod` + `react-hook-form` | Form validation |

---

## 6. Database (Supabase)

This project uses **Supabase** (hosted Postgres).

- Project URL: `https://aeaydhfiundslzxwnevr.supabase.co`
- Dashboard: https://supabase.com/dashboard/project/aeaydhfiundslzxwnevr

If the API returns errors on login or screening, check the dashboard — if the
project shows **"Paused"**, click **Restore project** and wait ~2 minutes.

---

## 7. Common Issues

| Problem | Fix |
|---------|-----|
| `venv` activation fails | Delete `venv/` folder and recreate it with `python -m venv venv` |
| `tensorflow` install error | Use `pip install tensorflow-cpu>=2.18.0` instead |
| `mediapipe` install error | Use `pip install mediapipe --pre` |
| Port 8000 already in use | Change `API_PORT` in `.env` and update `.env.local` |
| Frontend shows `ERR_CONNECTION_REFUSED` | Backend is not running — start it first |
| Login fails / 500 errors | Check Supabase dashboard — project may be paused |
| `npm install` fails | Ensure Node.js 18+ is installed: `node --version` |
