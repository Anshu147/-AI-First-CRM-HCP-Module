# CRM HCP Interaction Assistant (AI-First Life Sciences Module)

An AI-first CRM module designed for life sciences sales representatives to log and audit visits to Healthcare Professionals (HCPs). Powered by FastAPI, LangGraph, and React + Redux, this application converts conversational, free-form text transcripts into structured, audit-ready CRM logs while enforcing live compliance checks.

---

## Key Features

1. **AI Interaction Parser**: Input free-text visit transcripts (e.g., *"Met Dr. Sarah Jenkins today, gave her 3 sample packs..."*) and have AI automatically extract entity fields.
2. **Conversational Form Editing**: Correct populated form fields on the fly using natural language chat commands (e.g., *"Actually, the HCP was Robert Chen"* or *"Change the sample quantity to 4"*) while preserving all other field data.
3. **PhRMA Compliance Engine**: Real-time evaluation of compliance guidelines (e.g., check HCP consent status, limit sample distribution quantities, flag off-label discussions, and audit credentials).
4. **HCP Registry Database**: Integrated lookup modal to search doctor profiles, specialties, and institutional records.

---

## Tech Stack

* **Backend**: FastAPI, LangGraph (LLM Agent Workflows), SQLAlchemy, Pydantic, PostgreSQL/SQLite.
* **Frontend**: React, Redux Toolkit (State Management), Lucide React (Icons).
* **LLM Engine**: Groq SDK running `llama-3.3-70b-versatile` (or fallback).

---

## Project Structure

```text
├── backend/            # FastAPI, Database Models, Schemas, & LangGraph Agent
├── frontend/           # React + Redux Dashboard SPA
suites
├── .env.example        # Environment variable template
├── package.json        # Main scripts to run both client and server concurrently
└── README.md           # This documentation
```

---

## Setup & Installation

### Prerequisites
* Node.js (v18+)
* Python (v3.10+)
* Groq API Key

### 1. Environment Configuration
Create a `.env` file in the root directory:
```bash
cp .env.example .env
```
Open `.env` and fill in your details:
```env
DATABASE_URL=postgresql://postgres:root@localhost:5432/crm # Falls back to SQLite automatically if offline
GROQ_API_KEY=your_actual_groq_api_key_here
```

### 2. Backend Installation
Create a virtual environment and install dependencies:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

### 3. Frontend Installation
Navigate to the frontend folder and install packages:
```bash
cd frontend
npm install
cd ..
```

---

## Running the Application

You can run both the frontend and backend concurrently with a single command from the root directory:

```bash
npm run start
```

* **Frontend Dashboard**: [http://localhost:5173](http://localhost:5173)
* **Backend API Documentation**: [http://localhost:8000/docs](http://localhost:8000/docs)

Alternatively, run them separately in different terminals:
* **Backend**: `python3 -m uvicorn backend.main:app --reload --port 8000`
* **Frontend**: `cd frontend && npm run dev`

---

