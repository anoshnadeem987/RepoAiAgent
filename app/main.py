from __future__ import annotations

import json
import logging
import os
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates

from . import github_ingest, memory, rag_engine
from .config import mistral_client
from .embeddings import embed_text, embed_chunks_batched
from .models import AnalyzeRequest, IngestRequest, QueryRequest
from .report_generator import generate_pdf, generate_report
from .security_analyzer import analyze_source
from .utils import error_detail, repo_name_from_url
from .vector_store import get_collection_stats, query_points_for_repo, upsert_vectors

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()
templates = Jinja2Templates(directory="app/templates")

logger.warning(
    "Run: uvicorn app.main:app --host 0.0.0.0 --port 8000"
)


# =====================================================
# UI
# =====================================================

@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> Any:
    return templates.TemplateResponse("index.html", {"request": request})


# =====================================================
# BASIC ENDPOINTS
# =====================================================

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/repos")
def list_repos() -> dict[str, Any]:
    return {"repos": memory.list_repos()}


@app.get("/stats")
def stats() -> dict[str, Any]:
    try:
        return get_collection_stats()
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=error_detail(str(e), "stats_error"),
        )


# =====================================================
# INGEST
# =====================================================

@app.post("/ingest")
def ingest_repo(request: IngestRequest) -> dict[str, Any]:
    repo_url = request.repo_url.strip()
    if not repo_url:
        raise HTTPException(
            status_code=400,
            detail=error_detail("repo_url is required", "validation_error"),
        )

    repo_name = repo_name_from_url(repo_url)
    logger.info("ingest endpoint repo=%s", repo_name)

    github_token = (request.github_token or "").strip() or None
    try:
        chunks_with_payload = github_ingest.build_ingest_chunks(repo_url, github_token=github_token)
    except Exception as e:
        logger.exception("ingest build_ingest_chunks failed repo=%s", repo_name)
        raise HTTPException(
            status_code=500,
            detail=error_detail(f"Ingest failed: {e}", "ingest_error"),
        )

    num_chunks = len(chunks_with_payload)
    logger.info("ingest repo=%s chunks=%d", repo_name, num_chunks)

    embedded = embed_chunks_batched(chunks_with_payload)
    embed_count = len(embedded)
    logger.info("ingest repo=%s embedding_count=%d", repo_name, embed_count)

    embedded_chunks = [{"vector": v, "payload": p} for v, p in embedded]
    indexed = upsert_vectors(embedded_chunks)
    logger.info("ingest repo=%s vector_insert_count=%d", repo_name, indexed)

    memory.clear_repo_analysis(repo_name)
    memory.register_repo(repo_name)

    return {
        "status": "success",
        "repo": repo_name,
        "chunks": num_chunks,
        "vectors_inserted": indexed,
    }


# =====================================================
# SECURITY ANALYSIS (unified pipeline)
# =====================================================

def _analysis_to_report_dict(analysis: dict[str, Any]) -> dict[str, Any]:
    """Build report shape for PDF from unified analysis result."""
    from datetime import datetime, timezone
    source_id = analysis.get("source_id", "report")
    safe_repo = source_id.replace("/", "_").replace(":", "_").strip("_") or "report"
    return {
        "repo": safe_repo,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "risk_score": analysis.get("risk_score", 0),
        "total_files_scanned": 0,
        "issues": analysis.get("findings", []),
    }


@app.post("/analyze")
def analyze(request: AnalyzeRequest):
    """Run security analysis on repo: collect chunks, combine, run unified pipeline."""
    repo = request.repo.strip()
    if not repo:
        raise HTTPException(status_code=400, detail="repo is required")

    try:
        query_vec = embed_text(f"security vulnerabilities in repository {repo}")
    except Exception as e:
        logger.warning("analyze embedding failed: %s", type(e).__name__)
        raise HTTPException(
            status_code=503,
            detail=error_detail("Embedding service unavailable; try again later.", "embed_error"),
        ) from e
    points = query_points_for_repo(query_vec, repo=repo, limit=200)
    combined = "\n\n".join(
        (p.payload or {}).get("content", "") or ""
        for p in points if p.payload
    )

    result = analyze_source(combined, "repo", repo)
    memory.store_analysis(repo, result)
    report = _analysis_to_report_dict(result)
    memory.store_report(repo, report)

    return {
        "source_type": result["source_type"],
        "source_id": result["source_id"],
        "risk_score": result["risk_score"],
        "risk_level": result["risk_level"],
        "findings": result["findings"],
    }


