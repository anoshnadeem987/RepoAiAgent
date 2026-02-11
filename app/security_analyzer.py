from __future__ import annotations

from typing import Any, List

# Unified severity weights (cap total at 100)
SEVERITY_WEIGHT_UNIFIED = {"Critical": 30, "High": 20, "Medium": 10, "Low": 5}

# Risk level thresholds: 0-20 Low, 21-50 Medium, 51-80 High, 81-100 Critical
def risk_level_from_score(score: int) -> str:
    if score >= 81:
        return "Critical"
    if score >= 51:
        return "High"
    if score >= 21:
        return "Medium"
    return "Low"


def _run_detection(source_code: str) -> List[dict[str, Any]]:
    """
    Run vulnerability detection on raw source text.
    Returns list of findings: { title, severity, description, recommendation }.
    Severity is one of Critical, High, Medium, Low.
    """
    findings: List[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    lower = source_code.lower()

    def add(title: str, severity: str, description: str, recommendation: str) -> None:
        key = (title[:60], severity)
        if key in seen:
            return
        seen.add(key)
        findings.append({
            "title": title,
            "severity": severity,
            "description": description,
            "recommendation": recommendation,
        })

    if "eval(" in lower:
        add(
            "Use of eval()",
            "High",
            "Use of eval() detected; may allow code execution.",
            "Avoid eval(). Use safe parsing or sandboxing.",
        )
    if "exec(" in lower:
        add(
            "Use of exec()",
            "Critical",
            "Use of exec() detected; high risk of code execution.",
            "Remove exec() or strictly sanitize all inputs.",
        )
    if "password =" in lower or "password=" in lower or "api_key =" in lower or "api_key=" in lower:
        add(
            "Hardcoded secret",
            "Medium",
            "Hardcoded password or API key detected.",
            "Move secrets to environment variables or a secrets manager.",
        )
    if "pickle.loads" in lower:
        add(
            "Unsafe deserialization",
            "High",
            "Unsafe deserialization (e.g. pickle) can lead to RCE.",
            "Avoid deserializing untrusted data; use JSON or allowlists.",
        )
    if ("requests.get(" in lower or "requests.post(" in lower) and ("url =" in lower or "url=" in lower):
        add(
            "Dynamic URL in request",
            "Medium",
            "Dynamic URL in HTTP request may enable SSRF.",
            "Validate and allowlist URLs; avoid user-controlled URLs.",
        )
    if "sql" in lower and ("execute(" in lower or "raw(" in lower) and "?" not in lower and "%s" not in lower:
        add(
            "Possible SQL injection",
            "Critical",
            "Possible SQL concatenation or raw query; risk of SQL injection.",
            "Use parameterized queries only.",
        )
    if "debug = true" in lower or "debug=true" in lower:
        add(
            "Debug mode enabled",
            "Low",
            "Debug mode enabled in code.",
            "Disable debug in production.",
        )

    if not findings:
        add(
            "No critical patterns detected",
            "Low",
            "No critical patterns detected in scanned context.",
            "Consider deeper static analysis and dependency checks.",
        )

    return findings


def analyze_source(source_code: str, source_type: str, source_id: str) -> dict[str, Any]:
    """
    Unified security analysis for repo or snippet.
    source_type: "repo" or "snippet"
    source_id: repo name/url or session_id

    Returns:
    {
      "source_id": str,
      "source_type": str,
      "findings": [ { title, severity, description, recommendation } ],
      "risk_score": int (0-100),
      "risk_level": "Low" | "Medium" | "High" | "Critical"
    }
    """
    if not source_code or not source_code.strip():
        return {
            "source_id": source_id,
            "source_type": source_type,
            "findings": [{
                "title": "No content",
                "severity": "Low",
                "description": "No source code provided.",
                "recommendation": "Provide code or repo content to analyze.",
            }],
            "risk_score": 0,
            "risk_level": "Low",
        }

    findings = _run_detection(source_code.strip())
    total = sum(SEVERITY_WEIGHT_UNIFIED.get(f["severity"], 5) for f in findings)
    risk_score = min(100, total)
    risk_level = risk_level_from_score(risk_score)

    return {
        "source_id": source_id,
        "source_type": source_type,
        "findings": findings,
        "risk_score": risk_score,
        "risk_level": risk_level,
    }


def analyze_security(context_chunks: List[dict[str, Any]]) -> dict[str, Any]:
    """
    Legacy: run analysis over context chunks (e.g. from vector search).
    Combines chunks into one source string and runs unified pipeline.
    Returns legacy shape: executive_summary, risk_score, risk_level, vulnerabilities.
    """
    combined = "\n\n".join(
        (c.get("content") or "") if isinstance(c, dict) else str(c)
        for c in context_chunks
        if c
    )
    result = analyze_source(combined, "repo", "legacy")
    # Map to old vulnerability shape for backward compat
    vulnerabilities = [
        {
            "category": f.get("title", ""),
            "severity": f.get("severity", "Low"),
            "description": f.get("description", ""),
            "recommendation": f.get("recommendation", ""),
            "affected_files": [],
        }
        for f in result["findings"]
    ]
    return {
        "executive_summary": (
            f"Security analysis completed. Risk score: {result['risk_score']} ({result['risk_level']}). "
            f"Found {len(result['findings'])} finding(s)."
        ),
        "risk_score": result["risk_score"],
        "risk_level": result["risk_level"],
        "vulnerabilities": vulnerabilities,
    }


# ----- Basic tests (run with pytest or python -m app.security_analyzer) -----

def _test_snippet_produces_risk_score() -> None:
    r = analyze_source("x = eval(user_input)", "snippet", "test-session")
    assert "risk_score" in r
    assert isinstance(r["risk_score"], int)
    assert 0 <= r["risk_score"] <= 100
    assert r["source_type"] == "snippet"
    assert len(r["findings"]) >= 1


def _test_repo_produces_risk_score() -> None:
    code = "import pickle; pickle.loads(data)"
    r = analyze_source(code, "repo", "my-repo")
    assert "risk_score" in r
    assert isinstance(r["risk_score"], int)
    assert 0 <= r["risk_score"] <= 100
    assert r["source_type"] == "repo"
    assert r["source_id"] == "my-repo"


def _test_scores_do_not_overlap_incorrectly() -> None:
    low_r = analyze_source("x = 1", "snippet", "low")
    high_r = analyze_source("eval(x); exec(y); password = 'secret'", "snippet", "high")
    assert low_r["risk_score"] <= high_r["risk_score"]
    assert low_r["risk_level"] in ("Low", "Medium")
    assert high_r["risk_level"] in ("Medium", "High", "Critical")


def _test_risk_level_thresholds() -> None:
    assert risk_level_from_score(0) == "Low"
    assert risk_level_from_score(20) == "Low"
    assert risk_level_from_score(21) == "Medium"
    assert risk_level_from_score(50) == "Medium"
    assert risk_level_from_score(51) == "High"
    assert risk_level_from_score(80) == "High"
    assert risk_level_from_score(81) == "Critical"
    assert risk_level_from_score(100) == "Critical"


def run_analyzer_tests() -> None:
    _test_snippet_produces_risk_score()
    _test_repo_produces_risk_score()
    _test_scores_do_not_overlap_incorrectly()
    _test_risk_level_thresholds()
    print("All analyzer tests passed.")


if __name__ == "__main__":
    run_analyzer_tests()
