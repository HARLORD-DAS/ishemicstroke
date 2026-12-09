# Cerebra Setup Guide (Windows + Intel Integrated Graphics)

## 1. Prerequisites
- Python 3.10+ (`python --version`)
- Node.js 20+ (`node --version`)
- Git
- Existing Supabase project credentials (URL, Anon/Publishable key, Service Role key)

## 2. Configure Environment Variables
1. Copy `.env.example` to `.env` in `Cerebra/`.
2. Copy `frontend/.env.example` to `frontend/.env`.
3. Fill in `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` (backend only), `VITE_SUPABASE_URL`, and `VITE_SUPABASE_ANON_KEY`.

## 3. Supabase Database & Storage Setup
1. Apply `supabase/schema.sql` in your Supabase SQL Editor.
2. Apply `supabase/migrations/202612090002_storage_buckets.sql`.

## 4. Backend Setup (FastAPI on CPU)
```powershell
cd Cerebra\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## 5. Frontend Setup (React + Vite)
```powershell
cd Cerebra\frontend
npm.cmd install
npm.cmd run dev
```
Open `http://127.0.0.1:5173`.