@app.get("/download-report/{source_id}")
def download_report(source_id: str):
    """Fetch stored analysis by source_id (repo or snippet:session_id), generate PDF, return file."""
    analysis = memory.get_analysis(source_id)
    if not analysis:
        report = memory.get_report(source_id)
        if not report:
            raise HTTPException(status_code=404, detail={"error": "Report not found", "source_id": source_id})
        report_for_pdf = report
    else:
        report_for_pdf = _analysis_to_report_dict(analysis)

    file_path = generate_pdf(report_for_pdf)
    return FileResponse(
        path=os.path.abspath(file_path),
        filename=os.path.basename(file_path),
        media_type="application/pdf",
    )


@app.get("/download-pdf/{repo}")
def download_pdf(repo: str):
    """Legacy: download PDF by repo name."""
    stored = memory.get_report(repo)
    if not stored:
        analysis = memory.get_analysis(repo)
        if not analysis:
            raise HTTPException(status_code=404, detail="Report not found")
        stored = _analysis_to_report_dict(analysis)
    file_path = generate_pdf(stored)
    return FileResponse(
        path=os.path.abspath(file_path),
        filename=os.path.basename(file_path),
        media_type="application/pdf",
    )


@app.get("/report/{repo}")
async def get_report(repo: str, request: Request) -> Any:
    """Return report as structured JSON. For HTML use ?format=html."""
    stored = memory.get_report(repo)
    if not stored:
        raise HTTPException(
            status_code=404,
            detail=error_detail("Report not found for repo", "not_found"),
        )

    if request.query_params.get("format") == "html":
        return templates.TemplateResponse(
            "report.html",
            {"request": request, "report": stored},
        )

    return {"status": "success", "report": stored}


def _looks_like_code(text: str) -> bool:
    """Heuristic: input contains code block or code-like content."""
    if not text or not text.strip():
        return False
    stripped = text.strip()
    if "```" in stripped:
        return True
    lower = stripped.lower()
    if "def " in lower or "import " in lower or "class " in lower:
        return True
    if "(" in stripped and ")" in stripped and "=" in stripped and "\n" in stripped:
        return True
    return False


# =====================================================
# ASK (code → analysis; else RAG)
# =====================================================

@app.post("/ask")
def ask(request: QueryRequest) -> dict[str, Any]:
    """
    If input contains code or code block: run unified security analysis (snippet).
    Else: run normal RAG query.
    Always returns structured format for analysis; for RAG returns answer string in structured wrapper.
    """
    session_id = request.session_id or "default-session"
    question = (request.question or "").strip()
    repo = (request.repo or "").strip() or None

    if _looks_like_code(question):
        result = analyze_source(question, "snippet", session_id)
        memory.store_analysis(f"snippet:{session_id}", result)
        return {
            "source_type": result["source_type"],
            "source_id": f"snippet:{session_id}",
            "risk_score": result["risk_score"],
            "risk_level": result["risk_level"],
            "findings": result["findings"],
        }

    memory.add_message(session_id, "user", question)
    try:
        contexts = rag_engine.retrieve_context(
            question=question,
            repo=repo,
            limit=request.top_k,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=error_detail(str(e), "query_error"),
        )
    if not contexts:
        answer = "No relevant context found in the repository index."
    else:
        joined_context = "\n\n".join(c.get("content", "") for c in contexts[:5])
        try:
            chat_response = mistral_client.chat.complete(
                model="mistral-small-latest",
                messages=[
                    {"role": "system", "content": "You are a senior cybersecurity engineer. Explain clearly and concisely."},
                    {"role": "user", "content": f"Context:\n{joined_context}\n\nQuestion:\n{question}"},
                ],
            )
            raw = chat_response.choices[0].message.content
            answer = raw if isinstance(raw, str) else ("".join(str(p) for p in raw) if isinstance(raw, list) and raw else (json.dumps(raw) if isinstance(raw, dict) else str(raw)))
        except Exception as e:
            logger.exception("ask LLM failed")
            raise HTTPException(status_code=500, detail=error_detail(str(e), "llm_error"))
    memory.add_message(session_id, "assistant", answer)
    answer_str = answer if isinstance(answer, str) else (json.dumps(answer) if isinstance(answer, (dict, list)) else str(answer))
    return {
        "source_type": "rag",
        "source_id": session_id,
        "risk_score": None,
        "risk_level": None,
        "findings": [],
        "answer": answer_str or "",
    }


