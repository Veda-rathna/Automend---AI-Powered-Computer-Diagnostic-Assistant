<div align="center">

# 🛠️ AutoMend AI

### AI-powered PC diagnostics: describe the problem, get a fix

*Collects live system telemetry, works out whether the issue is **hardware or software**, estimates the repair cost in ₹, and points you to the nearest service center.*

[![CI](https://github.com/Veda-rathna/Automend-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Veda-rathna/Automend-AI/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-4.2%E2%80%935.2-092E20?logo=django&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![Google Gemini](https://img.shields.io/badge/Google%20Gemini-2.5-8E75B2?logo=googlegemini&logoColor=white)
![Platform](https://img.shields.io/badge/Best%20on-Windows-0078D6?logo=windows&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[Features](#-features) · [Screenshots](#-screenshots) · [Quick start](#-quick-start) · [Architecture](#-architecture) · [API](#-api-reference) · [Troubleshooting](#-troubleshooting)

<img src="docs/screenshots/home.png" alt="AutoMend home page" width="900">

</div>

---

## ✨ Features

| | Feature | What it does |
|---|---|---|
| 🩺 | **AI Diagnosis chat** | Describe the problem in plain words. AutoMend reads CPU, memory, disk, network, GPU and display telemetry and returns a diagnosis with step-by-step fixes. |
| 🔀 | **Hardware vs software triage** | Every answer is classified. Hardware faults show a warning card with shortcuts to service centers and hardware protection. |
| 💰 | **Repair cost estimate (₹)** | An approximate price range for the likely repair, tuned for the Indian market. |
| 🧠 | **3-level AI fallback** | Google Gemini → local LLaMA (llama.cpp / LM Studio) → built-in offline engine. You always get an answer. |
| 📍 | **Service center finder** | Interactive map of nearby authorised service centers with brand filter, radius slider, call and directions buttons. |
| 🔐 | **Hardware Protection** | Creates an encrypted fingerprint (`.hwh`) of your components *before* a repair, then checks afterwards whether anything was swapped. |
| ⬆️ | **Upgrade Checker** | Scans your specs, checks whether a planned upgrade is compatible, and suggests budget-based upgrades. |
| 💬 | **Chat history** | Conversations are auto-saved and can be reopened or deleted from the sidebar. |
| 📄 | **Downloadable reports** | Each diagnosis can be downloaded as a JSON report with all telemetry. |
| 🟢 | **Backend status badge** | The navigation bar shows whether the backend is reachable. Hover it to see the AI fallback chain. |
| 📱 | **Responsive design** | Works on phones, tablets and desktops, with a mobile menu, scroll animations and an interactive symptom preview on the home page. |
| 🛡️ | **Crash-safe UI** | An error screen replaces blank pages, and unknown URLs show a "Page not found" page. |

> [!TIP]
> No API key? No problem. Without Gemini or a local model, AutoMend still answers using its **offline diagnostic engine**, which covers common issues: blue screens, display, slowness, network, audio, storage, overheating and power problems.

## 📸 Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/diagnosis-welcome.png" alt="Diagnosis start screen"><p align="center"><b>Diagnosis</b>: start a chat or pick an example</p></td>
    <td width="50%"><img src="docs/screenshots/diagnosis-result.png" alt="Diagnosis result"><p align="center"><b>Result</b>: hardware alert, ₹ estimate, copy & report</p></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/hardware-protection.png" alt="Hardware protection"><p align="center"><b>Hardware Protection</b>: encrypted fingerprint</p></td>
    <td><img src="docs/screenshots/compatibility-checker.png" alt="Upgrade checker"><p align="center"><b>Upgrade Checker</b>: compatibility & suggestions</p></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/service-centers.png" alt="Service centers"><p align="center"><b>Service Centers</b>: nearest first (map tiles load online)</p></td>
    <td><img src="docs/screenshots/about.png" alt="About page"><p align="center"><b>About</b></p></td>
  </tr>
</table>

<details>
<summary><b>📱 Mobile screenshots</b></summary>

<p align="center">
  <img src="docs/screenshots/mobile-home.png" alt="Mobile home" width="230">
  <img src="docs/screenshots/mobile-menu.png" alt="Mobile menu" width="230">
  <img src="docs/screenshots/mobile-diagnosis.png" alt="Mobile diagnosis" width="230">
</p>

</details>

## 🚀 Quick start

> [!IMPORTANT]
> You need **Python 3.10+** and **Node.js 18+**. Run the backend on **Windows** for full hardware telemetry (WMI / PowerShell). On Linux and macOS it still runs, with fewer sensors.

**1. Clone**

```bash
git clone https://github.com/Veda-rathna/Automend-AI.git
cd Automend-AI
```

**2. Backend (Django API on port 8000)**

```bash
cd backend
python -m venv venv
venv\Scripts\activate            # Windows  (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
python manage.py migrate
python manage.py runserver
```

**3. Frontend (React app on port 3000)**

```bash
cd frontend
npm install
npm start
```

Open **http://localhost:3000**. The badge at the top right should say **Backend online**.

<details>
<summary><b>⚙️ Configuration (<code>backend/.env</code>)</b></summary>

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `local` | `gemini` (Gemini → LLaMA → offline) or `local` (LLaMA → offline) |
| `GEMINI_API_KEY` | – | Key from [Google AI Studio](https://aistudio.google.com/app/apikey) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Any Gemini model id |
| `LLAMA_API_BASE` | `http://127.0.0.1:1234` | OpenAI-compatible server (llama.cpp, LM Studio) |
| `LLAMA_MODEL_ID` | `reasoning-llama-3.1-…` | Model name sent to that server |
| `LLAMA_TIMEOUT` | `600` | Seconds to wait for the local model |
| `LLAMA_VERIFY_SSL` | `true` | Set `false` only for self-signed tunnels |
| `DJANGO_DEBUG` | `true` | Set `false` in production |
| `DJANGO_SECRET_KEY` | dev key | **Required** when `DJANGO_DEBUG=false` |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000,…` | Comma-separated frontend URLs |
| `REPORTS_DIR` | `backend/reports` | Where JSON reports are saved |
| `MAX_UPLOAD_SIZE` | `10485760` | Upload limit in bytes (10 MB) |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`… |

The frontend reads **`REACT_APP_API_BASE_URL`** (default `http://localhost:8000`) if your backend runs elsewhere:

```bash
REACT_APP_API_BASE_URL=http://192.168.1.20:8000 npm start
```

</details>

<details>
<summary><b>🔮 Enabling Google Gemini</b></summary>

1. Create a key at [Google AI Studio](https://aistudio.google.com/app/apikey).
2. In `backend/.env`:
   ```env
   LLM_PROVIDER=gemini
   GEMINI_API_KEY=your_key_here
   GEMINI_MODEL=gemini-2.5-flash
   ```
3. Restart the backend. Answers show **"via Google Gemini"** under each reply.

AutoMend uses the current [`google-genai`](https://pypi.org/project/google-genai/) SDK. If only the older `google-generativeai` package is installed, it is used automatically.

</details>

<details>
<summary><b>🦙 Using a local LLaMA model (offline / private)</b></summary>

Start any OpenAI-compatible server, such as [LM Studio](https://lmstudio.ai/) or `llama-server` from llama.cpp, on port `1234`, then set:

```env
LLM_PROVIDER=local
LLAMA_API_BASE=http://127.0.0.1:1234
LLAMA_MODEL_ID=<the model name your server reports>
```

</details>

<details>
<summary><b>🌡️ Optional: deep sensor telemetry (temperatures, fans, voltages)</b></summary>

```bash
pip install pythonnet nvidia-ml-py3
```

`pythonnet` enables LibreHardwareMonitor sensors on Windows, and `nvidia-ml-py3` enables NVIDIA GPU telemetry. Without them AutoMend falls back to `psutil` / `GPUtil` data.

</details>

## 🏗️ Architecture

```mermaid
flowchart LR
    U([👤 User]) --> FE[React app<br/>:3000]
    FE -- REST/JSON --> API[Django REST API<br/>:8000]
    API --> HM[Hardware monitor<br/>psutil · WMI · PowerShell]
    API --> LLM{LLM fallback chain}
    LLM -->|1| G[Google Gemini]
    LLM -->|2| L[Local LLaMA]
    LLM -->|3| O[Offline engine]
    API --> DB[(SQLite<br/>conversations)]
    API --> R[/JSON reports/]
    API --> SC[/service_centers.csv/]
```

### How a diagnosis works

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant FE as React
    participant API as /api/predict/
    participant HW as Hardware monitor
    participant AI as LLM chain
    U->>FE: "Screen is flickering"
    FE->>API: POST input_text
    API->>HW: collect telemetry for "display" issue
    HW-->>API: CPU, RAM, GPU, display data
    API->>AI: prompt + telemetry
    alt Gemini or LLaMA answers
        AI-->>API: diagnosis + MCP_TASKS (hardware/software)
    else every provider fails
        API->>API: offline rule-based analysis
    end
    API-->>FE: diagnosis, hardware flag, ₹ estimate, report link
    FE->>API: auto-save conversation
```

<details>
<summary><b>📁 Project structure</b></summary>

```
Automend-AI/
├── backend/
│   ├── pc_diagnostic/            # Django project: settings, urls, main API views
│   │   ├── views.py              # predict, telemetry, reports, hardware hash, service centers, upgrades, health
│   │   ├── llm/                  # Gemini + local LLaMA providers and the fallback chain
│   │   ├── hardware_monitor.py   # telemetry collection
│   │   ├── hardware_hash.py      # encrypted hardware fingerprint
│   │   ├── hardware_compatibility.py
│   │   └── report_generator.py
│   ├── ai_diagnostic/            # conversation models, API and tests
│   ├── autogen_integration/      # optional AutoGen multi-agent task runner
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── config.js             # API base URL
│       ├── components/           # chat, history, layout
│       └── pages/                # Home, Diagnosis, Hardware Protection, Service Centers, Upgrade Checker, About
├── docs/screenshots/
├── service_centers.csv           # service center data (Chennai)
└── DOCS.md                       # extended documentation
```

</details>

## 📡 API reference

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health/` | Backend status, version and configured AI chain |
| `POST` | `/api/predict/` | Main diagnosis (`input_text`, optional `telemetry_data`, `generate_report`) |
| `GET` | `/api/telemetry/?issue=…` | Raw telemetry without AI |
| `GET` | `/api/reports/` | List saved JSON reports |
| `GET` | `/api/download_report/<file>/` | Download a report |
| `POST` | `/api/hardware-hash/generate/` | Create an encrypted `.hwh` fingerprint |
| `POST` | `/api/hardware-hash/analyze/` | Upload a `.hwh` file and compare it with current hardware |
| `POST` | `/api/service-centers/nearby/` | Centers within `radius_km` of `latitude`/`longitude` |
| `GET` | `/api/compatibility/scan/` | Detailed hardware specs |
| `POST` | `/api/compatibility/check/` | Check a proposed upgrade |
| `POST` | `/api/compatibility/recommendations/` | Budget-based upgrade suggestions |
| `GET/POST` | `/api/conversations/…` | List, create, read, update, delete and bulk-save chats |
| `POST` | `/api/mcp/execute/` · `/parse/` · `GET /status/` | Optional AutoGen task execution |

<details>
<summary><b>Example: <code>POST /api/predict/</code></b></summary>

```bash
curl -X POST http://localhost:8000/api/predict/ \
  -H "Content-Type: application/json" \
  -d '{"input_text": "My laptop screen is flickering", "generate_report": true}'
```

```jsonc
{
  "success": true,
  "message": "## Diagnosis Summary ...",
  "ai_provider": "Google Gemini",          // or "Local LLaMA" / "Offline Mock Engine"
  "is_hardware_issue": true,
  "hardware_issue_details": { "component": "Display panel", "navigation_options": { ... } },
  "repair_cost_estimate": { "estimated_min": 7000, "estimated_max": 35000, "currency": "INR" },
  "reports": { "json": { "download_url": "/api/download_report/pc_diagnosis_data_....json/" } },
  "telemetry_summary": { "cpu_usage": 12.5, "memory_usage": 61.2 }
}
```

</details>

## 🧪 Tests

```bash
# Backend: LLM calls are mocked, no API key needed
cd backend && python manage.py test ai_diagnostic

# Frontend
cd frontend && npm test -- --watchAll=false
```

GitHub Actions runs both on every push and pull request (see the badge above).

> [!NOTE]
> The `backend/test_*.py` files are **manual scripts** that talk to real services (Gemini, a local model, a running server). Run them one by one with `python test_xxx.py`. The automated suite lives in `backend/ai_diagnostic/tests.py`.

## 🩹 Troubleshooting

<details>
<summary><b>Badge says "Backend offline"</b></summary>

- Make sure `python manage.py runserver` is running on port **8000**.
- If the backend runs on another host or port, start the frontend with `REACT_APP_API_BASE_URL`.
- If you opened the frontend from a different origin, add it to `CORS_ALLOWED_ORIGINS`.

</details>

<details>
<summary><b>Every answer says "via Offline Mock Engine"</b></summary>

Neither Gemini nor the local model answered. Check the backend console for the reason, which usually is:
- `GEMINI_API_KEY` is missing, invalid, or out of quota, or `LLM_PROVIDER` is not `gemini`.
- The local model server is not running at `LLAMA_API_BASE`.

</details>

<details>
<summary><b><code>pip install</code> fails on Linux/macOS</b></summary>

Pull the latest version. `wmi` is now installed only on Windows.

</details>

<details>
<summary><b>Upgrade Checker says "The AI service is unavailable"</b></summary>

Unlike the diagnosis chat, the Upgrade Checker needs a real AI model; it has no offline mode. Set `GEMINI_API_KEY` (with `LLM_PROVIDER=gemini`) or start your local LLaMA server.

</details>

<details>
<summary><b>Hardware Protection: "Decryption failed"</b></summary>

Use the same password that you used to create the `.hwh` file. If you left it empty, the default password was used, so leave it empty again.

</details>

> [!WARNING]
> **Before deploying:** set `DJANGO_DEBUG=false`, a strong `DJANGO_SECRET_KEY`, real `DJANGO_ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS`. The API has **no authentication**, so do not expose it to the internet as is.

## 🗺️ Roadmap

- [x] Gemini → LLaMA → offline fallback chain
- [x] Hardware vs software triage with ₹ cost estimate
- [x] Service center map, hardware fingerprinting, upgrade checker
- [x] Chat history, downloadable reports, backend health badge
- [x] Automated tests and CI
- [x] MIT license
- [ ] User accounts and authentication
- [ ] PDF reports
- [ ] Service centers beyond Chennai
- [ ] Multi-language UI (Tamil, Hindi)

## 🤝 Contributing

1. Fork the repo and create a branch: `git checkout -b feature/my-change`
2. Run the tests (see above)
3. Open a pull request with a short description and screenshots for UI changes

## 📄 License

Released under the [MIT License](LICENSE).

<div align="center">

Made with ❤️ by [Veda-rathna](https://github.com/Veda-rathna) · ⭐ Star the repo if AutoMend helped you!

</div>
