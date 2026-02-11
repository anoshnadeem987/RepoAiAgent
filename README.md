HEAD
# Security GitHub AI Agent

A FastAPI app that ingests GitHub repositories, runs security analysis (OWASP-style), and lets you ask questions over the codebase. Supports repo analysis, snippet/code analysis, risk scoring, and downloadable PDF reports.

---

## What you need

- **Python 3.10+**
- **Git**
- **Mistral API key** (for embeddings and optional chat)
- **GitHub token** (optional; only for private repos)

---

## 1. Get the project from GitHub

```bash
git clone https://github.com/YOUR_USERNAME/repoAiAgent.git
cd repoAiAgent
```

*(Replace `YOUR_USERNAME` and repo name with your actual GitHub URL.)*

---

## 2. Create a virtual environment (recommended)

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```cmd
python -m venv venv
venv\Scripts\activate.bat
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

---

## 3. Install dependencies

With the virtual environment activated:

```bash
pip install -r requirements.txt
```

---

## 4. Configure environment variables

In the project root, create a file named **`.env`**:

```env
MISTRAL_API_KEY=your_mistral_api_key_here
GITHUB_TOKEN=optional_for_private_repos
```

- **MISTRAL_API_KEY** – Required. Get it from [Mistral AI](https://console.mistral.ai/).
- **GITHUB_TOKEN** – Optional. Only needed to ingest **private** GitHub repos. Create a token at GitHub → Settings → Developer settings → Personal access tokens.

---

## 5. Run the app

From the project root (with venv activated):

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

- **Local:** open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.
- **On a server:** use `http://YOUR_SERVER_IP:8000` (ensure port 8000 is allowed).

To run on a different port, e.g. 8080:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

---

## 6. Using the app

1. **Ingest a repo**  
   Enter a GitHub repo URL (e.g. `https://github.com/owner/repo`). For private repos, add your GitHub token in the field and click **Ingest repo**.

2. **Run security analysis**  
   Select the repo from the dropdown and click **Run security analysis**. You get a risk score and a list of findings. Use **Download PDF** to get a report.

3. **Ask questions**  
   - **Code snippet:** Paste code (or use a code block) and click **Ask** to run security analysis on that snippet and get a risk score and findings.  
   - **General question:** Type a normal question and click **Ask** to get an answer from the ingested repo (RAG).

4. **Download report**  
   After analysis (repo or snippet), use **Download PDF** to save the report. Reports are also available at:
   - `/download-report/{source_id}` (repo name or `snippet:session_id`)
   - `/download-pdf/{repo}` (repo only)

---

## Main API endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Web UI |
| GET | `/health` | Health check |
| GET | `/repos` | List ingested repos |
| POST | `/ingest` | Ingest a GitHub repo (body: `repo_url`, optional `github_token`) |
| POST | `/analyze` | Run security analysis on a repo (body: `repo`) |
| POST | `/ask` | Ask a question or analyze a code snippet (body: `question`, optional `repo`, `session_id`) |
| POST | `/query` | RAG query only (body: `question`, optional `repo`, `session_id`) |
| GET | `/report/{repo}` | Get report JSON (or `?format=html`) |
| GET | `/download-report/{source_id}` | Download PDF by repo or `snippet:session_id` |
| GET | `/download-pdf/{repo}` | Download PDF by repo name |

---

## Project layout

```
repoAiAgent/
├── app/
│   ├── main.py           # FastAPI app and routes
│   ├── config.py         # Settings and env vars
│   ├── security_analyzer.py  # Unified security analysis
│   ├── report_generator.py   # PDF report generation
│   ├── github_ingest.py  # Clone and chunk repos
│   ├── vector_store.py   # Qdrant vector store
│   ├── embeddings.py     # Mistral embeddings
│   ├── rag_engine.py     # RAG retrieval
│   ├── memory.py         # In-memory store (repos, reports, analysis)
│   ├── models.py         # Pydantic models
│   └── templates/        # HTML templates
├── .env                  # Your secrets (create this; do not commit)
├── requirements.txt
└── README.md             # This file
```

---

## Run analyzer tests

```bash
python -m app.security_analyzer
```

You should see: `All analyzer tests passed.`

---

## Troubleshooting

- **“Embedding service unavailable”** – Check `MISTRAL_API_KEY` in `.env` and that the key is valid.
- **Ingest fails for a private repo** – Set `GITHUB_TOKEN` in `.env` and use the token field in the UI when ingesting.
- **Port already in use** – Use another port, e.g. `--port 8080`.
- **PDF download not found** – Run **Run security analysis** (or analyze a snippet via **Ask**) first; then use **Download PDF**.

---

## License

Use according to your repository’s license.
=======
# RepoAiAgent
>>>>>>> a4c296ab67e1a0ab022f1cf6b3ab59a2e9a486f7
