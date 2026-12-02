# SYNAPSE — MWI Enterprise Intelligence Setup & Architecture Guide

Production-style two-backend Enterprise RAG Chatbot (**SYNAPSE**) for **Media Wave Interactive Pvt. Ltd. (`mwi_dataset-main`)**.

---

## Architecture Overview

```text
React + Vite + Tailwind CSS (http://localhost:5173)
   │  REST + Server-Sent Events (SSE) + JWT Bearer Auth
   ▼
Node.js + Express.js API Gateway (http://localhost:4000)
   │  Rate Limiting, Zod Validation, SQLite Conversation Store, Axios
   ▼
Python + FastAPI AI & RAG Service (http://127.0.0.1:8000)
   ├── Hybrid Retriever: FAISS Dense (all-MiniLM-L6-v2) + BM25 + RRF + CrossEncoder Rerank
   ├── Read-Only SQLite Agent: Inspected schema + SELECT-only AST validation
   ├── Full-Text Log Analyzer: SQLite FTS5 across all 48,001 log lines
   └── Google Gemini Integration: Official google-genai SDK (retry, backoff, timeout, grounding)
```

---

## Prerequisites

- **Python** 3.11+ (tested on Python 3.12)
- **Node.js** 20+ (tested on Node v24 with built-in `node:sqlite`)
- **Google Gemini API Key** (free tier via [Google AI Studio](https://aistudio.google.com/apikey))

---

## 1. Environment Configuration

Copy `.env.example` to `.env` in the project root and set your `GEMINI_API_KEY`:

```env
GEMINI_API_KEY=your_actual_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

Never expose `GEMINI_API_KEY` to the frontend (`VITE_*` variables must never contain secrets).

---

## 2. Quick Start (3 Terminals or Single Script)

### Option A: One-command dev launcher (PowerShell)
```powershell
.\start-dev.ps1
```

### Option B: Start each service manually

#### Terminal 1 — Python FastAPI AI Service (Port 8000)
```powershell
cd ai_service
.\.venv\Scripts\Activate.ps1
# Optional: rebuild index manually
python -c "from app.ingestion.pipeline import run_ingestion; print(run_ingestion(force_rebuild=True))"
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

#### Terminal 2 — Node.js Express Backend (Port 4000)
```powershell
cd backend
npm install
npm start
```

#### Terminal 3 — React + Vite Frontend (Port 5173)
```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser.

---

## 3. Running Tests & Evaluation Suite

```powershell
# Unit & Security Tests (SQL injection blocking, entity routing, retrieval integrity)
.\ai_service\.venv\Scripts\python.exe -m pytest ai_service\tests\test_security_and_unit.py -v

# Full 9-Category RAG Evaluation Suite
.\ai_service\.venv\Scripts\python.exe ai_service\tests\evaluate_rag.py
```

---

## 4. Exact Citation Formats

Every factual claim in answers is backed by exact, clickable citations:
- **Documents:** `[DOC: filename#pN]`
- **SQLite:** `[SQL: table:primary_key]`
- **Logs:** `[LOG: filename:line_number]`
- **Emails:** `[EMAIL: email_id]`
- **Slack:** `[SLACK: message_id]`

---

## 5. Key API Endpoints

### Express API (`http://localhost:4000/api`)
- `POST /api/chat` — Grounded RAG query returning `{ answer, citations, sources, retrieval_metadata, conversation_id }`
- `POST /api/chat/stream` — Server-Sent Events (SSE) streaming chat
- `POST /api/chat/feedback` — Save message thumbs up/down feedback
- `GET /api/conversations` — List & search conversations (`?q=...`)
- `GET /api/conversations/:id` — Load conversation & messages
- `PATCH /api/conversations/:id` — Rename or clear conversation
- `DELETE /api/conversations/:id` — Delete conversation
- `POST /api/auth/login` & `GET /api/auth/me` — JWT session management
- `GET /api/dataset/overview` — Dataset & SQLite schema stats
- `GET /api/sources/:sourceId` — Fetch exact source record/chunk
- `GET /api/health` — Combined Express + FastAPI health check

### FastAPI AI Service (`http://127.0.0.1:8000`)
- `POST /rag/query` — Hybrid RAG + SQL + Log query pipeline
- `POST /rag/ingest` — Ingest & index all dataset files
- `GET /rag/sources/{source_id}` — Lookup exact chunk, log line, or SQL row
- `GET /rag/dataset/overview` — Index & schema metadata
- `GET /health` — Service & model readiness check