# =====================================================
# QUERY (TRUE RAG + LLM SYNTHESIS) — unchanged
# =====================================================

@app.post("/query")
def query_repo(request: QueryRequest) -> dict[str, Any]:
    session_id = request.session_id or "default-session"
    memory.add_message(session_id, "user", request.question)

    repo = (request.repo or "").strip() or None
    report = memory.get_report(repo) if repo else None
    if not report:
        report = memory.get_analysis(repo)

    lower_q = request.question.lower()

    # If referencing report findings, respond using stored analysis
    if report and any(
        phrase in lower_q
        for phrase in [
            "vulnerability",
            "critical",
            "high risk",
            "medium risk",
            "low risk",
            "recommendation",
        ]
    ):
        risk = report.get("risk_score", 0)
        issue_count = len(report.get("issues", report.get("findings", [])))
        answer = (
            "Based on the previously generated security report:\n\n"
            f"Risk score: {risk}/100. {issue_count} finding(s). "
            "Open the detailed report or download the PDF for the full breakdown."
        )
    else:
        # Retrieve context
        try:
            contexts = rag_engine.retrieve_context(
                question=request.question,
                repo=repo,
                limit=request.top_k,
            )
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=error_detail(str(e), "query_error"),
            )

        if not contexts:
            answer = "No relevant context found in the repository index."
        else:
            joined_context = "\n\n".join(
                c.get("content", "") for c in contexts[:5]
            )

            try:
                chat_response = mistral_client.chat.complete(
                    model="mistral-small-latest",
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are a senior cybersecurity engineer. "
                                "Explain clearly and concisely."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"""
Using the repository context below, answer the question clearly.

Context:
{joined_context}

Question:
{request.question}
""",
                        },
                    ],
                )

                raw = chat_response.choices[0].message.content
                if isinstance(raw, str):
                    answer = raw
                elif isinstance(raw, list):
                    answer = "".join(str(part) for part in raw) if raw else ""
                elif raw is not None:
                    answer = json.dumps(raw) if isinstance(raw, dict) else str(raw)
                else:
                    answer = str(raw) if raw is not None else ""

            except Exception as e:
                logger.exception("query LLM failed")
                raise HTTPException(
                    status_code=500,
                    detail=error_detail(str(e), "llm_error"),
                )

    memory.add_message(session_id, "assistant", answer)

    # Ensure answer is always a string for the API contract
    answer_str = answer if isinstance(answer, str) else (json.dumps(answer) if isinstance(answer, (dict, list)) else str(answer))
    return {
        "question": request.question,
        "answer": answer_str or "",
        "repo": repo,
    }


# =====================================================
# REAL-TIME REFRESH (SIMULATED)
# =====================================================

@app.post("/refresh/{repo}")
def refresh_repo(repo: str, background_tasks: BackgroundTasks) -> dict[str, Any]:
    """Background refresh: pull latest and re-index. Does not block; failures are logged."""

    def _job() -> None:
        try:
            chunks = github_ingest.build_ingest_chunks(repo)
            embedded = embed_chunks_batched(chunks)
            embedded_chunks = [{"vector": v, "payload": p} for v, p in embedded]
            upsert_vectors(embedded_chunks)
            logger.info("refresh completed repo=%s inserted=%d", repo, len(embedded_chunks))
        except Exception as e:
            logger.warning("refresh failed repo=%s: %s", repo, e)

    background_tasks.add_task(_job)
    return {"repo": repo, "status": "refresh_started"}


# =====================================================
# EMBEDDING TEST
# =====================================================

@app.post("/test-embed")
def test_embed() -> dict[str, Any]:
    try:
        vec = embed_text("Hello from the security agent.")
        return {
            "status": "ok",
            "dimension": len(vec),
            "message": "Embedding pipeline is working.",
        }
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=error_detail(str(e), "embed_error"),
        )
