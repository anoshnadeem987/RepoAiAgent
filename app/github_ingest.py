from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Iterable, List, Tuple
from uuid import uuid4

import requests
from git import Repo

from .config import REPOS_DIR, get_github_token
from .utils import chunk_text, github_owner_repo, is_large_file, iter_with_limit, repo_name_from_url, safe_delete

logger = logging.getLogger(__name__)

CODE_EXTENSIONS = (".py", ".js", ".ts", ".java", ".go", ".md")
MAX_FILE_BYTES = 200 * 1024
MAX_INGEST_CHUNKS = 2000


def _clone_url_with_token(repo_url: str, github_token: str | None) -> str:
    """If token is provided, return https://<token>@github.com/owner/repo.git. Otherwise return repo_url."""
    if not github_token or not github_token.strip():
        return repo_url
    owner, repo = github_owner_repo(repo_url)
    if owner and repo:
        return f"https://{github_token.strip()}@github.com/{owner}/{repo}.git"
    return repo_url


def clone_repo(repo_url: str, base_dir: str, github_token: str | None = None) -> Path:
    """Clone into a unique folder to avoid Windows file locking: base_dir/repo_name_{uuid}.
    If github_token is provided, use it only for the clone URL; it is not stored."""
    clone_url = _clone_url_with_token(repo_url, github_token)
    repo_name = repo_name_from_url(repo_url)
    unique_name = f"{repo_name}_{uuid4().hex[:8]}"
    target_dir = Path(base_dir) / unique_name
    Path(base_dir).mkdir(parents=True, exist_ok=True)
    safe_delete(target_dir)
    Repo.clone_from(clone_url, target_dir)
    return target_dir


def _iter_code_files(repo_path: Path) -> Iterable[Path]:
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in files:
            if not name.endswith(CODE_EXTENSIONS):
                continue
            path = Path(root) / name
            if is_large_file(str(path), MAX_FILE_BYTES):
                continue
            yield path


def _load_file_chunks(repo_name: str, repo_path: Path) -> List[Tuple[str, dict[str, Any]]]:
    chunks: List[Tuple[str, dict[str, Any]]] = []

    for path in _iter_code_files(repo_path):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        for piece in chunk_text(text):
            chunks.append(
                (
                    piece,
                    {
                        "repo": repo_name,
                        "type": "code",
                        "source": str(path.relative_to(repo_path)),
                        "content": piece,
                    },
                )
            )

    return chunks


def _load_commits(repo_name: str, repo_path: Path, limit: int = 50) -> List[Tuple[str, dict[str, Any]]]:
    repo = Repo(repo_path)
    result: List[Tuple[str, dict[str, Any]]] = []

    for commit in iter_with_limit(repo.iter_commits("HEAD"), limit):
        content = f"{commit.hexsha}\nAuthor: {commit.author}\nDate: {commit.committed_datetime}\n\n{commit.message}"
        result.append(
            (
                content,
                {
                    "repo": repo_name,
                    "type": "commit",
                    "source": commit.hexsha,
                    "content": content,
                },
            )
        )

    return result


def _load_issues(repo_url: str, repo_name: str, limit: int = 30) -> List[Tuple[str, dict[str, Any]]]:
    owner, repo = github_owner_repo(repo_url)
    if not owner or not repo:
        return []

    token = get_github_token()
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    url = f"https://api.github.com/repos/{owner}/{repo}/issues?state=all&per_page={limit}"
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        resp.raise_for_status()
    except Exception:
        return []

    chunks: List[Tuple[str, dict[str, Any]]] = []
    for item in resp.json():
        # Skip pull requests which also appear under /issues
        if "pull_request" in item:
            continue
        number = item.get("number")
        title = item.get("title") or ""
        body = item.get("body") or ""
        content = f"Issue #{number}: {title}\n\n{body}"
        chunks.append(
            (
                content,
                {
                    "repo": repo_name,
                    "type": "issue",
                    "source": f"issue-{number}",
                    "content": content,
                },
            )
        )

    return chunks


def build_ingest_chunks(repo_url: str, github_token: str | None = None) -> List[Tuple[str, dict[str, Any]]]:
    """
    Clone a repo into a unique folder, extract code/commit/issue chunks, and return
    payloads ready for embedding. Uses safe_delete for Windows stability.
    github_token is used only for cloning; it is not stored.
    """
    base_dir = str(REPOS_DIR)
    repo_path: Path | None = None
    repo_name = repo_name_from_url(repo_url)
    logger.info("ingest start repo=%s", repo_name)

    try:
        repo_path = clone_repo(repo_url, base_dir, github_token=github_token)

        chunks: List[Tuple[str, dict[str, Any]]] = []
        # Code
        chunks.extend(_load_file_chunks(repo_name, repo_path))
        if len(chunks) >= MAX_INGEST_CHUNKS:
            chunks = chunks[:MAX_INGEST_CHUNKS]
            logger.info("ingest repo=%s chunks_capped=%d", repo_name, len(chunks))
            return chunks

        # Commits
        chunks.extend(_load_commits(repo_name, repo_path))
        if len(chunks) >= MAX_INGEST_CHUNKS:
            chunks = chunks[:MAX_INGEST_CHUNKS]
            logger.info("ingest repo=%s chunks_capped=%d", repo_name, len(chunks))
            return chunks

        # Issues
        chunks.extend(_load_issues(repo_url, repo_name))
        chunks = chunks[:MAX_INGEST_CHUNKS]
        logger.info("ingest repo=%s chunks_total=%d", repo_name, len(chunks))
        return chunks
    except Exception as e:
        logger.exception("ingest failed repo=%s: %s", repo_name, e)
        raise
    finally:
        if repo_path:
            safe_delete(repo_path)

