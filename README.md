# KutumbOS — Privacy-First Multi-Agent AI Family Operating System

**KutumbOS** is a unified **Multi-Agent Knowledge Graph Pipeline** built for the "Sandwich Generation" — working professionals simultaneously caring for aging parents and young children.

Rather than a disjointed multi-tab app, **8 specialized AI agents** share one **Living Family Knowledge Graph** (NetworkX + DynamoDB), stream live tool execution over **Server-Sent Events (SSE)** to a **Live Agent Activity Log**, and trigger automatic **Cross-Agent Domino Effects** gated by a **Zero-Noise 3-Tier Triage System (Green / Amber / Red)**.

---

## Architecture Highlights

- **1 Living Family Knowledge Graph:** NetworkX MultiDiGraph linking `Grandparent`, `Child`, `Caregiver`, `Medication`, `Condition`, `MemoryEntity`, `Story`, `Scheme`, `Environment`, and `Alert` nodes, with live red critical edges (`SAME_SALT_AS`, `CONTRADICTS`).
- **8 Autonomous Agents (LangGraph Orchestrated):**
  1. **MaskVault:** Zero-Leak Privacy Firewall running **Microsoft Presidio** + custom Indian PII recognizers (`AADHAAR_IN`, `PAN_IN`, `MEDICAL_ID`, `+91 PHONE`) and Pillow image redaction BEFORE any external AI call.
  2. **KathaPulse:** Autonomous vernacular check-in calls (`en-IN`, `hi-IN`, `te-IN`), 3-panel illustrated bedtime storybooks for 7-year-old Aarav, and a pure deterministic Python/NumPy cognitive biomarker engine (Pause-to-Speech Ratio, Pre-Noun Latency, MATTR, Pronoun-to-Noun Ratio, Symbolic RQA, personal Z-score, 48h Acute Cliff >2.2σ, downloadable Non-Diagnostic Neurologist Brief PDF).
  3. **DischargeShield:** OCR (`AWS Textract` / `pdfplumber`) + `openFDA` + Indian brand-to-generic lookup catching silent salt duplicates (e.g. home *Lasix 40mg* + discharge *Frusenex 40mg* = double Furosemide!).
  4. **KavachScam:** Acoustic spoof analyzer (MFCC delta variance, spectral flatness, pitch jitter, HF vocoder artifact ratio) + Social Engineering classifier blocking "Digital Arrest" scams.
  5. **VisionGuard & KidsFit:** In-browser `@mediapipe/tasks-vision` Pose Landmarker (33 skeletal points via WebAssembly, zero video uploaded) with Senior Fall Watch + 10s voice welfare check + Kids/Rehab Posture rep counter.
  6. **VayuDisaster:** Live **Open-Meteo** (temp, PM2.5, AQI) + **UN GDACS** disaster alerts cross-referenced against Knowledge Graph medications and conditions (e.g., >40°C + Loop Diuretic = Severe Dehydration Risk).
  7. **SarkariHaq & BillAudit:** Government scheme RAG matching (Ayushman Bharat PM-JAY Senior 70+ ₹5L universal cover, IGNOAPS, SCSS/80D, NSP) + hospital bill overcharge/duplicate line-item auditor.
  8. **CareOps & Kitchen:** Caregiver check-in audit with zero-noise AMBER neighbor handoff + Fridge-to-Table Dual-Generation Meal Planner (Grandma Low-GI/Low-Sodium + Aarav Peanut-Free shield).
- **3 Synchronized Persona Views:**
  - **Engineer Mission Control** (Rahul, Bengaluru — Focus Mode / On-Call)
  - **Amma's Phone** (Savitri Devi, 72, Vijayawada — giant accessible buttons, trilingual subtitles, scam siren overlay)
  - **Aarav's Bedtime Stories** (7yo — illustrated 3-panel storybook shelf with Grandma's voice playback)

---

## Quick Start (Local Hybrid Mode — `USE_AWS=false`)

Runs 100% out-of-the-box with pre-seeded 5-month longitudinal data, sample PDFs, Presidio, MediaPipe WASM, and live openFDA/Open-Meteo/GDACS APIs (with automatic cached fallback):

```bash
# Terminal 1 — Start FastAPI Backend (default port 8001)
./start_backend.sh

# Terminal 2 — Start Next.js Frontend (port 3000)
./start_frontend.sh
```

Open **http://localhost:3000** and click any of the **4 Stage Demo Domino buttons** at the top of Mission Control.

### Run Backend Tests & RAGAS Evaluation
```bash
cd backend
PYTHONPATH=. .venv/bin/pytest -v
PYTHONPATH=. .venv/bin/python eval_rag.py
```

### Agent Protocols & Live Endpoints
- **MCP Tool Server:** `backend/mcp_server.py` (`check_drug_interaction`, `get_weather_hazard`, `query_family_graph`, `match_govt_schemes`)
- **A2A Agent Card:** `GET http://localhost:8001/.well-known/agent.json`
- **Live Scheme Web Ingestion:** `POST http://localhost:8001/api/schemes/refresh-live`
- **RAGAS Quality Metrics:** `GET http://localhost:8001/api/eval/rag`

---

## Enabling Live AWS Integration (`USE_AWS=true`)

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Set `USE_AWS=true` and populate your AWS credentials, S3 bucket, Bedrock model IDs, and optional SNS Topic ARN.
3. Attach the least-privilege IAM policy in [`docs/iam_policy.json`](docs/iam_policy.json).
4. Verify AWS connectivity and graceful fallback:
   ```bash
   cd backend && PYTHONPATH=. .venv/bin/python ../scripts/aws_smoke_test.py
   ```
5. With `DEMO_RESILIENCE_MODE=true`, any AWS timeout or missing permission automatically falls back to local equivalents and logs the fallback cleanly in the Activity Log — ensuring the live stage demo never crashes.

---

## Deploy Frontend to AWS Amplify (< 5 Minutes)

HTTPS is enabled automatically on Amplify so webcam MediaPipe Pose and microphone permissions work cleanly on stage:

1. Push this monorepo to GitHub/GitLab.
2. In **AWS Amplify Console**, click **Create new app** → connect your repository.
3. Amplify auto-detects [`frontend/amplify.yml`](frontend/amplify.yml) (`appRoot: frontend`).
4. Add environment variable:
   - `NEXT_PUBLIC_API_BASE=https://<your-backend-https-endpoint>`
5. Click **Save and deploy** — live HTTPS URL in ~3 minutes.

---

## Docker Compose (Optional)

```bash
docker compose up --build
```
