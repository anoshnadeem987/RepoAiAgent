from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    repo_url: str = Field(..., description="GitHub repository URL")
    github_token: Optional[str] = None


class QueryRequest(BaseModel):
    question: str
    repo: Optional[str] = None
    session_id: Optional[str] = None
    top_k: int = 10


class AnalyzeRequest(BaseModel):
    repo: str
    session_id: Optional[str] = None


class SecurityAnalysis(BaseModel):
    summary: str
    critical_issues: List[Dict[str, Any]]
    high_risk: List[Dict[str, Any]]
    medium_risk: List[Dict[str, Any]]
    low_risk: List[Dict[str, Any]]
    recommendations: List[Dict[str, Any]]


class SecurityReport(BaseModel):
    repo: str
    analysis_date: str
    total_files_scanned: int
    risk_score: int
    detailed_findings: SecurityAnalysis
    executive_summary: str

